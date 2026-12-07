"""Domain rules and typed owner review inputs, independent of the storage adapter."""

from typing import Annotated, Literal, Protocol
from uuid import UUID

from pydantic import Field, field_validator

from supportiq.schemas._common import SHA256, VersionedRecord
from supportiq.schemas.knowledge_gap import (
    DashboardAggregate,
    Disposition,
    Lifecycle,
    ObservationSignal,
    OwnerReviewContext,
    ReviewBucket,
    ReviewDecision,
    ReviewWindow,
    Severity,
    SourceSection,
)
from supportiq.schemas.persistence import ReleaseId


class ReviewUnavailable(RuntimeError):
    """The optional local review store is unavailable."""


class ReviewConflict(ValueError):
    """The requested revision, member, or state is no longer available."""


class ObservationRef(VersionedRecord):
    scope: UUID
    observation_id: UUID


class PublicGapEvidence(VersionedRecord):
    """Allowlisted public reproduction and an attested check of a pinned source."""

    reproduction_id: UUID
    release_id: ReleaseId
    artifact_sha256: SHA256
    checked_section: SourceSection


class ReviewUpdate(VersionedRecord):
    lifecycle: Lifecycle
    disposition: Disposition | None = None
    severity: Severity
    reproduction_id: UUID | None = None


class ManualMerge(VersionedRecord):
    surviving_case: UUID
    absorbed_case: UUID
    surviving_revision: Annotated[int, Field(strict=True, gt=0)]
    absorbed_revision: Annotated[int, Field(strict=True, gt=0)]
    authorized: Literal[True]

    @field_validator("authorized", mode="before")
    @classmethod
    def require_explicit_authorization(cls, value):
        if value is not True:
            raise ValueError("explicit owner authorization is required")
        return value


class OwnerReviewReader(Protocol):
    def read_signals(
        self, owner: OwnerReviewContext, window: ReviewWindow
    ) -> tuple[ObservationSignal, ...]: ...

    def read_buckets(
        self, owner: OwnerReviewContext, window: ReviewWindow
    ) -> tuple[ReviewBucket, ...]: ...

    def read_case(self, owner: OwnerReviewContext, case_id: UUID) -> ReviewDecision: ...

    def dashboard(
        self, owner: OwnerReviewContext, window: ReviewWindow
    ) -> tuple[DashboardAggregate, ...]: ...


TRANSITIONS = {
    "new": ("investigating",),
    "investigating": ("confirmed", "dismissed"),
    "confirmed": ("resolved",),
    "dismissed": ("reopened",),
    "resolved": ("reopened",),
    "reopened": ("investigating",),
}


def validate_transition(current: Lifecycle, change: ReviewUpdate) -> None:
    if change.lifecycle not in TRANSITIONS[current]:
        raise ReviewConflict("review transition is not allowed")
    if (
        change.lifecycle in ("confirmed", "dismissed", "resolved")
        and change.disposition is None
    ):
        raise ReviewConflict("review outcome requires a disposition")
    if change.lifecycle == "dismissed" and change.disposition == "corpus_gap":
        raise ReviewConflict("a dismissed review cannot confirm a gap")
