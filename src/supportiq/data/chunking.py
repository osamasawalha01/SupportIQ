"""Build and validate an offline pilot chunk dataset from verified enrichment."""

import argparse
import sys
from bisect import bisect_right
from collections import Counter
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Self

from pydantic import model_validator

from supportiq.schemas._common import NonBlankText, VersionedRecord
from supportiq.schemas.corpus import SourceFile, SourceSpan

from .acquisition_io import AcquisitionError, safe_path
from .chunk_input import load_enriched
from .chunk_models import (
    ChunkRecord,
    EvidencePolicy,
    InheritedMetadata,
    PinnedRange,
    TextRange,
)
from .chunk_report import write_report
from .chunk_structure import (
    ChunkSizing,
    Window,
    line_offsets,
    plan_chunks,
    structure_blocks,
)
from .enrichment_models import EnrichedDocument, Tag, line_sources
from .preprocess import _json, _publish


class ChunkingConfig(VersionedRecord):
    input_directory: NonBlankText
    output_directory: NonBlankText
    report_directory: NonBlankText
    sizing: ChunkSizing

    @model_validator(mode="after")
    def verify_locations(self) -> Self:
        for path, base in (
            (self.input_directory, "data/processed/enrichment/"),
            (self.output_directory, "data/processed/chunks/"),
            (self.report_directory, "reports/chunking/"),
        ):
            SourceFile.require_repository_relative_path(path)
            if not path.startswith(base):
                raise ValueError(f"{path} must be under {base}")
        return self


def _digest(content: str) -> str:
    return sha256(content.encode("utf-8")).hexdigest()


class ArticleChunker:
    """Keep one article and its validated text coordinates together."""

    def __init__(self, article: EnrichedDocument, sizing: ChunkSizing):
        self.document = article.document
        self.sizing = sizing
        self.text = self.document.text
        self.lines = [line + "\n" for line in self.text.split("\n")[:-1]]
        self.offsets = line_offsets(self.lines)
        self.origins = line_sources(self.document)
        self.blocks = structure_blocks(self.text, self.lines, self.offsets)
        self.windows = plan_chunks(self.text, self.blocks, sizing)
        self.tags = article.tags
        self.metadata = InheritedMetadata(
            title=self.document.title,
            description=self.document.description,
            primary_category=self.document.category,
            document_type=article.classification,
            secondary_categories=article.secondary_categories,
            document_tag_labels=tuple(tag.label for tag in article.tags),
            taxonomy_version=article.taxonomy_version,
        )
        self.evidence = EvidencePolicy(
            exclusions_reviewed=self.document.exclusions_reviewed,
            restrictions=self.document.evidence_restrictions,
            requires_additional_evidence=self.document.requires_additional_evidence,
        )

    def _pinned_ranges(self, start: int, end: int) -> tuple[PinnedRange, ...]:
        ranges: list[PinnedRange] = []
        first = bisect_right(self.offsets, start)
        last = bisect_right(self.offsets, end - 1)
        for index in range(first, last + 1):
            origin = self.origins[index]
            left, right = (
                max(start, self.offsets[index - 1]),
                min(end, self.offsets[index]),
            )
            if ranges:
                previous = ranges[-1]
                prior_source = previous.source
                if prior_source == origin or (
                    prior_source.source == origin.source
                    and prior_source.end_line + 1 == origin.start_line
                ):
                    combined = SourceSpan(
                        source=origin.source,
                        start_line=prior_source.start_line,
                        end_line=origin.end_line,
                    )
                    ranges[-1] = PinnedRange(
                        prepared_range=TextRange(
                            start=previous.prepared_range.start, end=right
                        ),
                        source=combined,
                    )
                    continue
            ranges.append(
                PinnedRange(
                    prepared_range=TextRange(start=left, end=right), source=origin
                )
            )
        return tuple(ranges)

    def _local_tags(self, start: int, end: int) -> tuple[Tag, ...]:
        local = []
        for tag in self.tags:
            passage = tag.evidence
            offset = self.offsets[passage.line - 1] + passage.column - 1
            if start <= offset and offset + len(passage.text) <= end:
                local.append(tag)
        return tuple(local)

    def _ids(self) -> list[str]:
        repetitions: Counter[str] = Counter()
        ids = []
        for window in self.windows:
            key = [
                self.document.document_id,
                [(heading.level, heading.title) for heading in window.heading_path],
                _digest(self.text[window.core_start : window.end]),
            ]
            identity = sha256(_json(key)).hexdigest()
            repetitions[identity] += 1
            ids.append(
                f"ck-{sha256(_json([identity, repetitions[identity]])).hexdigest()}"
            )
        return ids

    def _record(self, window: Window, chunk_id: str, ordinal: int) -> ChunkRecord:
        start, end = window.start, window.end
        doc = self.document
        return ChunkRecord(
            schema_version=1,
            chunk_id=chunk_id,
            document_id=doc.document_id,
            ordinal=ordinal,
            canonical_url=doc.canonical_url,
            source_url=doc.source_url,
            source=doc.source,
            prepared_sha256=doc.text_sha256,
            attribution=doc.attribution,
            license=doc.license,
            heading_path=window.heading_path,
            text=self.text[start:end],
            prepared_range=TextRange(start=start, end=end),
            core_range=TextRange(start=window.core_start, end=end),
            source_map=self._pinned_ranges(start, end),
            inherited=self.metadata,
            local_tags=self._local_tags(start, end),
            evidence=self.evidence,
            estimated_tokens=self.sizing.estimate(end - start),
            overlap_estimated_tokens=self.sizing.estimate(window.core_start - start),
            oversized_reason=window.oversized,
        )

    def build(self) -> list[ChunkRecord]:
        rows = [
            self._record(window, identity, ordinal)
            for ordinal, (window, identity) in enumerate(
                zip(self.windows, self._ids(), strict=True)
            )
        ]
        self.validate(rows)
        return rows

    def validate(self, rows: list[ChunkRecord]) -> None:
        """Check the emitted bundle against the prepared article and protected boundaries."""
        if len(rows) != len(self.windows):
            raise AcquisitionError("chunk count differs from deterministic plan")
        cursor = 0
        previous = None
        for ordinal, (row, window, chunk_id) in enumerate(
            zip(rows, self.windows, self._ids(), strict=True)
        ):
            start, end, core = (
                row.prepared_range.start,
                row.prepared_range.end,
                row.core_range,
            )
            expected = self._record(window, chunk_id, ordinal)
            if core.start != cursor or not self.text[core.start : core.end].strip():
                raise AcquisitionError("chunk cores must be contiguous and nonempty")
            if row != expected:
                raise AcquisitionError(
                    "chunk differs from its planned text, metadata or provenance"
                )
            if start < cursor and (
                previous is None
                or start < previous.core_range.start
                or previous.heading_path != row.heading_path
                or row.overlap_estimated_tokens > self.sizing.overlap_tokens
            ):
                raise AcquisitionError(
                    "chunk overlap crosses a boundary or exceeds its budget"
                )
            over = row.estimated_tokens > self.sizing.soft_max_tokens
            if over != (row.oversized_reason is not None) or (over and start != cursor):
                raise AcquisitionError(
                    "oversized chunks require a reason and no overlap"
                )
            cursor = end
            previous = row
        if cursor != len(self.text):
            raise AcquisitionError(
                "chunk cores do not cover the complete prepared article"
            )

        starts = [row.core_range.start for row in rows]
        for block in self.blocks:
            if block.kind is not None:
                owner = rows[bisect_right(starts, block.start) - 1]
                if owner.core_range.end < block.end:
                    raise AcquisitionError(
                        f"chunk boundary splits protected {block.kind}"
                    )
        for row in rows:
            start, cursor = row.prepared_range.start, row.core_range.start
            if start < cursor and any(
                block.kind is not None and block.start < cursor and start < block.end
                for block in self.blocks
            ):
                raise AcquisitionError("chunk overlap includes protected content")


def run_chunking(root: Path, config: ChunkingConfig) -> Path:
    parent, manifest_bytes, documents = load_enriched(root, config.input_directory)
    chunks = [
        chunk
        for article in documents
        for chunk in ArticleChunker(article, config.sizing).build()
    ]
    if len({chunk.chunk_id for chunk in chunks}) != len(chunks):
        raise AcquisitionError("chunk identifiers must be unique")
    payload = b"".join(_json(chunk.model_dump(mode="json")) for chunk in chunks)
    output = safe_path(root, config.output_directory)
    reports = safe_path(root, config.report_directory)
    destinations = {
        "chunks.jsonl": safe_path(root, f"{config.output_directory}/chunks.jsonl"),
        **{
            name: safe_path(root, f"{config.report_directory}/{name}")
            for name in ("summary.json", "report.md")
        },
        "manifest.json": safe_path(root, f"{config.output_directory}/manifest.json"),
    }
    with TemporaryDirectory(prefix="supportiq-chunking-") as temporary:
        stage = Path(temporary)
        (stage / "chunks.jsonl").write_bytes(payload)
        write_report(
            stage,
            chunks,
            documents,
            config.sizing,
            parent.snapshot_id,
            parent.upstream_commit,
        )
        (stage / "manifest.json").write_bytes(
            _json(
                {
                    "schema_version": 1,
                    "snapshot_id": parent.snapshot_id,
                    "upstream_commit": parent.upstream_commit,
                    "config": config.model_dump(mode="json"),
                    "enriched_manifest_sha256": sha256(manifest_bytes).hexdigest(),
                    "enriched_documents_sha256": parent.documents_sha256,
                    "documents": len(documents),
                    "chunks": len(chunks),
                    "chunks_sha256": sha256(payload).hexdigest(),
                    "report_sha256": {
                        name: sha256((stage / name).read_bytes()).hexdigest()
                        for name in ("summary.json", "report.md")
                    },
                }
            )
        )
        output.mkdir(parents=True, exist_ok=True)
        reports.mkdir(parents=True, exist_ok=True)
        _publish(
            {stage / name: destination for name, destination in destinations.items()}
        )
    return output


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        config = ChunkingConfig.model_validate_json(args.config.read_bytes())
        output = run_chunking(Path.cwd(), config)
    except (AcquisitionError, KeyError, OSError, TypeError, ValueError) as error:
        print(f"Chunking failed: {error}", file=sys.stderr)
        return 1
    print(f"Validated chunks written to {output}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
