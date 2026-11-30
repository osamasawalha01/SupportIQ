"""Standalone, source-mapped chunk records for the six-category corpus."""

from typing import Literal, Self

from pydantic import Field, model_validator

from supportiq.schemas._common import (
    SHA256,
    Contract,
    NonBlankText,
    RecordId,
    VersionedRecord,
)
from supportiq.schemas.corpus import CanonicalUrl, SourceFile, SourceSpan

from .enrichment_models import Tag, TopicLink, TypeDecision
from .preprocess_models import EvidenceRestriction
from .selection import AcquisitionCategory

type ProtectedKind = Literal[
    "heading",
    "code",
    "table",
    "callout",
    "quote",
    "ordered_steps",
    "list",
    "unbreakable_prose",
]


class TextRange(Contract):
    """Zero-based half-open Unicode character offsets in the prepared article."""

    start: int = Field(ge=0, strict=True)
    end: int = Field(gt=0, strict=True)

    @model_validator(mode="after")
    def require_ordered(self) -> Self:
        if self.end <= self.start:
            raise ValueError("text range end must follow its start")
        return self


class PinnedRange(Contract):
    prepared_range: TextRange
    source: SourceSpan


class Heading(Contract):
    level: int = Field(ge=1, le=6, strict=True)
    line: int = Field(ge=1, strict=True)
    title: NonBlankText


class InheritedMetadata(Contract):
    title: NonBlankText
    description: NonBlankText | None
    primary_category: AcquisitionCategory
    document_type: TypeDecision
    secondary_categories: tuple[TopicLink, ...]
    document_tag_labels: tuple[RecordId, ...]
    taxonomy_version: RecordId


class EvidencePolicy(Contract):
    exclusions_reviewed: bool = Field(strict=True)
    restrictions: tuple[EvidenceRestriction, ...]
    requires_additional_evidence: bool = Field(strict=True)

    @model_validator(mode="after")
    def require_fail_closed(self) -> Self:
        if self.requires_additional_evidence != (
            not self.exclusions_reviewed or bool(self.restrictions)
        ):
            raise ValueError(
                "chunk evidence policy must carry forward article restrictions"
            )
        return self


class ChunkRecord(VersionedRecord):
    """An exact excerpt plus explicit overlap and document-level context."""

    chunk_id: RecordId
    document_id: RecordId
    ordinal: int = Field(ge=0, strict=True)
    canonical_url: CanonicalUrl
    source_url: NonBlankText
    source: SourceFile
    prepared_sha256: SHA256
    attribution: NonBlankText
    license: NonBlankText
    heading_path: tuple[Heading, ...]
    text: NonBlankText
    prepared_range: TextRange
    core_range: TextRange
    source_map: tuple[PinnedRange, ...] = Field(min_length=1)
    inherited: InheritedMetadata
    local_tags: tuple[Tag, ...]
    evidence: EvidencePolicy
    estimated_tokens: int = Field(gt=0, strict=True)
    overlap_estimated_tokens: int = Field(ge=0, strict=True)
    oversized_reason: ProtectedKind | None

    @model_validator(mode="after")
    def require_consistent_ranges(self) -> Self:
        display, core = self.prepared_range, self.core_range
        if (
            display.end != core.end
            or display.start > core.start
            or display.end - display.start != len(self.text)
        ):
            raise ValueError("chunk and core ranges do not agree with its text")
        if (self.overlap_estimated_tokens == 0) != (display.start == core.start):
            raise ValueError("overlap metadata does not match its range")
        if any(
            right.level <= left.level or right.line <= left.line
            for left, right in zip(self.heading_path, self.heading_path[1:])
        ):
            raise ValueError(
                "heading hierarchy must increase in level and source order"
            )
        cursor = display.start
        sources = {self.source.path: self.source.sha256}
        for mapping in self.source_map:
            section, origin = mapping.prepared_range, mapping.source.source
            if (
                section.start != cursor
                or origin.commit != self.source.commit
                or sources.setdefault(origin.path, origin.sha256) != origin.sha256
            ):
                raise ValueError(
                    "chunk source map is discontinuous or has unverified identity"
                )
            cursor = section.end
        if cursor != display.end:
            raise ValueError("chunk source map does not cover the excerpt")
        return self
