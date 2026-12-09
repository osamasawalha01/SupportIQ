"""Repository contracts for trusted callers with server-derived scope."""

from datetime import datetime
from typing import Protocol
from uuid import UUID

from supportiq.schemas.persistence import (
    ChunkId,
    EvaluationRecord,
    Feedback,
    FeedbackCode,
    Observation,
)


class GrantPersistenceError(RuntimeError):
    """Allowlisted diagnostic for failed grant persistence."""

    def __init__(self, outcome: str):
        super().__init__(outcome)
        self.outcome = outcome


class RecordConflict(ValueError):
    """A previously used operation identity has a different payload."""


class UnknownEvidence(ValueError):
    """The observation is unavailable in this scope or did not deliver the citation."""


class InvalidCapability(ValueError):
    """The feedback capability is missing, expired, or revoked."""


class FeedbackRepository(Protocol):
    def issue_feedback_observation(
        self,
        scope: UUID,
        record: Observation,
        capability_sha256: str,
        expires_at: datetime,
    ) -> None: ...

    def submit_capability_feedback(
        self, capability_sha256: str, code: FeedbackCode, citation: ChunkId | None
    ) -> None: ...


class OperationalRepository(Protocol):
    def record_observation(self, scope: UUID, record: Observation) -> UUID: ...

    def record_feedback(self, scope: UUID, record: Feedback) -> UUID: ...

    def record_evaluation(self, record: EvaluationRecord) -> str: ...


class RetentionRepository(Protocol):
    def purge(self, as_of: datetime) -> tuple[int, int]: ...

    def delete_observation(self, scope: UUID, observation_id: UUID) -> bool: ...

    def delete_feedback(self, scope: UUID, feedback_id: UUID) -> bool: ...

    def delete_scope(self, scope: UUID) -> None: ...
