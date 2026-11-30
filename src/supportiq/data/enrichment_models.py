"""Versioned enrichment contracts with verifiable textual evidence."""

from typing import Literal, Self

from pydantic import Field, model_validator

from supportiq.schemas._common import Contract, NonBlankText, RecordId, VersionedRecord
from supportiq.schemas.corpus import SourceSpan

from .preprocess_models import PreparedDocument
from .selection import AcquisitionCategory

type TagKind = Literal[
    "entity", "protocol", "error_code", "symptom", "diagnostic_command"
]
type DocumentType = Literal[
    "troubleshooting", "reference", "configuration", "diagnostic_guide", "concept"
]
type EvidenceContext = Literal["heading", "prose", "shell", "inline_code"]


class TextEvidence(Contract):
    """One exact substring of a prepared line and its pinned origin."""

    line: int = Field(ge=1, strict=True)
    column: int = Field(ge=1, strict=True)
    text: NonBlankText
    source: SourceSpan
    context: EvidenceContext


class Tag(Contract):
    kind: TagKind
    label: RecordId
    evidence: TextEvidence


class TopicLink(Contract):
    category: AcquisitionCategory
    signal: RecordId
    evidence: TextEvidence


class TypeDecision(Contract):
    document_type: DocumentType | None
    basis: Literal["title", "content_type", "unmapped"]
    source_value: NonBlankText | None

    @model_validator(mode="after")
    def require_consistent_basis(self) -> Self:
        if (self.document_type is None) != (self.basis == "unmapped"):
            raise ValueError("document type and its basis disagree")
        if self.document_type is not None and self.source_value is None:
            raise ValueError("a classified document must cite a front matter value")
        return self


def line_sources(document: PreparedDocument) -> dict[int, SourceSpan]:
    """Resolve each prepared line, preserving spans for transformed passages."""
    sources = {}
    for mapping in document.source_map:
        origin = mapping.source
        same_length = (
            mapping.output_end_line - mapping.output_start_line
            == origin.end_line - origin.start_line
        )
        for line in range(mapping.output_start_line, mapping.output_end_line + 1):
            number = origin.start_line + line - mapping.output_start_line
            sources[line] = (
                SourceSpan(source=origin.source, start_line=number, end_line=number)
                if same_length
                else origin
            )
    return sources


class EnrichedDocument(VersionedRecord):
    """Add metadata around a complete, unmodified prepared article."""

    document: PreparedDocument
    taxonomy_version: RecordId
    classification: TypeDecision
    secondary_categories: tuple[TopicLink, ...]
    tags: tuple[Tag, ...]

    @model_validator(mode="after")
    def verify_evidence(self) -> Self:
        tags = {tag.label: tag.evidence for tag in self.tags}
        topics = {link.category for link in self.secondary_categories}
        if len(tags) != len(self.tags) or len(topics) != len(self.secondary_categories):
            raise ValueError("duplicate tag or secondary category")
        if self.document.category in topics:
            raise ValueError("primary category cannot also be secondary")
        expected = (
            self.document.title
            if self.classification.basis == "title"
            else self.document.content_type
        )
        if self.classification.source_value != expected:
            raise ValueError("document type source value does not match front matter")
        lines = self.document.text.split("\n")
        origins = line_sources(self.document)
        for tag in self.tags:
            evidence = tag.evidence
            if (tag.kind == "diagnostic_command") != (
                evidence.context in {"shell", "inline_code"}
            ):
                raise ValueError("tag kind does not match evidence context")
            start = evidence.column - 1
            if (
                origins.get(evidence.line) != evidence.source
                or lines[evidence.line - 1][start : start + len(evidence.text)]
                != evidence.text
            ):
                raise ValueError(
                    "tag evidence does not match the prepared text or pinned source"
                )
        for link in self.secondary_categories:
            if (
                link.evidence.context != "heading"
                or tags.get(link.signal) != link.evidence
            ):
                raise ValueError("secondary category requires a matching heading tag")
        return self
