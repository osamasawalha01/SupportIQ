"""Capture and verify an allowlisted, pinned Cloudflare MDX snapshot."""

import argparse
import json
import os
import sys
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import quote

from .acquisition_io import (
    AcquisitionError,
    fetch_blob,
    safe_path,
    verify_blob,
    verify_route,
)
from .mdx_inventory import Inventory, inspect_mdx
from .selection import Selection, SourceBlob

_REPOSITORY = "https://github.com/cloudflare/cloudflare-docs"
_MANIFEST = ".acquisition/manifest.json"
_REPORT = ".acquisition/report.md"
_ReadBlob = Callable[[str, str, int], bytes]


@dataclass(frozen=True)
class CapturedFile:
    source: SourceBlob
    content: bytes
    digest: str
    inventory: Inventory | None


def _json_bytes(value: object) -> bytes:
    return (
        json.dumps(value, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
    ).encode("utf-8")


def _sources(selection: Selection) -> tuple[SourceBlob, ...]:
    return (*selection.articles, *selection.dependencies, *selection.license_files)


def _capture(selection: Selection, read_blob: _ReadBlob) -> dict[str, CapturedFile]:
    captured = {}
    for source in _sources(selection):
        content = read_blob(selection.upstream_commit, source.path, source.size)
        digest = verify_blob(content, source.size, source.blob_id)
        if source.path.endswith(".mdx"):
            inventory = inspect_mdx(
                content, source.path, upstream_commit=selection.upstream_commit
            )
        else:
            try:
                content.decode("utf-8-sig")
            except UnicodeDecodeError as error:
                raise AcquisitionError(
                    f"license or attribution file is not valid UTF-8: {source.path}"
                ) from error
            inventory = None
        captured[source.path] = CapturedFile(source, content, digest, inventory)
    return captured


def _dependency_status(
    selection: Selection, captured: dict[str, CapturedFile]
) -> tuple[list[str], list[str]]:
    visited: set[str] = set()
    missing: set[str] = set()
    active: set[str] = set()

    def visit(path: str) -> None:
        if path in active:
            raise AcquisitionError(f"cyclic MDX partial dependency at {path}")
        if path in visited:
            return
        if path not in captured:
            missing.add(path)
            return
        if len(active) >= 32:
            raise AcquisitionError(f"MDX partial dependency depth exceeded at {path}")
        active.add(path)
        inventory = captured[path].inventory
        if inventory:
            for reference in inventory.partials:
                visit(reference.path)
        active.remove(path)
        visited.add(path)

    for article in selection.articles:
        visit(article.path)
    unused = {source.path for source in selection.dependencies} - visited
    return sorted(missing), sorted(unused)


def _snapshot_path(selection: Selection) -> str:
    return f"data/raw/cloudflare/{selection.upstream_commit}/{selection.snapshot_id}"


def _manifest(
    selection: Selection, captured: dict[str, CapturedFile]
) -> dict[str, object]:
    missing, unused = _dependency_status(selection, captured)
    if missing or unused:
        raise AcquisitionError(
            f"dependency allowlist does not match pinned references: "
            f"missing={missing}, unused={unused}"
        )
    roles = {source.path: "license_notice" for source in selection.license_files}
    roles.update({source.path: "text_dependency" for source in selection.dependencies})
    articles = {article.path: article for article in selection.articles}
    records = []
    for path, item in sorted(captured.items()):
        record = {
            "path": path,
            "blob_id": item.source.blob_id,
            "size": item.source.size,
            "sha256": item.digest,
            "source_url": f"{_REPOSITORY}/blob/{selection.upstream_commit}/{quote(path)}",
        }
        article = articles.get(path)
        if article:
            record.update(
                role="primary_article",
                article_id=f"cf-{sha256(path.encode()).hexdigest()[:20]}",
                category=article.category,
                canonical_url=str(article.canonical_url),
                published_route_status=200,
                rationale=article.rationale,
            )
        else:
            record["role"] = roles[path]
        if item.inventory:
            if any(
                note.endswith(": license notice candidate")
                for note in item.inventory.review_notes
            ):
                raise AcquisitionError(f"source license notice needs review: {path}")
            record.update(
                license="CC-BY-4.0",
                attribution="Cloudflare and contributors",
                components=list(item.inventory.components),
                text_dependencies=[
                    {"path": ref.path, "line": ref.line}
                    for ref in item.inventory.partials
                ],
                review_notes=list(item.inventory.review_notes),
            )
        records.append(record)
    return {
        "schema_version": 1,
        "snapshot_id": selection.snapshot_id,
        "upstream_repository": _REPOSITORY,
        "upstream_commit": selection.upstream_commit,
        "selection_sha256": sha256(
            _json_bytes(selection.model_dump(mode="json"))
        ).hexdigest(),
        "raw_snapshot_path": _snapshot_path(selection),
        "license_policy": {
            "documentation": "CC-BY-4.0",
            "upstream_code": "MIT",
            "license_notice_paths": sorted(
                source.path for source in selection.license_files
            ),
        },
        "files": records,
    }


def _report(selection: Selection, captured: dict[str, CapturedFile]) -> bytes:
    counts = Counter(article.category for article in selection.articles)
    components = sorted(
        {
            name
            for item in captured.values()
            if item.inventory
            for name in item.inventory.components
        }
    )
    lines = [
        "# Cloudflare pilot acquisition report"
        if selection.snapshot_id == "cloudflare-pilot"
        else f"# {selection.snapshot_id} acquisition report",
        "",
        f"Captured at {datetime.now(UTC).isoformat(timespec='seconds')} (UTC).",
        f"Pinned Cloudflare commit {selection.upstream_commit}.",
        "",
        "| Category | Primary articles |",
        "| --- | ---: |",
        *(
            f"| {category.replace('_', ' ')} | {count} |"
            for category, count in sorted(counts.items())
        ),
        f"| **Total** | **{len(selection.articles)}** |",
        "",
        f"The snapshot includes {len(selection.dependencies)} reviewed MDX partials "
        f"and {len(selection.license_files)} license and attribution files.",
        f"It preserves {sum(len(item.content) for item in captured.values()):,} source bytes.",
        f"All {len(selection.articles)} published routes returned HTTP 200.",
        "Every source matched its expected Git blob ID and byte length. The corpus manifest "
        "records a SHA-256 for each file.",
        "",
        "## MDX inventory",
        "",
        "These component names come from the static inventory. MDX stayed inert and "
        "source bytes were preserved. Images, linked pages, and generated content are review items.",
        "",
        ", ".join(components) or "No components found.",
        "",
        "See the corpus manifest for source-level partial references and review notes.",
        "",
        "## Attribution",
        "",
        "Cloudflare and contributors published the documentation under CC BY 4.0, "
        "with repository code under MIT, subject to upstream notices.",
        "The snapshot preserves the pinned license and attribution files. Review flagged "
        "assets and external material before including them in a later release.",
        "",
        f"[Pinned source]({_REPOSITORY}/tree/{selection.upstream_commit})",
        "",
    ]
    return "\n".join(lines).encode("utf-8")


def _export_paths(root: Path, selection: Selection) -> tuple[Path, Path]:
    report_name = (
        f"{selection.snapshot_id.replace('-', '_').upper()}_ACQUISITION_REPORT.md"
    )
    return (
        safe_path(root, f"data/manifests/{selection.snapshot_id}.corpus.json"),
        safe_path(root, f"docs/{report_name}"),
    )


def _write_export(path: Path, content: bytes) -> None:
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix=".acquisition-", dir=path.parent) as directory:
            staged = Path(directory) / "artifact"
            staged.write_bytes(content)
            try:
                # Install the complete artifact while preserving any competing export.
                os.link(staged, path)
            except FileExistsError:
                pass
    if not path.is_file() or path.read_bytes() != content:
        raise AcquisitionError(f"existing acquisition artifact differs: {path}")


def _verify_snapshot(snapshot: Path, selection: Selection) -> tuple[bytes, bytes]:
    def read_local(commit: str, path: str, size: int) -> bytes:
        with safe_path(snapshot, path).open("rb") as stream:
            return stream.read(size + 1)

    expected_paths = {source.path for source in _sources(selection)} | {
        _MANIFEST,
        _REPORT,
    }
    actual_paths = set()
    for directory, folders, files in os.walk(snapshot, followlinks=False):
        for name in (*folders, *files):
            relative = (Path(directory) / name).relative_to(snapshot).as_posix()
            entry = safe_path(snapshot, relative)
            if name in files:
                if not entry.is_file():
                    raise AcquisitionError(
                        f"snapshot entry is not a regular file: {relative}"
                    )
                actual_paths.add(relative)
    if actual_paths != expected_paths:
        raise AcquisitionError("snapshot file set differs from the published manifest")
    captured = _capture(selection, read_local)
    manifest = _json_bytes(_manifest(selection, captured))
    if safe_path(snapshot, _MANIFEST).read_bytes() != manifest:
        raise AcquisitionError("snapshot manifest differs from verified raw bytes")
    return manifest, safe_path(snapshot, _REPORT).read_bytes()


def verify(root: Path, selection: Selection) -> bytes:
    """Check the snapshot offline and return the regenerated manifest bytes."""
    snapshot = safe_path(root, _snapshot_path(selection))
    exports = _verify_snapshot(snapshot, selection)
    for path, expected in zip(_export_paths(root, selection), exports, strict=True):
        if not path.is_file() or path.read_bytes() != expected:
            raise AcquisitionError(f"exported acquisition artifact differs: {path}")
    return exports[0]


def verified_blob_reader(
    root: Path, previous: Selection, *, fallback: _ReadBlob = fetch_blob
) -> _ReadBlob:
    """Reuse verified bytes from the same commit and recheck each read."""
    manifest = json.loads(verify(root, previous))
    snapshot = safe_path(root, _snapshot_path(previous))
    records = {record["path"]: record for record in manifest["files"]}

    def read(commit: str, path: str, size: int) -> bytes:
        record = records.get(path)
        if commit != previous.upstream_commit or record is None:
            return fallback(commit, path, size)
        if size != record["size"]:
            raise AcquisitionError(
                f"source size disagrees with verified snapshot: {path}"
            )
        with safe_path(snapshot, path).open("rb") as stream:
            content = stream.read(size + 1)
        if verify_blob(content, size, record["blob_id"]) != record["sha256"]:
            raise AcquisitionError(
                f"source SHA-256 disagrees with verified snapshot: {path}"
            )
        return content

    return read


def acquire(
    root: Path,
    selection: Selection,
    *,
    read_blob: _ReadBlob = fetch_blob,
    check_route: Callable[[str], None] = verify_route,
) -> Path:
    """Publish a verified snapshot and export its manifest and report."""
    snapshot = safe_path(root, _snapshot_path(selection))
    export_paths = _export_paths(root, selection)
    if snapshot.exists():
        exports = _verify_snapshot(snapshot, selection)
    else:
        captured = _capture(selection, read_blob)
        manifest = _json_bytes(_manifest(selection, captured))
        for article in selection.articles:
            check_route(str(article.canonical_url))
        exports = (manifest, _report(selection, captured))
        for path, content in zip(export_paths, exports, strict=True):
            if path.exists() and (not path.is_file() or path.read_bytes() != content):
                raise AcquisitionError(f"existing acquisition artifact differs: {path}")
        snapshot.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix=".stage-", dir=snapshot.parent) as directory:
            staging = Path(directory)
            for path, item in captured.items():
                destination = safe_path(staging, path)
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(item.content)
            (staging / ".acquisition").mkdir()
            (staging / _MANIFEST).write_bytes(exports[0])
            (staging / _REPORT).write_bytes(exports[1])
            _verify_snapshot(staging, selection)
            staging.rename(snapshot)
    for path, content in zip(export_paths, exports, strict=True):
        _write_export(path, content)
    return snapshot


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selection", required=True, type=Path)
    parser.add_argument(
        "--reuse-selection", type=Path, help="Reuse bytes from a verified snapshot"
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--inspect", action="store_true", help="Review approved sources in memory"
    )
    mode.add_argument(
        "--verify", action="store_true", help="Verify a published snapshot offline"
    )
    options = parser.parse_args(argv)
    if options.reuse_selection and (options.inspect or options.verify):
        parser.error("--reuse-selection is available for acquisition only")
    try:
        selection = Selection.model_validate_json(options.selection.read_bytes())
        if options.inspect:
            captured = _capture(selection, fetch_blob)
            missing, unused = _dependency_status(selection, captured)
            print(
                _json_bytes(
                    {
                        "missing_dependencies": missing,
                        "unused_dependencies": unused,
                        "review_notes": {
                            path: item.inventory.review_notes
                            for path, item in captured.items()
                            if item.inventory and item.inventory.review_notes
                        },
                    }
                ).decode(),
                end="",
            )
        elif options.verify:
            verify(Path.cwd(), selection)
            print(f"Verified {selection.snapshot_id} offline.")
        else:
            reader = fetch_blob
            if options.reuse_selection is not None:
                previous = Selection.model_validate_json(
                    options.reuse_selection.read_bytes()
                )
                reader = verified_blob_reader(Path.cwd(), previous, fallback=reader)
            destination = acquire(Path.cwd(), selection, read_blob=reader)
            print(
                f"Acquired {len(selection.articles)} primary articles at {destination}."
            )
    except (AcquisitionError, OSError, ValueError) as error:
        print(f"Acquisition failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
