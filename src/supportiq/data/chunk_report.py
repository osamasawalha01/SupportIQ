"""Summarize sizes, completeness, overlap, and evidence restrictions."""

import json
from collections import Counter, defaultdict
from hashlib import sha256
from math import ceil
from pathlib import Path
from statistics import median

from .chunk_models import ChunkRecord
from .chunk_structure import ChunkSizing
from .enrichment_models import EnrichedDocument


def write_report(
    directory: Path,
    chunks: list[ChunkRecord],
    documents: list[EnrichedDocument],
    sizing: ChunkSizing,
    snapshot: str,
    commit: str,
) -> None:
    sizes = sorted(chunk.estimated_tokens for chunk in chunks)
    categories = Counter(chunk.inherited.primary_category for chunk in chunks)
    categories_documents = Counter(item.document.category for item in documents)
    exact_text = defaultdict(list)
    exact_cores = defaultdict(list)
    oversized, very_small = [], []
    for chunk in chunks:
        core = chunk.core_range.start - chunk.prepared_range.start
        exact_text[sha256(chunk.text.encode("utf-8")).hexdigest()].append(
            chunk.chunk_id
        )
        exact_cores[sha256(chunk.text[core:].encode("utf-8")).hexdigest()].append(
            chunk.chunk_id
        )
        descriptor = {
            "chunk_id": chunk.chunk_id,
            "document_id": chunk.document_id,
            "source_path": chunk.source.path,
            "estimated_tokens": chunk.estimated_tokens,
            "heading_path": [heading.title for heading in chunk.heading_path],
        }
        if chunk.oversized_reason:
            oversized.append({**descriptor, "reason": chunk.oversized_reason})
        if chunk.estimated_tokens < sizing.small_chunk_tokens:
            very_small.append(descriptor)
    full_duplicates = [ids for ids in exact_text.values() if len(ids) > 1]
    core_duplicates = [ids for ids in exact_cores.values() if len(ids) > 1]
    overlap = [
        chunk.overlap_estimated_tokens
        for chunk in chunks
        if chunk.overlap_estimated_tokens
    ]
    restricted = [
        chunk for chunk in chunks if chunk.evidence.requires_additional_evidence
    ]
    source_chars = sum(len(item.document.text) for item in documents)
    core_chars = sum(chunk.core_range.end - chunk.core_range.start for chunk in chunks)
    stats = {
        "schema_version": 1,
        "snapshot_id": snapshot,
        "upstream_commit": commit,
        "sizing": sizing.model_dump(mode="json"),
        "documents": len(documents),
        "chunks": len(chunks),
        "categories": {
            category: {"documents": categories_documents[category], "chunks": count}
            for category, count in sorted(categories.items())
        },
        "size_estimated_tokens": {
            "min": sizes[0],
            "median": median(sizes),
            "p90": sizes[ceil(0.9 * len(sizes)) - 1],
            "max": sizes[-1],
            "mean": sum(sizes) / len(sizes),
        },
        "coverage": {
            "prepared_characters": source_chars,
            "core_characters": core_chars,
        },
        "overlap": {
            "chunks": len(overlap),
            "maximum_estimated_tokens": max(overlap, default=0),
            "repeated_characters": sum(
                chunk.core_range.start - chunk.prepared_range.start for chunk in chunks
            ),
        },
        "duplicate_full_chunk_groups": full_duplicates,
        "duplicate_core_groups": core_duplicates,
        "oversized": oversized,
        "very_small": very_small,
        "restricted_evidence": {
            "chunks": len(restricted),
            "documents": sorted({chunk.document_id for chunk in restricted}),
            "source_restrictions": sum(
                len(item.document.evidence_restrictions) for item in documents
            ),
        },
    }
    blob = json.dumps(
        stats, sort_keys=True, ensure_ascii=False, allow_nan=False, indent=2
    )
    (directory / "summary.json").write_bytes((blob + "\n").encode("utf-8"))
    distribution = stats["size_estimated_tokens"]
    lines = [
        "# Expanded chunking quality report"
        if snapshot == "cloudflare-expanded"
        else "# Pilot chunking quality report",
        "",
        f"Snapshot `{snapshot}` at `{commit}` produced {len(chunks)} validated chunks from {len(documents)} articles.",
        f"The non-overlapping cores represent all {source_chars:,} prepared characters in order.",
        "",
        "## Size and overlap",
        "",
        f"The estimate is character count divided by {sizing.chars_per_token}, rounded up. Target {sizing.target_tokens}, soft maximum {sizing.soft_max_tokens}, and overlap budget {sizing.overlap_tokens} are provisional.",
        f"Minimum {distribution['min']}, median {distribution['median']:g}, p90 {distribution['p90']}, and maximum {distribution['max']} estimated tokens.",
        f"{len(oversized)} oversized exceptions and {len(very_small)} chunks smaller than {sizing.small_chunk_tokens} estimated tokens.",
        f"{len(overlap)} chunks reuse whole prose from the preceding core. The largest overlap is {max(overlap, default=0)} estimated tokens.",
        f"{len(full_duplicates)} full-text and {len(core_duplicates)} core exact-duplicate groups. Repeated content retains its source and identifiers.",
        "",
        "## Categories",
        "",
        "| Primary category | Articles | Chunks |",
        "| --- | ---: | ---: |",
    ]
    for category, counts in stats["categories"].items():
        lines.append(f"| {category} | {counts['documents']} | {counts['chunks']} |")
    lines.extend(["", "## Oversized exceptions", ""])
    if oversized:
        lines.extend(
            [
                "| Source | Estimated tokens | Preserved structure |",
                "| --- | ---: | --- |",
                *(
                    f"| `{row['source_path']}` | {row['estimated_tokens']} | {row['reason']} |"
                    for row in oversized
                ),
            ]
        )
    else:
        lines.append("All chunks fit within the configured soft maximum.")
    lines.extend(
        [
            "",
            "## Evidence and provenance",
            "",
            f"{len(restricted)} chunks carry an article-level evidence restriction or unreviewed policy. "
            f"The source ledger contains {stats['restricted_evidence']['source_restrictions']} restrictions.",
            "Every chunk from a restricted article carries the entire policy, even when the omitted material lies outside the chunk. "
            "Consumers must check this policy before treating a chunk as sufficient answer evidence.",
            "Citations use the verified canonical page and retain pinned file paths and inclusive line ranges for audit.",
            "",
            "Cloudflare and contributors retain source attribution under CC BY 4.0. "
            f"[Pinned license notice](https://github.com/cloudflare/cloudflare-docs/blob/{commit}/README.md#license-and-legal-notices)",
            "",
            "[Machine-readable checks and exception details](summary.json)",
            "",
        ]
    )
    (directory / "report.md").write_bytes("\n".join(lines).encode("utf-8"))
