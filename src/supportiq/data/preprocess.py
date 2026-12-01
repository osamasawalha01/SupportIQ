"""Build source-mapped Markdown from a verified, local Cloudflare snapshot."""

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from collections.abc import Iterator
from dataclasses import dataclass, field
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from typing import Self

from pydantic import Field, model_validator

from supportiq.schemas._common import VersionedRecord
from supportiq.schemas.corpus import SourceFile, SourceSpan

from .acquire import verify
from .acquisition_io import AcquisitionError, safe_path
from .evidence_review import (
    EvidenceReview,
    ExclusionReview,
    ReviewKey,
    annotate_issues,
    review_index,
)
from .mdx_inventory import _read_render, _tag_end, resolve_render_path
from .mdx_normalize import (
    ContentIssue,
    MappedLine,
    _attributes,
    literal_render_parameters,
    normalize_lines,
)
from .preprocess_models import OutputSpan, PreparedDocument
from .preprocess_report import write_review
from .selection import Selection
from .source_parse import (
    ParsedSource,
    markdown_evidence,
    markdown_metrics,
    parse_source,
)

_RENDER = re.compile(r"^([ \t]*)<([A-Za-z][\w.:]*)(?=[\s/>]|$)")
_INLINE_RENDER = re.compile(r"<Render(?=[\s/>]|$)")


class PreprocessConfig(VersionedRecord):
    """Paths and per-article limits for a reproducible offline build."""

    selection: str
    output_directory: str
    report_directory: str
    eda_summary: str | None = None
    evidence_review: str | None = None
    extended_mdx: bool = Field(default=False, strict=True)
    max_dependency_depth: int = Field(default=8, strict=True, ge=0, le=32)
    max_render_references: int = Field(default=512, strict=True, gt=0)
    max_expanded_lines: int = Field(default=20_000, strict=True, gt=0)
    max_expanded_bytes: int = Field(default=2_097_152, strict=True, gt=0)

    @model_validator(mode="after")
    def check_paths(self) -> Self:
        locations = [
            (self.selection, "data/manifests/"),
            (self.output_directory, "data/processed/"),
            (self.report_directory, "reports/preprocessing/"),
        ]
        if self.eda_summary is not None:
            locations.append((self.eda_summary, "reports/eda/"))
        if self.evidence_review is not None:
            locations.append((self.evidence_review, "config/preprocess/"))
        for path, prefix in locations:
            SourceFile.require_repository_relative_path(path)
            if not path.startswith(prefix):
                raise ValueError(f"{path} must be under {prefix}")
        return self


@dataclass(frozen=True)
class _Source:
    file: SourceFile
    parsed: ParsedSource
    raw_bytes: int
    dependencies: tuple[dict, ...]


def _json(value: object) -> bytes:
    return (
        json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n"
    ).encode("utf-8")


def _load_sources(snapshot: Path, manifest: dict) -> dict[str, _Source]:
    sources = {}
    for record in manifest["files"]:
        path = record["path"]
        if record["role"] == "license_notice":
            continue
        file = SourceFile(
            path=path, commit=manifest["upstream_commit"], sha256=record["sha256"]
        )
        with safe_path(snapshot, path).open("rb") as stream:
            raw = stream.read(record["size"] + 1)
        if len(raw) != record["size"] or sha256(raw).hexdigest() != file.sha256:
            raise AcquisitionError(f"source bytes changed during preprocessing: {path}")
        try:
            parsed = parse_source(raw)
        except ValueError as error:
            raise AcquisitionError(
                f"cannot parse pinned source {path}: {error}"
            ) from error
        sources[path] = _Source(
            file, parsed, len(raw), tuple(record["text_dependencies"])
        )
    return sources


@dataclass(frozen=True)
class _Render:
    target: str
    source: SourceSpan
    indent: str
    next_index: int
    prefix: str
    suffix: str
    parameters: dict[str, str]


def _render(
    lines: tuple[MappedLine, ...],
    index: int,
    target: str,
    *,
    extended: bool = False,
) -> _Render:
    """Recognize a literal block at a manifest-declared location, including multiline tags."""
    first = lines[index]
    path = first.source.source.path
    location = f"{path}:{first.source.start_line}"
    match = _RENDER.match(first.text)
    if match is None and extended:
        match = _INLINE_RENDER.search(first.text)
    if match is None:
        raise AcquisitionError(f"{location}: Render must start on its own line")
    # A bounded JSX opener can span multiple consecutive physical lines.
    stop = min(len(lines), index + 64)
    text = "\n".join(line.text for line in lines[index:stop])
    end = _tag_end(text, match.end())
    if end is None:
        raise AcquisitionError(f"{location}: unclosed or oversized Render tag")
    attr = text[match.end() : end]
    actual, flags = _read_render(attr, location)
    physical = (
        resolve_render_path(actual, first.source.source.commit) if extended else actual
    )
    allowed = {"Render params requires review"} if extended else set()
    if physical != target or flags - allowed or not attr.rstrip().endswith("/"):
        raise AcquisitionError(f"{location}: unexpected Render target or properties")
    remainder = text[end + 1 :].partition("\n")[0]
    if remainder.strip() and not extended:
        raise AcquisitionError(f"{location}: unexpected text after Render")
    last_index = index + text.count("\n", 0, end)
    span = SourceSpan(
        source=first.source.source,
        start_line=first.source.start_line,
        end_line=lines[last_index].source.end_line,
    )
    prefix = text[: match.start()] if extended else ""
    indent = first.text[: len(first.text) - len(first.text.lstrip(" \t"))]
    parameters = {}
    if flags:
        _, expressions = _attributes(attr)
        if set(expressions) != {"params"}:
            raise AcquisitionError(
                f"{location}: Render params must be a literal object"
            )
        try:
            parameters = literal_render_parameters(expressions["params"])
        except ValueError as error:
            raise AcquisitionError(f"{location}: {error}") from error
    return _Render(target, span, indent, last_index + 1, prefix, remainder, parameters)


@dataclass
class _Expansion:
    config: PreprocessConfig
    sources: dict[str, _Source]
    partial_paths: set[str]
    article_id: str
    edges: list[dict]
    issues: list[dict]
    render_context: dict[tuple[str, int], str] = field(default_factory=dict)

    def record_issue(self, issue: ContentIssue) -> None:
        self.issues.append(
            {
                "article_id": self.article_id,
                "source": issue.source.model_dump(mode="json"),
                "kind": issue.kind,
                "reason": issue.reason,
                "disposition": issue.disposition,
            }
        )

    def expand(
        self,
        path: str,
        parents: tuple[str, ...] = (),
        indent: str = "",
        parameters: dict[str, str] | None = None,
    ) -> Iterator[MappedLine]:
        if path in parents:
            raise AcquisitionError(
                f"circular Render dependency: {' -> '.join((*parents, path))}"
            )
        if len(parents) > self.config.max_dependency_depth:
            raise AcquisitionError(f"maximum Render dependency depth exceeded: {path}")
        source = self.sources[path]
        refs = {ref["line"]: ref["path"] for ref in source.dependencies}
        if len(refs) != len(source.dependencies):
            raise AcquisitionError(
                f"multiple Render calls on the same source line: {path}"
            )
        normalized, issues = normalize_lines(
            source.parsed.lines,
            source.file,
            render_lines=frozenset(refs),
            extended=self.config.extended_mdx,
            parameters=parameters,
        )
        for issue in issues:
            self.record_issue(issue)
        index = 0
        while index < len(normalized):
            entry = normalized[index]
            target = refs.pop(entry.source.start_line, None)
            if target is None:
                yield MappedLine(
                    indent + entry.text
                    if indent and entry.text.strip()
                    else entry.text,
                    entry.source,
                    "indented_partial"
                    if indent and entry.rule == "verbatim"
                    else entry.rule,
                )
                index += 1
                continue
            if target not in self.partial_paths or target not in self.sources:
                raise AcquisitionError(
                    f"Render target is outside verified partials: {target}"
                )
            render = _render(
                normalized, index, target, extended=self.config.extended_mdx
            )
            if len(self.edges) >= self.config.max_render_references:
                raise AcquisitionError(f"maximum Render references exceeded: {path}")
            edge = {
                "article_id": self.article_id,
                "location": render.source.model_dump(mode="json"),
                "target": self.sources[target].file.model_dump(mode="json"),
                "depth": len(parents) + 1,
            }
            if render.parameters:
                edge["literal_parameters"] = render.parameters
            self.edges.append(edge)
            if render.prefix.strip() or render.suffix.strip():
                self.render_context[(path, render.source.start_line)] = (
                    render.prefix.rstrip() + "\n" + render.suffix.lstrip()
                )
            if render.prefix.strip():
                yield MappedLine(
                    indent + render.prefix.rstrip(), render.source, "render_context"
                )
            child_indent = indent + render.indent
            if re.match(r"^\s*(?:[-+*]|\d+\.)\s", render.prefix):
                child_indent += "  "
            yield from self.expand(
                target, (*parents, path), child_indent, render.parameters
            )
            if render.suffix.strip():
                yield MappedLine(
                    indent + render.suffix.lstrip(), render.source, "render_context"
                )
            index = render.next_index
        if refs:
            raise AcquisitionError(
                f"declared Render locations were not found in {path}"
            )

    def bounded_lines(self, path: str) -> list[MappedLine]:
        result = []
        byte_count = 0
        for entry in self.expand(path):
            byte_count += len(entry.text.encode("utf-8")) + 1
            if (
                len(result) >= self.config.max_expanded_lines
                or byte_count > self.config.max_expanded_bytes
            ):
                raise AcquisitionError(
                    f"expanded article exceeds configured bounds: {path}"
                )
            result.append(entry)
        return result


def _source_map(lines: list[MappedLine]) -> tuple[OutputSpan, ...]:
    ranges = []
    for number, line in enumerate(lines, 1):
        if ranges:
            previous = ranges[-1]
            if (
                previous.rule == line.rule
                and previous.source.source == line.source.source
                and previous.source.end_line + 1 == line.source.start_line
                and line.source.start_line == line.source.end_line
                and previous.source.end_line - previous.source.start_line
                == previous.output_end_line - previous.output_start_line
            ):
                ranges[-1] = OutputSpan(
                    output_start_line=previous.output_start_line,
                    output_end_line=number,
                    source=SourceSpan(
                        source=line.source.source,
                        start_line=previous.source.start_line,
                        end_line=line.source.end_line,
                    ),
                    rule=line.rule,
                )
                continue
        ranges.append(
            OutputSpan(
                output_start_line=number,
                output_end_line=number,
                source=line.source,
                rule=line.rule,
            )
        )
    return tuple(ranges)


def _attribute(parsed: ParsedSource, name: str) -> str | None:
    value = parsed.metadata.get(name)
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise AcquisitionError(f"frontmatter {name} must be nonblank text")
    return value


def _review_article(
    document: PreparedDocument,
    lines: list[MappedLine],
    expansion: _Expansion,
    path: str,
    outlier: bool,
) -> dict:
    source = expansion.sources[path]
    parsed = source.parsed
    render_lines = {
        number
        for edge in expansion.edges
        if edge["depth"] == 1
        for number in range(
            edge["location"]["start_line"], edge["location"]["end_line"] + 1
        )
    }
    # Markdown can interpret an MDX tag directly under a footnote definition
    # as a reference destination. Resolved Render openers are not Markdown.
    primary = "\n".join(
        expansion.render_context.get((path, line.number), "")
        if line.number in render_lines
        else line.text
        for line in parsed.lines
    )
    before = markdown_metrics(primary)
    after = markdown_metrics(document.text)
    code_preserved = True
    verbatim_preserved = True
    for entry in lines:
        span = entry.source
        origin = expansion.sources.get(span.source.path)
        if origin is None or span.source != origin.file:
            raise AcquisitionError(f"source map has unverified provenance in {path}")
        mapped = origin.parsed.lines
        if (
            not mapped
            or not mapped[0].number
            <= span.start_line
            <= span.end_line
            <= mapped[-1].number
        ):
            raise AcquisitionError(
                f"source map points outside body lines in {path}: {span}"
            )
        offset = mapped[0].number
        original = mapped[span.start_line - offset]
        if entry.rule == "verbatim" and entry.text != original.text:
            verbatim_preserved = False
        if original.kind == "code" and (
            span.start_line != span.end_line
            or not entry.text.endswith(original.text)
            or entry.text[: len(entry.text) - len(original.text)].strip()
        ):
            code_preserved = False
    emitted = {(entry.source.source.path, entry.source.start_line) for entry in lines}
    paths = {path, *(edge["target"]["path"] for edge in expansion.edges)}
    for source_path in paths:
        protected = expansion.sources[source_path].parsed.lines
        if any(
            line.kind == "code" and (source_path, line.number) not in emitted
            for line in protected
        ):
            code_preserved = False
    if not code_preserved or not verbatim_preserved:
        raise AcquisitionError(f"protected source text changed in {path}")
    primary_evidence = markdown_evidence(primary)
    prepared_evidence = markdown_evidence(document.text)
    changed = [
        name
        for name, items in primary_evidence.items()
        if not _is_subsequence(items, prepared_evidence[name])
    ]
    if changed:
        raise AcquisitionError(
            f"primary Markdown evidence changed structure or order in {path}: {', '.join(changed)}"
        )
    return {
        "path": path,
        "category": document.category,
        "document_id": document.document_id,
        "before": {**before, "bytes": source.raw_bytes, "lines": len(parsed.lines)},
        "after": {
            **after,
            "bytes": len(document.text.encode("utf-8")),
            "lines": len(lines),
        },
        "code_preserved": code_preserved,
        "markdown_preserved": True,
        "source_map_verified": True,
        "missing_optional_metadata": [
            name
            for name in ("description", "content_type")
            if getattr(document, name) is None
        ],
        "retained": True,
        "outlier": outlier,
        "transformations": dict(
            Counter(line.rule for line in lines if line.rule != "verbatim")
        ),
        "issues": len(expansion.issues),
    }


def _is_subsequence(expected: list, actual: list) -> bool:
    remaining = iter(actual)
    return all(any(item == candidate for candidate in remaining) for item in expected)


def _duplicate_groups(digests: Iterator[tuple[str, str]]) -> list[list[str]]:
    by_digest = defaultdict(list)
    for path, digest in digests:
        by_digest[digest].append(path)
    return sorted(sorted(paths) for paths in by_digest.values() if len(paths) > 1)


def _publish(staged: dict[Path, Path]) -> None:
    for destination in staged.values():
        if destination.exists() and not destination.is_file():
            raise AcquisitionError(
                f"preprocessing export is not a regular file: {destination}"
            )
    # Prepare every replacement before replacing any export. A file created beside
    # the destination inherits its directory's access policy on Windows.
    pending = {}
    try:
        for artifact, destination in staged.items():
            with NamedTemporaryFile(
                dir=destination.parent,
                prefix=".preprocess-",
                suffix=".tmp",
                delete=False,
            ) as stream:
                pending[Path(stream.name)] = destination
                stream.write(artifact.read_bytes())
        for temporary, destination in pending.items():
            temporary.replace(destination)
    finally:
        for temporary in pending:
            temporary.unlink(missing_ok=True)


def _prepare_article(
    record: dict,
    config: PreprocessConfig,
    sources: dict[str, _Source],
    partials: set[str],
    outliers: set[str],
    exclusion_entries: dict[ReviewKey, ExclusionReview] | None,
    reviewed_locations: set[ReviewKey],
) -> tuple[PreparedDocument, dict, _Expansion]:
    path = record["path"]
    source = sources[path]
    expansion = _Expansion(config, sources, partials, record["article_id"], [], [])
    lines = expansion.bounded_lines(path)
    text = "".join(line.text + "\n" for line in lines)
    restrictions = annotate_issues(
        expansion.issues,
        exclusion_entries,
        reviewed_locations,
    )
    document = PreparedDocument(
        schema_version=1,
        document_id=record["article_id"],
        category=record["category"],
        title=_attribute(source.parsed, "title"),
        description=_attribute(source.parsed, "description"),
        content_type=_attribute(source.parsed, "pcx_content_type"),
        canonical_url=record["canonical_url"],
        source_url=record["source_url"],
        attribution=record["attribution"],
        license=record["license"],
        source=source.file,
        text_sha256=sha256(text.encode("utf-8")).hexdigest(),
        text=text,
        source_map=_source_map(lines),
        exclusions_reviewed=exclusion_entries is not None,
        evidence_restrictions=restrictions,
    )
    review = _review_article(document, lines, expansion, path, path in outliers)
    review["requires_additional_evidence"] = document.requires_additional_evidence
    return document, review, expansion


def run_preprocessing(root: Path, config: PreprocessConfig) -> Path:
    """Verify immutable inputs, build all records, verify again, and publish."""
    output = safe_path(root, config.output_directory)
    report_dir = safe_path(root, config.report_directory)
    selection = Selection.model_validate_json(
        safe_path(root, config.selection).read_bytes()
    )
    manifest_path = f"data/manifests/{selection.snapshot_id}.corpus.json"
    raw_manifest = verify(root, selection)
    manifest = json.loads(raw_manifest)
    manifest_digest = sha256(raw_manifest).hexdigest()
    review_digest = None
    exclusion_entries = None
    reviewed_locations = set()
    if config.evidence_review is not None:
        review_bytes = safe_path(root, config.evidence_review).read_bytes()
        review = EvidenceReview.model_validate_json(review_bytes)
        exclusion_entries = review_index(
            review, selection.snapshot_id, selection.upstream_commit
        )
        review_digest = sha256(review_bytes).hexdigest()
    eda = None
    eda_digest = None
    outliers = set()
    if config.eda_summary is not None:
        eda_bytes = safe_path(root, config.eda_summary).read_bytes()
        eda = json.loads(eda_bytes)
        eda_digest = sha256(eda_bytes).hexdigest()
        if eda.get("inputs", {}).get("manifest_sha256") != manifest_digest:
            raise AcquisitionError(
                "EDA summary does not match the verified corpus manifest"
            )
        outliers = {row["path"] for row in eda["outliers"]["bytes"]["documents"]}

    snapshot = safe_path(root, manifest["raw_snapshot_path"])
    sources = _load_sources(snapshot, manifest)
    primary = [row for row in manifest["files"] if row["role"] == "primary_article"]
    partials = {
        row["path"] for row in manifest["files"] if row["role"] == "text_dependency"
    }
    documents, reviews, edges, issues = [], [], [], []
    for record in primary:
        document, review, expansion = _prepare_article(
            record,
            config,
            sources,
            partials,
            outliers,
            exclusion_entries,
            reviewed_locations,
        )
        documents.append(document)
        reviews.append(review)
        edges.extend(expansion.edges)
        issues.extend(expansion.issues)
    if exclusion_entries is not None and exclusion_entries.keys() != reviewed_locations:
        raise AcquisitionError("evidence review contains unused exclusion locations")
    duplicates = {
        "raw_exact_groups": _duplicate_groups(
            (row["path"], row["sha256"]) for row in primary
        ),
        "normalized_exact_groups": _duplicate_groups(
            (doc.source.path, doc.text_sha256) for doc in documents
        ),
        "policy": "retain provenance; report candidates without removing articles",
        "raw_eda_similarity": eda["duplicates"] if eda else None,
    }
    dataset = b"".join(_json(doc.model_dump(mode="json")) for doc in documents)
    output_manifest = {
        "schema_version": 1,
        "snapshot_id": selection.snapshot_id,
        "upstream_commit": selection.upstream_commit,
        "acquisition_manifest": manifest_path,
        "acquisition_manifest_sha256": manifest_digest,
        "eda_summary_sha256": eda_digest,
        "evidence_review_sha256": review_digest,
        "config": config.model_dump(
            mode="json", exclude=set() if config.extended_mdx else {"extended_mdx"}
        ),
        "parser_versions": {
            name: version(name) for name in ("markdown-it-py", "PyYAML")
        },
        "documents": len(documents),
        "documents_sha256": sha256(dataset).hexdigest(),
        "license_policy": manifest["license_policy"],
        "raw_integrity": "verified before and after preprocessing",
    }
    with TemporaryDirectory(prefix="supportiq-preprocess-") as private:
        staging = Path(private)
        (staging / "documents.jsonl").write_bytes(dataset)
        report_stage = staging / "report"
        write_review(
            report_stage,
            snapshot_id=selection.snapshot_id,
            commit=selection.upstream_commit,
            license=manifest["license_policy"]["documentation"],
            documents=reviews,
            dependency_edges=edges,
            unresolved=issues,
            eda_before=eda,
            duplicates=duplicates,
        )
        report_artifacts = sorted(report_stage.iterdir())
        output_manifest["report_sha256"] = {
            path.name: sha256(path.read_bytes()).hexdigest()
            for path in report_artifacts
        }
        (staging / "manifest.json").write_bytes(_json(output_manifest))
        verify(root, selection)
        staged = {
            staging / "documents.jsonl": safe_path(
                root, f"{config.output_directory}/documents.jsonl"
            ),
        }
        staged.update(
            {
                artifact: safe_path(root, f"{config.report_directory}/{artifact.name}")
                for artifact in report_artifacts
            }
        )
        staged[staging / "manifest.json"] = safe_path(
            root, f"{config.output_directory}/manifest.json"
        )
        output.mkdir(parents=True, exist_ok=True)
        report_dir.mkdir(parents=True, exist_ok=True)
        _publish(staged)
    return output


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    options = parser.parse_args(argv)
    try:
        config = PreprocessConfig.model_validate_json(options.config.read_bytes())
        output = run_preprocessing(Path.cwd(), config)
    except (AcquisitionError, OSError, ValueError) as error:
        print(f"Preprocessing failed: {error}", file=sys.stderr)
        return 1
    print(f"Normalized corpus written to {output}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
