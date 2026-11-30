"""Verify prepared artifacts and enrich the articles offline."""

import argparse
import json
import sys
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Self

from pydantic import Field, model_validator

from supportiq.schemas._common import SHA256, GitCommit, NonBlankText, VersionedRecord
from supportiq.schemas.corpus import SourceFile

from .acquisition_io import AcquisitionError, safe_path
from .enrichment_report import ReferenceReview, report_metrics, write_report
from .enrichment_rules import Extractor, Taxonomy
from .preprocess import PreprocessConfig, _json, _publish
from .preprocess_models import EvidenceRestriction, PreparedDocument

_REPORT_NAMES = frozenset(
    {
        "content-preservation.jsonl",
        "dependencies.json",
        "quality.json",
        "quality.md",
        "unresolved-content.json",
    }
)


class EnrichmentConfig(VersionedRecord):
    input_directory: NonBlankText
    output_directory: NonBlankText
    report_directory: NonBlankText
    taxonomy: NonBlankText
    reference_review: NonBlankText | None = None

    @model_validator(mode="after")
    def verify_locations(self) -> Self:
        locations = [
            (self.input_directory, "data/processed/"),
            (self.output_directory, "data/processed/enrichment/"),
            (self.report_directory, "reports/enrichment/"),
            (self.taxonomy, "config/enrichment/"),
        ]
        if self.reference_review is not None:
            locations.append((self.reference_review, "config/enrichment/"))
        for path, prefix in locations:
            SourceFile.require_repository_relative_path(path)
            if not path.startswith(prefix):
                raise ValueError(f"{path} must be under {prefix}")
        parent, output = (
            self.input_directory.casefold(),
            self.output_directory.casefold(),
        )
        if (
            parent == output
            or parent.startswith(output + "/")
            or output.startswith(parent + "/")
        ):
            raise ValueError(
                "prepared and enrichment output directories must be disjoint"
            )
        return self


class PreparedManifest(VersionedRecord):
    """The Stage 1.4 bundle manifest accepted as enrichment input."""

    snapshot_id: NonBlankText
    upstream_commit: GitCommit
    acquisition_manifest: NonBlankText
    acquisition_manifest_sha256: SHA256
    eda_summary_sha256: SHA256 | None
    evidence_review_sha256: SHA256 | None
    config: PreprocessConfig
    parser_versions: dict[str, str]
    documents: int = Field(strict=True, gt=0)
    documents_sha256: SHA256
    license_policy: dict
    raw_integrity: NonBlankText
    report_sha256: dict[str, SHA256]

    @model_validator(mode="after")
    def verify_paths_and_reports(self) -> Self:
        if (
            self.acquisition_manifest
            != f"data/manifests/{self.snapshot_id}.corpus.json"
        ):
            raise ValueError("unexpected acquisition manifest path")
        if self.report_sha256.keys() != _REPORT_NAMES:
            raise ValueError(
                "prepared manifest must cover the full Stage 1.4 report set"
            )
        for path, digest in (
            (self.config.eda_summary, self.eda_summary_sha256),
            (self.config.evidence_review, self.evidence_review_sha256),
        ):
            if (path is None) != (digest is None):
                raise ValueError("optional prepared inputs require matching checksums")
        return self


def _read_verified(root: Path, location: str, digest: str) -> bytes:
    content = safe_path(root, location).read_bytes()
    if sha256(content).hexdigest() != digest:
        raise AcquisitionError(f"checksum mismatch: {location}")
    return content


def _load_prepared(
    root: Path, directory: str, manifest: PreparedManifest
) -> list[PreparedDocument]:
    if manifest.config.output_directory != directory:
        raise AcquisitionError(
            "prepared manifest output directory does not match enrichment input"
        )
    acquired = json.loads(
        _read_verified(
            root, manifest.acquisition_manifest, manifest.acquisition_manifest_sha256
        )
    )
    if (
        acquired["snapshot_id"],
        acquired["upstream_commit"],
        acquired["license_policy"],
    ) != (manifest.snapshot_id, manifest.upstream_commit, manifest.license_policy):
        raise AcquisitionError(
            "prepared and acquisition manifests disagree on pin or licensing"
        )
    for path, digest in (
        (manifest.config.eda_summary, manifest.eda_summary_sha256),
        (manifest.config.evidence_review, manifest.evidence_review_sha256),
    ):
        if path is not None:
            _read_verified(root, path, digest)

    reports = {
        name: _read_verified(root, f"{manifest.config.report_directory}/{name}", digest)
        for name, digest in sorted(manifest.report_sha256.items())
    }
    ledger = json.loads(reports["unresolved-content.json"])
    if (ledger["snapshot"]["id"], ledger["snapshot"]["commit"]) != (
        manifest.snapshot_id,
        manifest.upstream_commit,
    ):
        raise AcquisitionError("prepared evidence ledger disagrees with snapshot")
    restrictions = defaultdict(set)
    for issue in ledger["issues"]:
        if issue.get("requires_additional_evidence"):
            restrictions[issue["article_id"]].add(
                EvidenceRestriction.model_validate(
                    {
                        "source": issue["source"],
                        "kind": issue["kind"],
                        "reason": issue["review_rationale"],
                    }
                )
            )
    payload = _read_verified(
        root, f"{directory}/documents.jsonl", manifest.documents_sha256
    )
    documents = [
        PreparedDocument.model_validate_json(row) for row in payload.split(b"\n")[:-1]
    ]
    if not payload.endswith(b"\n") or len(documents) != manifest.documents:
        raise AcquisitionError(
            "prepared JSONL framing or document count differs from manifest"
        )
    sources = {
        record["path"]: record
        for record in acquired["files"]
        if record["role"] != "license_notice"
    }
    article_ids = {
        source["article_id"]
        for source in sources.values()
        if source["role"] == "primary_article"
    }
    if {doc.document_id for doc in documents} != article_ids or len(documents) != len(
        article_ids
    ):
        raise AcquisitionError("prepared document IDs differ from the pinned selection")
    if not restrictions.keys() <= article_ids:
        raise AcquisitionError("prepared evidence ledger references unknown articles")
    for doc in documents:
        origin = sources.get(doc.source.path, {})
        if (
            doc.document_id,
            doc.category,
            str(doc.canonical_url),
            doc.source_url,
            doc.license,
            doc.attribution,
        ) != tuple(
            origin.get(key)
            for key in (
                "article_id",
                "category",
                "canonical_url",
                "source_url",
                "license",
                "attribution",
            )
        ):
            raise AcquisitionError(
                f"prepared article metadata differs from acquisition: {doc.document_id}"
            )
        contributors = {doc.source, *(span.source.source for span in doc.source_map)}
        if any(
            source.commit != manifest.upstream_commit
            or source.sha256 != sources.get(source.path, {}).get("sha256")
            for source in contributors
        ):
            raise AcquisitionError(
                f"prepared article has unverified source provenance: {doc.document_id}"
            )
        if set(doc.evidence_restrictions) != restrictions[
            doc.document_id
        ] or doc.exclusions_reviewed != (manifest.evidence_review_sha256 is not None):
            raise AcquisitionError(
                f"prepared evidence restrictions differ from review: {doc.document_id}"
            )
    return documents


def run_enrichment(root: Path, config: EnrichmentConfig) -> Path:
    """Verify the prepared bundle, apply rules, and publish to separate paths."""
    manifest_bytes = safe_path(
        root, f"{config.input_directory}/manifest.json"
    ).read_bytes()
    parent = PreparedManifest.model_validate_json(manifest_bytes)
    documents = _load_prepared(root, config.input_directory, parent)
    taxonomy_bytes = safe_path(root, config.taxonomy).read_bytes()
    taxonomy = Taxonomy.model_validate_json(taxonomy_bytes)
    extractor = Extractor(taxonomy)
    articles = [
        extractor.enrich(document)
        for document in sorted(documents, key=lambda item: item.document_id)
    ]

    references = None
    review_digest = None
    if config.reference_review is not None:
        reference_bytes = safe_path(root, config.reference_review).read_bytes()
        references = ReferenceReview.model_validate_json(reference_bytes)
        review_digest = sha256(reference_bytes).hexdigest()
        if (references.snapshot_id, references.upstream_commit) != (
            parent.snapshot_id,
            parent.upstream_commit,
        ):
            raise AcquisitionError("reference review does not match prepared snapshot")
    quality = report_metrics(articles, taxonomy, references)
    dataset = b"".join(_json(article.model_dump(mode="json")) for article in articles)
    output = safe_path(root, config.output_directory)
    reports = safe_path(root, config.report_directory)
    destinations = {
        "documents.jsonl": safe_path(
            root, f"{config.output_directory}/documents.jsonl"
        ),
        **{
            name: safe_path(root, f"{config.report_directory}/{name}")
            for name in ("quality.json", "report.md")
        },
        "manifest.json": safe_path(root, f"{config.output_directory}/manifest.json"),
    }
    with TemporaryDirectory(prefix="supportiq-enrichment-") as temporary:
        stage = Path(temporary)
        (stage / "documents.jsonl").write_bytes(dataset)
        write_report(stage, quality, parent.snapshot_id, parent.upstream_commit)
        (stage / "manifest.json").write_bytes(
            _json(
                {
                    "schema_version": 1,
                    "snapshot_id": parent.snapshot_id,
                    "upstream_commit": parent.upstream_commit,
                    "config": config.model_dump(mode="json"),
                    "taxonomy_version": taxonomy.version,
                    "taxonomy_sha256": sha256(taxonomy_bytes).hexdigest(),
                    "reference_review_sha256": review_digest,
                    "prepared_manifest_sha256": sha256(manifest_bytes).hexdigest(),
                    "prepared_documents_sha256": parent.documents_sha256,
                    "documents": len(articles),
                    "documents_sha256": sha256(dataset).hexdigest(),
                    "report_sha256": {
                        name: sha256((stage / name).read_bytes()).hexdigest()
                        for name in ("quality.json", "report.md")
                    },
                }
            )
        )
        output.mkdir(parents=True, exist_ok=True)
        reports.mkdir(parents=True, exist_ok=True)
        _publish({stage / name: target for name, target in destinations.items()})
    return output


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    options = parser.parse_args(argv)
    try:
        out = run_enrichment(
            Path.cwd(),
            EnrichmentConfig.model_validate_json(options.config.read_bytes()),
        )
    except (AcquisitionError, OSError, ValueError, KeyError, TypeError) as error:
        print(f"Enrichment failed: {error}", file=sys.stderr)
        return 1
    print(f"Enriched documents written to {out}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
