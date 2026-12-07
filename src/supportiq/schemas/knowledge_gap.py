"""Stage 4.4 contracts for owner-scoped review of minimized operational signals."""

from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, Field, model_validator

from supportiq.schemas._common import SHA256, GitCommit, RecordId, VersionedRecord
from supportiq.schemas.persistence import (
    Feedback,
    FeedbackCode,
    Language,
    Observation,
    ReleaseId,
    SignalReason,
)

type Disposition = Literal[
    "corpus_gap",
    "retrieval_or_selection",
    "ambiguous_request",
    "citation_issue",
    "language_issue",
    "other_dissatisfaction",
    "insufficient_information",
]
type Severity = Literal["unrated", "low", "medium", "high"]
type Lifecycle = Literal[
    "new", "investigating", "confirmed", "dismissed", "resolved", "reopened"
]
type BucketKind = Literal["shared_source", "unanchored_feedback", "no_evidence"]
type Count = Annotated[int, Field(strict=True, ge=0)]


class OwnerReviewContext(VersionedRecord):
    """Server-issued only after authorization. A feedback capability cannot grant this access."""

    owner_id: UUID
    review_domain_id: UUID


class ReviewWindow(VersionedRecord):
    review_domain_id: UUID
    start_inclusive: AwareDatetime
    end_exclusive: AwareDatetime

    @model_validator(mode="after")
    def require_ordered_window(self) -> Self:
        if self.start_inclusive >= self.end_exclusive:
            raise ValueError("review window must have a positive duration")
        return self


class SourceSection(VersionedRecord):
    """An opaque section locator resolved against the observation's verified release."""

    document_id: RecordId
    section_id: RecordId
    source_revision: GitCommit


class ObservationSignal(VersionedRecord):
    review_domain_id: UUID
    observation_scope: UUID
    observed_at: AwareDatetime
    observation: Observation
    feedback: Feedback | None = None
    feedback_at: AwareDatetime | None = None
    selected_section: SourceSection | None = None

    @model_validator(mode="after")
    def require_linked_feedback(self) -> Self:
        if self.feedback is None:
            if self.feedback_at is not None or self.selected_section is not None:
                raise ValueError("feedback time and selected section require feedback")
            return self
        if self.feedback_at is None or self.feedback_at < self.observed_at:
            raise ValueError("feedback requires a timestamp at or after observation")
        if self.feedback.observation_id != self.observation.observation_id:
            raise ValueError("feedback must refer to this observation")
        if (
            self.feedback.citation is not None
            and self.feedback.citation not in self.observation.citations
        ):
            raise ValueError(
                "selected citation must have been delivered by this observation"
            )
        if self.selected_section is not None and self.feedback.citation is None:
            raise ValueError("a selected section requires a selected citation")
        return self


class DetachedFeedbackSignal(VersionedRecord):
    """Code-only input after observation expiry. Eligible for authorized aggregates only."""

    review_domain_id: UUID
    feedback_id: UUID
    feedback_at: AwareDatetime
    code: FeedbackCode


class ReviewBucket(VersionedRecord):
    """A queue of shared signals. Membership does not assert a common incident."""

    window: ReviewWindow
    rule_version: RecordId
    release_id: ReleaseId
    profile_sha256: SHA256
    kind: BucketKind
    section: SourceSection | None = None
    feedback_code: FeedbackCode | None = None
    unanswered_reason: SignalReason | None = None
    observation_count: Annotated[int, Field(strict=True, gt=0)]

    @model_validator(mode="after")
    def require_bucket_key(self) -> Self:
        required_fields = {
            "shared_source": (True, True, False),
            "unanchored_feedback": (False, True, False),
            "no_evidence": (False, False, True),
        }
        present = tuple(
            value is not None
            for value in (self.section, self.feedback_code, self.unanswered_reason)
        )
        if present != required_fields[self.kind]:
            raise ValueError("bucket key does not match its kind")
        return self


class IncidentMergeSuggestion(VersionedRecord):
    """An unapproved proposal kept separate from review bucket membership."""

    review_domain_id: UUID
    release_id: ReleaseId
    profile_sha256: SHA256
    rule_version: RecordId
    observation_ids: tuple[UUID, UUID]
    matched_section: SourceSection

    @model_validator(mode="after")
    def require_canonical_pair(self) -> Self:
        if self.observation_ids[0] >= self.observation_ids[1]:
            raise ValueError(
                "merge pair must contain two distinct IDs in ascending order"
            )
        return self


class ReviewDecision(VersionedRecord):
    review_domain_id: UUID
    review_id: UUID
    actor_id: UUID
    revision: Annotated[int, Field(strict=True, gt=0)]
    lifecycle: Lifecycle
    disposition: Disposition | None = None
    severity: Severity
    decided_at: AwareDatetime
    expires_at: AwareDatetime
    public_reproduction_id: RecordId | None = None
    corpus_check: Literal["not_checked", "pinned_sources_checked"]

    @model_validator(mode="after")
    def require_review_basis(self) -> Self:
        if self.decided_at >= self.expires_at:
            raise ValueError("review decision must expire after it was recorded")
        if (
            self.lifecycle in ("confirmed", "dismissed", "resolved")
            and self.disposition is None
        ):
            raise ValueError("a reviewed outcome requires a disposition")
        if self.disposition == "corpus_gap" and self.lifecycle in (
            "confirmed",
            "resolved",
        ):
            if (
                self.public_reproduction_id is None
                or self.corpus_check != "pinned_sources_checked"
            ):
                raise ValueError(
                    "confirming a gap requires a public reproduction and pinned-source check"
                )
        return self


class DashboardAggregate(VersionedRecord):
    """Stage 4.5 aggregate handoff with controlled dimensions and no record identifiers."""

    window: ReviewWindow
    release_id: ReleaseId | None = None
    profile_sha256: SHA256 | None = None
    language: Language | None = None
    metric: Literal[
        "observations", "no_evidence", "feedback", "detached_feedback", "review_cases"
    ]
    disposition: Disposition | None = None
    feedback_code: FeedbackCode | None = None
    denominator_unit: Literal[
        "persisted_observations", "feedback_records", "review_cases"
    ]
    disclosure: Literal["visible", "suppressed"]
    numerator: Count | None = None
    denominator: Count | None = None
    expires_at: AwareDatetime

    @model_validator(mode="after")
    def require_safe_counts(self) -> Self:
        if self.disclosure == "suppressed":
            if self.numerator is not None or self.denominator is not None:
                raise ValueError("suppressed aggregate cannot expose counts")
        elif (
            self.numerator is None
            or self.denominator is None
            or not 3 <= self.numerator <= self.denominator
        ):
            raise ValueError(
                "visible aggregates require consistent counts and at least three records"
            )
        if self.metric == "detached_feedback" and any(
            x is not None for x in (self.release_id, self.profile_sha256, self.language)
        ):
            raise ValueError("detached feedback cannot carry erased dimensions")
        return self
