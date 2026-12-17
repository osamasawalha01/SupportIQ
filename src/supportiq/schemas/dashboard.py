"""Stable dashboard read models without UI, database, or model dependencies."""

from datetime import date, timedelta
from typing import Annotated, Literal

from pydantic import ConfigDict, Field, model_validator

from ._common import SHA256, Contract, GitCommit, VersionedRecord
from .knowledge_gap import ReleaseId

type Count = Annotated[int, Field(strict=True, ge=0)]
type PositiveCount = Annotated[int, Field(strict=True, gt=0)]
type Duration = Annotated[float, Field(strict=True, ge=0, allow_inf_nan=False)]
type EvidenceSlice = Literal[
    "overall", "straightforward", "multi_document", "en", "msa", "ar_jo", "ar_en_mixed"
]


class OwnerLogin(Contract):
    model_config = ConfigDict(hide_input_in_errors=True)
    username: str | None = Field(default=None, strict=True, max_length=48, repr=False)
    secret: Annotated[str, Field(strict=True, max_length=64, repr=False)]


class SessionGrant(VersionedRecord):
    token: Annotated[
        str,
        Field(strict=True, pattern=r"^siq-dashboard\.[A-Za-z0-9_-]{43}$", repr=False),
    ]
    expires_in_seconds: Literal[900] = 900


class DashboardStatus(VersionedRecord):
    status: Literal["ready"] = "ready"
    persistence: Literal["configured", "disabled"]


class Fraction(Contract):
    numerator: Count
    denominator: PositiveCount

    @model_validator(mode="after")
    def validate_counts(self):
        if self.numerator > self.denominator:
            raise ValueError("numerator exceeds denominator")
        return self


class EvidenceComparison(Contract):
    baseline: Fraction
    promoted: Fraction


class HistoricalLatency(Contract):
    requests: PositiveCount
    warm_requests: PositiveCount
    warm_http_p95_ms: Duration


class RetrievalReceiptView(Contract):
    kind: Literal["historical_development"] = "historical_development"
    receipt_sha256: SHA256
    comparison_sha256: SHA256
    release_id: ReleaseId
    benchmark_version: str
    benchmark_sha256: SHA256
    scorer_version: str
    promoted_profile_sha256: SHA256
    baseline_profile_sha256: SHA256
    baseline_budget: PositiveCount
    promoted_budget: PositiveCount
    scenario_groups: PositiveCount
    scenario_families: PositiveCount
    coverage: Annotated[
        dict[EvidenceSlice, EvidenceComparison], Field(min_length=7, max_length=7)
    ]
    promoted_evidence_availability: Fraction
    paired_gains: Count
    paired_losses: Count
    baseline_latency: HistoricalLatency
    promoted_latency: HistoricalLatency


class CorpusManifestView(Contract):
    kind: Literal["release_manifest"] = "release_manifest"
    verification: Literal["manifest_only"] = "manifest_only"
    manifest_sha256: SHA256
    release_id: ReleaseId
    upstream_commit: GitCommit
    articles: PositiveCount
    chunks: PositiveCount
    restricted_articles: Fraction
    restricted_chunks: Fraction


class SyntheticGroupingView(Contract):
    kind: Literal["synthetic_evaluation"] = "synthetic_evaluation"
    partition: Literal["acceptance"] = "acceptance"
    label_review: Literal["ai_assisted_pending_human_review"] = (
        "ai_assisted_pending_human_review"
    )
    automated_merge_status: Literal["rejected"] = "rejected"
    acceptance_sha256: SHA256
    performance_sha256: SHA256
    dataset_freeze_sha256: SHA256
    observations: PositiveCount
    precision: Fraction
    eligible_pair_recall: Fraction
    false_merges: Count
    benchmark_rows: PositiveCount
    grouping_seconds: Duration
    additional_working_set_mib_upper_bound: Duration


class HistoricalDraftScore(Contract):
    model: str
    correctness: Fraction
    complete_arm: Annotated[bool, Field(strict=True)]


class GenerationDiagnosticsView(Contract):
    kind: Literal["historical_development"] = "historical_development"
    receipt_sha256: SHA256
    study: Literal["local_generator_feasibility", "groq_feasibility"]
    drafts: tuple[HistoricalDraftScore, ...]


class ArtifactUnavailable(Contract):
    state: Literal["unavailable"] = "unavailable"
    reason: Literal["missing", "malformed", "identity_mismatch", "unsupported_version"]


class DashboardReceiptViews(VersionedRecord):
    retrieval: RetrievalReceiptView | ArtifactUnavailable
    corpus: CorpusManifestView | ArtifactUnavailable
    grouping: SyntheticGroupingView | ArtifactUnavailable
    local_generation: GenerationDiagnosticsView | ArtifactUnavailable
    groq_generation: GenerationDiagnosticsView | ArtifactUnavailable
    runtime_generation: Literal["disabled"] = "disabled"
    runtime_generation_metrics: Literal["unavailable"] = "unavailable"
    independent_adjudication: Literal["pending"] = "pending"
    held_out_evaluation: Literal["deferred"] = "deferred"


class OperationalCohort(VersionedRecord):
    """The Monday date identifies a fixed UTC week. Clients do not select a window."""

    week_start_utc: date

    @model_validator(mode="after")
    def require_monday(self):
        if (
            self.week_start_utc.weekday() != 0
            or self.week_start_utc > date.max - timedelta(days=7)
        ):
            raise ValueError("UTC cohort must be a representable Monday-to-Monday week")
        return self

    @property
    def end_exclusive_utc(self) -> date:
        return self.week_start_utc + timedelta(days=7)


class OperationalMeasurement(VersionedRecord):
    """Distinguish a system outcome from a user's structured feedback signal."""

    kind: Literal["operational"] = "operational"
    cohort: OperationalCohort
    metric: Literal["no_eligible_evidence_rate", "user_reported_missing_detail"]
    state: Literal["visible", "suppressed", "disabled", "unavailable"]
    value: Fraction | None = None

    @model_validator(mode="after")
    def enforce_disclosure(self):
        if self.state != "visible":
            if self.value is not None:
                raise ValueError("withheld measurements cannot expose counts")
        elif (
            self.metric != "no_eligible_evidence_rate"
            or self.value is None
            or self.value.numerator < 3
            or self.value.denominator - self.value.numerator < 3
        ):
            raise ValueError("measurement is ineligible for numeric disclosure")
        return self
