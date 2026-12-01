"""Build, verify, and publish immutable Cloudflare corpus candidates offline."""

import argparse
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from . import release_store
from .acquisition_io import AcquisitionError, safe_path
from .chunking import ArticleChunker
from .enrichment_rules import Extractor
from .evidence_review import ReviewKey
from .preprocess import _json, _load_sources, _prepare_article
from .release_inputs import Inputs, ReleaseConfig, digest, implementation, load_inputs
from .release_models import (
    ArticleReceipt,
    Artifact,
    Bundle,
    ReleaseManifest,
    record_bytes,
    release_id,
)


@dataclass(frozen=True)
class BuildResult:
    identity: str
    path: Path
    report: dict


def _change_report(
    inputs: Inputs,
    receipts: dict[str, ArticleReceipt],
    base: Bundle | None,
    processor: str,
) -> dict:
    prior = base.manifest.articles if base else {}
    changes = {}
    for ident in sorted(receipts.keys() | prior.keys()):
        current = receipts.get(ident)
        previous = prior.get(ident)
        if current is None:
            status, action, reasons = "deleted", "removed", ["removed primary"]
            path = base.prepared[ident].source.path
        else:
            path = inputs.articles[ident].record["path"]
            if previous is None:
                status, action, reasons = "added", "rebuilt", ["new primary"]
            else:
                reasons = [
                    label
                    for changed, label in (
                        (
                            current.source != previous.source,
                            "source or recursive dependency",
                        ),
                        (current.review != previous.review, "evidence review"),
                        (
                            base.manifest.upstream_commit
                            != inputs.selection.upstream_commit,
                            "pinned revision",
                        ),
                        (
                            base.manifest.processing_fingerprint != processor,
                            "processing settings or implementation",
                        ),
                    )
                    if changed
                ]
                status, action = (
                    ("modified", "rebuilt") if reasons else ("unchanged", "reused")
                )
        changes[ident] = {
            "path": path,
            "status": status,
            "action": action,
            "reasons": reasons,
        }
    return {
        "base_release_id": base.manifest.release_id if base else None,
        "counts": {
            key: sum(row["status"] == key for row in changes.values())
            for key in ("added", "modified", "deleted", "unchanged")
        },
        "actions": dict(Counter(row["action"] for row in changes.values())),
        "articles": changes,
    }


def _assemble(
    root: Path, inputs: Inputs, base: Bundle | None
) -> tuple[ReleaseManifest, dict[str, bytes], dict]:
    code = implementation()
    processor = inputs.processor(code)
    pin = inputs.selection.upstream_commit
    receipts = {
        ident: ArticleReceipt(
            source=source,
            review=review,
            processing=processing,
            reviewed=(),
        )
        for ident, article in sorted(inputs.articles.items())
        for source, review, processing in [article.identities(pin, processor)]
    }
    report = _change_report(inputs, receipts, base, processor)
    sources = None
    extractor = Extractor(inputs.taxonomy)
    partials = {item.path for item in inputs.selection.dependencies}
    prepared, enriched, chunks = [], [], []
    for ident, receipt in receipts.items():
        if base is not None and report["articles"][ident]["action"] == "reused":
            document = base.prepared[ident]
            article = base.enriched[ident]
            rows = base.chunks[ident]
            receipts[ident] = base.manifest.articles[ident]
        else:
            if sources is None:
                snapshot = safe_path(root, inputs.acquisition["raw_snapshot_path"])
                sources = _load_sources(snapshot, inputs.acquisition)
            current = inputs.articles[ident]
            used: set[ReviewKey] = set()
            document, _, _ = _prepare_article(
                current.record,
                inputs.preprocess,
                sources,
                partials,
                set(),
                current.review,
                used,
            )
            receipts[ident] = receipt.model_copy(
                update={"reviewed": tuple(sorted(used))}
            )
            article = extractor.enrich(document)
            rows = ArticleChunker(article, inputs.chunking.sizing).build()
        prepared.append(document)
        enriched.append(article)
        chunks.extend(rows)
    artifacts = {
        **{f"inputs/{name}": data for name, data in inputs.artifacts.items()},
        "prepared.jsonl": b"".join(map(record_bytes, prepared)),
        "enriched.jsonl": b"".join(map(record_bytes, enriched)),
        "chunks.jsonl": b"".join(map(record_bytes, chunks)),
    }
    fields = {
        "schema_version": 1,
        "snapshot_id": inputs.selection.snapshot_id,
        "upstream_commit": pin,
        "acquisition_sha256": digest(inputs.artifacts["acquisition.json"]),
        "processing_fingerprint": processor,
        "implementation": code,
        "artifacts": {
            name: Artifact(size=len(data), sha256=digest(data)).model_dump(mode="json")
            for name, data in artifacts.items()
        },
        "articles": {
            ident: receipt.model_dump(mode="json")
            for ident, receipt in receipts.items()
        },
        "documents": len(prepared),
        "chunks": len(chunks),
        "restricted_documents": sum(
            doc.requires_additional_evidence for doc in prepared
        ),
        "restricted_chunks": sum(
            row.evidence.requires_additional_evidence for row in chunks
        ),
    }
    identity = release_id(fields)
    return (
        ReleaseManifest(release_id=identity, **fields),
        artifacts,
        {**report, "release_id": identity},
    )


def build(
    root: Path, config: ReleaseConfig, *, base_id: str | None = None
) -> BuildResult:
    """Stage an offline candidate from raw inputs without activating it."""
    registry = safe_path(root, config.registry)
    registry.mkdir(parents=True, exist_ok=True)
    base = (
        release_store.read_release(registry, base_id) if base_id is not None else None
    )
    inputs = load_inputs(root, config)
    manifest, artifacts, report = _assemble(root, inputs, base)
    with TemporaryDirectory(dir=registry, prefix=".candidate-") as stage:
        location = Path(stage)
        for name, data in artifacts.items():
            path = safe_path(location, name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        (location / "manifest.json").write_bytes(record_bytes(manifest))
        if (
            implementation() != manifest.implementation
            or load_inputs(root, config).artifacts != inputs.artifacts
        ):
            raise AcquisitionError("release inputs changed during the build")
        installed = release_store.install_candidate(
            registry, location, manifest.release_id
        )
    return BuildResult(manifest.release_id, installed, report)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--config", required=True)
    commands = parser.add_subparsers(dest="command", required=True)
    build_parser = commands.add_parser("build")
    build_parser.add_argument("--base")
    verify_parser = commands.add_parser("verify")
    verify_parser.add_argument("release_id")
    activate_parser = commands.add_parser("activate")
    activate_parser.add_argument("release_id")
    activate_parser.add_argument("--expected-active", required=True)
    rollback_parser = commands.add_parser("rollback")
    rollback_parser.add_argument("--expected-active", required=True)
    args = parser.parse_args(argv)
    try:
        root = args.root.resolve(strict=True)
        config = ReleaseConfig.model_validate_json(
            safe_path(root, args.config).read_bytes()
        )
        registry = safe_path(root, config.registry)
        match args.command:
            case "build":
                payload = _json(build(root, config, base_id=args.base).report)
            case "verify":
                bundle = release_store.read_release(registry, args.release_id)
                payload = _json(
                    {
                        "release_id": bundle.manifest.release_id,
                        "documents": bundle.manifest.documents,
                        "chunks": bundle.manifest.chunks,
                    }
                )
            case "activate":
                expected = (
                    None if args.expected_active == "none" else args.expected_active
                )
                payload = record_bytes(
                    release_store.activate(registry, args.release_id, expected=expected)
                )
            case "rollback":
                payload = record_bytes(
                    release_store.rollback(registry, expected=args.expected_active)
                )
    except (AcquisitionError, OSError, ValueError, KeyError, TypeError) as error:
        print(f"release failed: {error}", file=sys.stderr)
        return 1
    print(payload.decode("utf-8"), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
