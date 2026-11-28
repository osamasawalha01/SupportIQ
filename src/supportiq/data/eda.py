"""Profile an acquired Cloudflare snapshot offline and publish review artifacts."""

import argparse
import json
import re
import sys
from collections import Counter
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from typing import Self

from pydantic import Field, model_validator

from supportiq.schemas._common import NonBlankText, VersionedRecord

from .acquire import verify
from .acquisition_io import AcquisitionError, safe_path
from .eda_profile import profile_mdx
from .eda_report import write_report
from .eda_stats import summarize
from .selection import Selection


class EdaConfig(VersionedRecord):
    """Portable inputs and explicit thresholds for one EDA run."""

    selection: NonBlankText
    output_directory: NonBlankText
    chars_per_token: float = Field(gt=0, allow_inf_nan=False)
    near_duplicate_threshold: float = Field(gt=0, le=1)
    shingle_words: int = Field(strict=True, ge=1, le=8)
    minimum_similarity_words: int = Field(strict=True, ge=1)
    iqr_multiplier: float = Field(gt=0, allow_inf_nan=False)
    commands: tuple[NonBlankText, ...] = Field(min_length=1)
    signals: dict[NonBlankText, NonBlankText]

    @model_validator(mode="after")
    def validate_analysis_scope(self) -> Self:
        if not self.output_directory.startswith("reports/eda/"):
            raise ValueError("EDA outputs must be under reports/eda/")
        if self.minimum_similarity_words < self.shingle_words:
            raise ValueError("minimum similarity words must fit at least one shingle")
        for name, pattern in self.signals.items():
            try:
                re.compile(pattern, re.IGNORECASE)
            except re.error as error:
                raise ValueError(f"invalid coverage signal {name}: {error}") from error
        return self


def _json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)


def _profile(
    snapshot: Path, records: list[dict], config: EdaConfig
) -> tuple[list[dict], dict[str, tuple[str, ...]]]:
    documents = []
    words_by_path = {}
    for record in records:
        if record["role"] == "license_notice":
            continue
        path = record["path"]
        raw = safe_path(snapshot, path).read_bytes()
        if sha256(raw).hexdigest() != record["sha256"]:
            raise AcquisitionError(
                f"source changed after acquisition verification: {path}"
            )
        measured = profile_mdx(
            raw,
            chars_per_token=config.chars_per_token,
            commands=config.commands,
            signals=config.signals,
        )
        documents.append(
            {
                **measured.metrics,
                "path": path,
                "role": record["role"],
                "article_id": record.get("article_id"),
                "category": record.get("category"),
                "canonical_url": record.get("canonical_url"),
                "source_url": record["source_url"],
                "blob_id": record["blob_id"],
                "sha256": record["sha256"],
                "license": record["license"],
                "attribution": record["attribution"],
                "components": record["components"],
                "text_dependencies": record["text_dependencies"],
                "review_notes": record["review_notes"],
            }
        )
        words_by_path[path] = measured.similarity_words
    return documents, words_by_path


def _structure(rows: list[dict]) -> dict:
    totals: Counter[str] = Counter()
    present: Counter[str] = Counter()
    for row in rows:
        counts = {**row["structure"], "components": len(row["components"])}
        totals.update(counts)
        present.update(name for name, count in counts.items() if count)
    return {
        name: {"total": total, "documents": present[name]}
        for name, total in sorted(totals.items())
    }


def _technical(rows: list[dict]) -> dict:
    errors: Counter[str] = Counter()
    commands: Counter[str] = Counter()
    for row in rows:
        errors.update(row["technical"]["error_codes"])
        commands.update(row["technical"]["commands"])
    return {
        "error_codes": dict(errors),
        "commands": dict(commands),
        "configuration_examples": sum(
            row["technical"]["configuration_examples"] for row in rows
        ),
    }


def _dependency_metrics(rows: list[dict], primary: list[dict]) -> dict:
    graph = {
        row["path"]: {ref["path"] for ref in row["text_dependencies"]} for row in rows
    }
    referenced = set().union(*graph.values())
    articles_by_partial: dict[str, set[str]] = {}
    for row in primary:
        article = row["path"]
        pending = list(graph[article])
        seen: set[str] = set()
        while pending:
            partial = pending.pop()
            if partial in seen:
                continue
            seen.add(partial)
            articles_by_partial.setdefault(partial, set()).add(article)
            pending.extend(graph.get(partial, ()))

    notes: Counter[str] = Counter()
    affected: dict[str, set[str]] = {}
    examples = []
    for row in rows:
        for note in row["review_notes"]:
            kind = note.split(": ", 1)[-1]
            if kind.startswith(("component ", "import ")):
                continue
            notes[kind] += 1
            affected.setdefault(kind, set()).add(row["path"])
            examples.append({"path": row["path"], "note": note})
    return {
        "literal_references": sum(len(row["text_dependencies"]) for row in rows),
        "unique_referenced": len(referenced),
        "articles_with_partials": sum(bool(graph[row["path"]]) for row in primary),
        "shared_partials": [
            {"path": path, "articles": sorted(articles)}
            for path, articles in sorted(articles_by_partial.items())
            if len(articles) > 1
        ],
        "unresolved_literal": sorted(referenced - graph.keys()),
        "review_notes": [
            {"kind": kind, "count": count, "files": len(affected[kind])}
            for kind, count in sorted(notes.items())
        ],
        "review_examples": examples,
    }


def _summarize_snapshot(
    manifest: dict,
    rows: list[dict],
    words: dict[str, tuple[str, ...]],
    config: EdaConfig,
) -> dict:
    primary = [row for row in rows if row["role"] == "primary_article"]
    support = [row for row in rows if row["role"] == "text_dependency"]
    licenses = [
        record for record in manifest["files"] if record["role"] == "license_notice"
    ]
    summary = summarize(
        rows,
        words,
        near_duplicate_threshold=config.near_duplicate_threshold,
        shingle_words=config.shingle_words,
        minimum_similarity_words=config.minimum_similarity_words,
        iqr_multiplier=config.iqr_multiplier,
    )
    summary["snapshot"] = {
        "id": manifest["snapshot_id"],
        "commit": manifest["upstream_commit"],
        "raw_sha256_verified": True,
        "source_files": len(manifest["files"]),
        "primary_articles": len(primary),
        "supporting_partials": len(support),
        "license_files": len(licenses),
        "source_bytes": sum(record["size"] for record in manifest["files"]),
        "primary_bytes": sum(row["bytes"] for row in primary),
        "partial_bytes": sum(row["bytes"] for row in support),
        "license_bytes": sum(record["size"] for record in licenses),
    }
    summary["structure"] = _structure(primary)
    summary["partial_structure"] = _structure(support)
    summary["technical"] = _technical(primary)
    summary["partial_technical"] = _technical(support)
    summary["dependencies"] = _dependency_metrics(rows, primary)
    summary["encoding"] = {
        "line_endings": dict(
            Counter(row["encoding"]["line_endings"] for row in primary)
        ),
        **{
            field: sum(row["encoding"][field] for row in primary)
            for field in ("bom", "replacement_characters", "control_characters")
        },
    }
    signals = {}
    for name in sorted(config.signals):
        matches = Counter(
            row["category"]
            for row in primary
            if name in row["technical"]["coverage_signals"]
        )
        signals[name] = {
            "documents": sum(matches.values()),
            "by_category": dict(matches),
        }
    summary["coverage_signals"] = signals
    summary["settings"] = config.model_dump(mode="json")
    return summary


def _publish_artifact(staged: Path, destination: Path) -> None:
    temporary_path = None
    try:
        # Create the export beside its destination so it inherits the report folder's access.
        with NamedTemporaryFile(
            dir=destination.parent, prefix=".eda-", suffix=".tmp", delete=False
        ) as stream:
            temporary_path = Path(stream.name)
            stream.write(staged.read_bytes())
        temporary_path.replace(destination)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def run_eda(root: Path, config: EdaConfig) -> Path:
    """Check pinned inputs before and after profiling, then publish the report."""
    output = safe_path(root, config.output_directory)
    selection = Selection.model_validate_json(
        safe_path(root, config.selection).read_bytes()
    )
    verify(root, selection)
    manifest_file = safe_path(
        root, f"data/manifests/{selection.snapshot_id}.corpus.json"
    )
    manifest_bytes = manifest_file.read_bytes()
    manifest = json.loads(manifest_bytes)
    snapshot = safe_path(root, manifest["raw_snapshot_path"])
    rows, words = _profile(snapshot, manifest["files"], config)
    summary = _summarize_snapshot(manifest, rows, words, config)
    summary["schema_version"] = 1
    summary["inputs"] = {
        "manifest_sha256": sha256(manifest_bytes).hexdigest(),
        "selection_sha256": manifest["selection_sha256"],
        "software": {name: version(name) for name in ("pandas", "matplotlib")},
    }

    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".eda-", dir=output) as staging:
        temporary = Path(staging)
        (temporary / "documents.jsonl").write_bytes(
            "".join(_json(row) + "\n" for row in rows).encode("utf-8")
        )
        (temporary / "summary.json").write_bytes(
            (
                json.dumps(
                    summary,
                    indent=2,
                    sort_keys=True,
                    ensure_ascii=False,
                    allow_nan=False,
                )
                + "\n"
            ).encode("utf-8")
        )
        write_report(temporary, summary, rows)
        verify(root, selection)
        exports = [
            (path, safe_path(output, path.name)) for path in sorted(temporary.iterdir())
        ]
        for _, destination in exports:
            if destination.exists() and not destination.is_file():
                raise AcquisitionError(
                    f"EDA export is not a regular file: {destination}"
                )
        for staged, destination in exports:
            _publish_artifact(staged, destination)
    return output


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    options = parser.parse_args(argv)
    try:
        config = EdaConfig.model_validate_json(options.config.read_bytes())
        output = run_eda(Path.cwd(), config)
    except (AcquisitionError, OSError, ValueError) as error:
        print(f"EDA failed: {error}", file=sys.stderr)
        return 1
    print(f"EDA artifacts written to {output}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
