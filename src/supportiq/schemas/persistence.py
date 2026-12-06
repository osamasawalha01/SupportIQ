"""Minimized operational records shared by persistence providers."""

from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from supportiq.schemas._common import SHA256, RecordId

type ReleaseId = Annotated[str, Field(pattern=r"^cf-[a-f0-9]{64}$")]
type ChunkId = Annotated[RecordId, Field(max_length=128)]
type Language = Literal["en", "ar", "ar-msa", "ar-jo", "mixed", "und"]
type FeedbackCode = Literal[
    "useful",
    "irrelevant_evidence",
    "missing_detail",
    "wrong_language",
    "citation_issue",
]
type SignalReason = Literal["empty_candidates", "no_eligible_evidence"]


class _Record(BaseModel):
    model_config = ConfigDict(
        extra="forbid", frozen=True, strict=True, hide_input_in_errors=True
    )


class Observation(_Record):
    observation_id: UUID
    release_id: ReleaseId
    profile_sha256: SHA256
    language: Language
    latency_ms: Annotated[int, Field(ge=0, le=2_147_483_647)]
    citations: Annotated[tuple[ChunkId, ...], Field(max_length=100)] = ()
    unanswered_reason: SignalReason | None = None

    @model_validator(mode="after")
    def check_outcome(self) -> Self:
        if bool(self.citations) == (self.unanswered_reason is not None):
            raise ValueError(
                "record either delivered citations or a no-evidence reason"
            )
        if len(set(self.citations)) != len(self.citations):
            raise ValueError("duplicate delivered citations")
        return self


class Feedback(_Record):
    feedback_id: UUID
    observation_id: UUID
    code: FeedbackCode
    citation: ChunkId | None = None


class EvaluationRecord(_Record):
    """Identity of a verified development receipt and its MLflow run."""

    receipt_sha256: SHA256
    benchmark_sha256: SHA256
    release_id: ReleaseId
    profile_sha256: SHA256
    scorer_sha256: SHA256
    mlflow_run_id: Annotated[str, Field(pattern=r"^[a-f0-9]{32}$")]
