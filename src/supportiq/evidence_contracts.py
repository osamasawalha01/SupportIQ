"""Version-one evidence API contracts shared by local clients."""

from typing import Annotated, Literal, Self
from urllib.parse import quote

from pydantic import (
    UUID4,
    AwareDatetime,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from supportiq.schemas._common import Contract
from supportiq.schemas.corpus import CanonicalUrl, SourceSpan
from supportiq.schemas.persistence import ChunkId, FeedbackCode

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
    "feedback_unavailable",
    "invalid_feedback_capability",
    "feedback_citation_unavailable",
    "feedback_conflict",
]
type Capability = Annotated[str, Field(strict=True, pattern=r"^[A-Za-z0-9_-]{43}$")]


class FeedbackGrant(Contract):
    capability: Capability = Field(repr=False)
    expires_at: AwareDatetime
    temporary: bool = False


class FeedbackSubmission(Contract):
    model_config = ConfigDict(hide_input_in_errors=True)

    capability: Capability = Field(repr=False)
    code: FeedbackCode
    citation: ChunkId | None = None


class FeedbackReceipt(Contract):
    status: Literal["saved"]


class ChatEvent(Contract):
    conversation: UUID4 = Field(repr=False)
    kind: Literal["resolved", "reopened", "greeting", "clarification"]
    language: Literal["en", "ar", "mixed", "und"] = "und"


class EvidenceQuery(Contract):
    model_config = ConfigDict(hide_input_in_errors=True)
    query: str = Field(strict=True, min_length=1, max_length=2000, repr=False)
    conversation: UUID4 | None = Field(default=None, repr=False)
    previous_question: str | None = Field(
        default=None, strict=True, min_length=1, max_length=2000, repr=False
    )

    @field_validator("query", "previous_question")
    @classmethod
    def validate_query(cls, query: str | None) -> str | None:
        if query is None:
            return None
        if not query.strip():
            raise ValueError("query is blank")
        query.encode("utf-8")
        if any(ord(char) < 32 and char not in "\r\n\t" for char in query):
            raise ValueError("query contains a control character")
        return query

    @property
    def retrieval_query(self) -> str:
        if self.previous_question is None:
            return self.query
        return f"{self.previous_question}\n{self.query}"

    @model_validator(mode="after")
    def bound_context(self) -> Self:
        if len(self.retrieval_query) > 2000:
            raise ValueError("combined question exceeds retrieval limit")
        return self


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
    feedback: FeedbackGrant | None = None

    @model_validator(mode="after")
    def validate_status(self) -> Self:
        if bool(self.evidence) != (self.status == "evidence_found"):
            raise ValueError("status must agree with evidence availability")
        return self


class EvidenceError(Contract):
    code: ErrorCode
    request_id: str


class Health(Contract):
    conversation_monitoring: bool = False
    status: Literal["live", "ready", "unavailable"]
    release_id: str | None = None
    compute_device: Literal["cpu", "cuda"] | None = None
    problem: Literal["cuda_unavailable"] | None = None


def pinned_source_url(span: SourceSpan) -> str:
    return (
        f"https://github.com/cloudflare/cloudflare-docs/blob/{span.source.commit}/"
        f"{quote(span.source.path, safe='/')}#L{span.start_line}-L{span.end_line}"
    )
