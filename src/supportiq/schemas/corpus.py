"""Contracts for normalized documents, chunks, and their source provenance."""

from typing import Annotated, Self
from unicodedata import category
from urllib.parse import unquote

from pydantic import (
    AfterValidator,
    Field,
    HttpUrl,
    StringConstraints,
    field_validator,
    model_validator,
)

from ._common import (
    SHA256,
    Contract,
    GitCommit,
    NonBlankText,
    RecordId,
    Topic,
    VersionedRecord,
)


def _check_canonical_url(url: HttpUrl) -> HttpUrl:
    if (
        url.scheme != "https"
        or url.host != "developers.cloudflare.com"
        or url.port != 443
    ):
        raise ValueError("canonical URL must use HTTPS on developers.cloudflare.com")
    if any(
        value is not None
        for value in (url.username, url.password, url.query, url.fragment)
    ):
        raise ValueError("canonical URL must omit credentials, query, and fragment")
    return url


def _check_anchor(anchor: str) -> str:
    # Inspect percent escapes for controls without changing the stored fragment.
    try:
        decoded = unquote(anchor, errors="strict")
    except UnicodeDecodeError as error:
        raise ValueError("anchor percent escapes must encode valid UTF-8") from error
    if any(category(character) == "Cc" for character in decoded):
        raise ValueError("anchor must omit control characters")
    return anchor


CanonicalUrl = Annotated[HttpUrl, AfterValidator(_check_canonical_url)]
_Anchor = Annotated[
    str,
    StringConstraints(strict=True, pattern=r"^(?:[^#%\s]|%[0-9a-fA-F]{2})+$"),
    AfterValidator(_check_anchor),
]

# Device names are reserved in every Windows directory, including with an extension.
_WINDOWS_DEVICE_NAMES = frozenset(
    {
        "CON",
        "PRN",
        "AUX",
        "NUL",
        "CONIN$",
        "CONOUT$",
        *(f"{name}{digit}" for name in ("COM", "LPT") for digit in "123456789¹²³"),
    }
)


class SourceFile(Contract):
    """A repository file identified by revision and checksum of its raw bytes."""

    path: NonBlankText
    commit: GitCommit
    sha256: SHA256

    @field_validator("path")
    @classmethod
    def require_repository_relative_path(cls, path: str) -> str:
        parts = path.split("/")
        if any(
            character in '<>:"\\|?*' or ord(character) < 32 for character in path
        ) or any(
            not part
            or part.endswith((".", " "))
            or part.partition(".")[0].rstrip(" ").upper() in _WINDOWS_DEVICE_NAMES
            for part in parts
        ):
            raise ValueError("source path must be a portable repository-relative path")
        return path


class SourceSpan(Contract):
    """An inclusive, one-based line range in a pinned source file."""

    source: SourceFile
    start_line: int = Field(ge=1, strict=True)
    end_line: int = Field(ge=1, strict=True)

    @model_validator(mode="after")
    def require_ordered_lines(self) -> Self:
        if self.end_line < self.start_line:
            raise ValueError("end_line must be greater than or equal to start_line")
        return self


def _check_snapshot(spans: tuple[SourceSpan, ...]) -> tuple[SourceSpan, ...]:
    sources = {span.source for span in spans}
    if len({source.commit for source in sources}) > 1:
        raise ValueError("source spans must come from the same revision")
    if len(sources) != len({source.path for source in sources}):
        raise ValueError("each source path must have one checksum per revision")
    return spans


_SourceSpans = Annotated[
    tuple[SourceSpan, ...], Field(min_length=1), AfterValidator(_check_snapshot)
]


class DocumentMetadata(Contract):
    """Descriptive metadata and attribution carried with a normalized article."""

    title: NonBlankText
    topic: Topic
    canonical_url: CanonicalUrl
    attribution: NonBlankText
    license: NonBlankText
    description: NonBlankText | None = None
    content_type: NonBlankText | None = None


class Document(VersionedRecord):
    """A normalized article with its primary file and contributing source spans."""

    document_id: RecordId
    metadata: DocumentMetadata
    source: SourceFile
    text: NonBlankText
    source_spans: _SourceSpans

    @model_validator(mode="after")
    def check_primary_source(self) -> Self:
        if self.source_spans[0].source.commit != self.source.commit:
            raise ValueError(
                "document and source spans must come from the same revision"
            )
        if any(
            span.source.path == self.source.path
            and span.source.sha256 != self.source.sha256
            for span in self.source_spans
        ):
            raise ValueError("the primary source path has a conflicting checksum")
        return self


class Chunk(VersionedRecord):
    """A passage with its parent document, section context, and citation targets."""

    chunk_id: RecordId
    document_id: RecordId
    ordinal: int = Field(ge=0, strict=True)
    topic: Topic
    canonical_url: CanonicalUrl
    heading_path: tuple[NonBlankText, ...]
    anchor: _Anchor | None = None
    text: NonBlankText
    source_spans: _SourceSpans
