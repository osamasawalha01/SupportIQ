"""Version-one evidence API contracts shared by local clients."""

from typing import Literal, Self
from urllib.parse import quote

from pydantic import Field, field_validator, model_validator

from supportiq.schemas._common import Contract
from supportiq.schemas.corpus import CanonicalUrl, SourceSpan

type ErrorCode = Literal[
    "invalid_request",
    "body_too_large",
    "unsupported_media_type",
    "not_ready",
    "busy",
    "retrieval_unavailable",
    "deadline_exceeded",
    "integrity_error",
    "internal_error",
]


class EvidenceQuery(Contract):
    query: str = Field(strict=True, min_length=1, max_length=2000)

    @field_validator("query")
    @classmethod
    def validate_query(cls, query: str) -> str:
        if not query.strip():
            raise ValueError("query is blank")
        query.encode("utf-8")
        if any(ord(char) < 32 and char not in "\r\n\t" for char in query):
            raise ValueError("query contains a control character")
        return query


class EvidenceItem(Contract):
    evidence_id: str
    rank: int = Field(gt=0)
    chunk_id: str
    document_id: str
    title: str
    headings: tuple[str, ...]
    excerpt: str
    canonical_url: CanonicalUrl
    source_spans: tuple[SourceSpan, ...] = Field(min_length=1)
    attribution: str
    license: str


class EvidenceResult(Contract):
    status: Literal["evidence_found", "no_eligible_evidence"]
    request_id: str
    release_id: str
    retrieval_ms: float = Field(ge=0, allow_inf_nan=False)
    evidence: tuple[EvidenceItem, ...] = Field(max_length=20)

    @model_validator(mode="after")
    def validate_status(self) -> Self:
        if bool(self.evidence) != (self.status == "evidence_found"):
            raise ValueError("status must agree with evidence availability")
        return self


class EvidenceError(Contract):
    code: ErrorCode
    request_id: str


class Health(Contract):
    status: Literal["live", "ready", "unavailable"]
    release_id: str | None = None


def pinned_source_url(span: SourceSpan) -> str:
    return (
        f"https://github.com/cloudflare/cloudflare-docs/blob/{span.source.commit}/"
        f"{quote(span.source.path, safe='/')}#L{span.start_line}-L{span.end_line}"
    )
