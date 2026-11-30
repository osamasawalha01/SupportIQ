"""Versioned preprocessing output with a complete pinned source map."""

from hashlib import sha256
from typing import Self
from urllib.parse import quote

from pydantic import Field, model_validator

from supportiq.schemas._common import (
    SHA256,
    Contract,
    NonBlankText,
    RecordId,
    VersionedRecord,
)
from supportiq.schemas.corpus import CanonicalUrl, SourceFile, SourceSpan

from .selection import AcquisitionCategory

_UPSTREAM_BLOBS = "https://github.com/cloudflare/cloudflare-docs/blob"


class OutputSpan(Contract):
    """An inclusive line range in the prepared text and its source provenance."""

    output_start_line: int = Field(strict=True, ge=1)
    output_end_line: int = Field(strict=True, ge=1)
    source: SourceSpan
    rule: NonBlankText

    @model_validator(mode="after")
    def require_ordered_lines(self) -> Self:
        if self.output_end_line < self.output_start_line:
            raise ValueError("output end line must not precede output start line")
        return self


class EvidenceRestriction(Contract):
    """Omitted source material that requires complementary answer evidence."""

    source: SourceSpan
    kind: NonBlankText
    reason: NonBlankText


class PreparedDocument(VersionedRecord):
    """A normalized primary article before chunking or indexing."""

    document_id: RecordId
    source: SourceFile
    title: NonBlankText
    description: NonBlankText | None = None
    content_type: NonBlankText | None = None
    category: AcquisitionCategory
    canonical_url: CanonicalUrl
    source_url: NonBlankText
    attribution: NonBlankText
    license: NonBlankText
    text: NonBlankText
    text_sha256: SHA256
    source_map: tuple[OutputSpan, ...] = Field(min_length=1)
    exclusions_reviewed: bool = Field(default=False, strict=True)
    evidence_restrictions: tuple[EvidenceRestriction, ...] = ()

    @property
    def requires_additional_evidence(self) -> bool:
        return not self.exclusions_reviewed or bool(self.evidence_restrictions)

    @model_validator(mode="after")
    def verify_text_and_provenance(self) -> Self:
        if "\r" in self.text or not self.text.endswith("\n"):
            raise ValueError(
                "prepared text must use LF line endings and end with a newline"
            )
        if sha256(self.text.encode("utf-8")).hexdigest() != self.text_sha256:
            raise ValueError("prepared text SHA-256 mismatch")
        pinned_url = f"{_UPSTREAM_BLOBS}/{self.source.commit}/{quote(self.source.path)}"
        if self.source_url != pinned_url:
            raise ValueError("source URL does not match the pinned file and revision")

        checksums = {self.source.path: self.source.sha256}
        next_line = 1
        for span in self.source_map:
            if span.output_start_line != next_line:
                raise ValueError(
                    "source map must cover consecutive output lines from line 1"
                )
            file = span.source.source
            if file.commit != self.source.commit:
                raise ValueError(
                    "source map files must use the primary source revision"
                )
            if checksums.setdefault(file.path, file.sha256) != file.sha256:
                raise ValueError("each source path must have one checksum per revision")
            next_line = span.output_end_line + 1
        if next_line - 1 != self.text.count("\n"):
            raise ValueError("source map must cover every output line exactly once")
        for restriction in self.evidence_restrictions:
            file = restriction.source.source
            if (
                file.commit != self.source.commit
                or checksums.get(file.path) != file.sha256
            ):
                raise ValueError(
                    "evidence restriction must refer to a pinned document source"
                )
        return self
