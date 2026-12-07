"""Offline Stage 4.4 reference contracts. Keep outside runtime grouping imports."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field

from supportiq.schemas._common import SHA256, NonBlankText, RecordId, VersionedRecord
from supportiq.schemas.knowledge_gap import Count, Disposition, ObservationSignal

type Split = Literal["development", "acceptance"]
type Stratum = Literal["incident_variant", "hard_negative", "abstention_control"]
type LabelProvenance = Literal[
    "ai_assisted_pending_human_review", "independently_human_validated"
]


class ReferenceLabel(VersionedRecord):
    observation_id: UUID
    family_id: RecordId
    split: Split
    stratum: Stratum
    formulation: Literal["en", "msa", "jordanian_arabic", "mixed"]
    incident_id: RecordId | None
    merge_eligible: bool
    disposition: Disposition
    description: NonBlankText
    formulation_text: NonBlankText | None = None
    provenance: LabelProvenance


class FamilySplit(VersionedRecord):
    family_id: RecordId
    split: Split
    stratum: Stratum


class EvaluationFreeze(VersionedRecord):
    dataset_version: RecordId
    signals_sha256: SHA256
    references_sha256: SHA256
    family_split: tuple[FamilySplit, ...]
    observation_count: Literal[120]
    minimum_merge_precision: Literal[0.90]
    minimum_eligible_pair_recall: Literal[0.60]
    minimum_proposed_pairs: Literal[30]
    minimum_represented_true_families: Literal[3]
    performance_fixture_rows: Literal[10000]
    max_grouping_seconds: Literal[5]
    max_additional_memory_mib: Literal[256]


class FixtureSignals(VersionedRecord):
    observations: Annotated[
        tuple[ObservationSignal, ...], Field(min_length=120, max_length=120)
    ]


class FixtureReferences(VersionedRecord):
    labels: Annotated[tuple[ReferenceLabel, ...], Field(min_length=120, max_length=120)]


class PairEvaluationCounts(VersionedRecord):
    """Count unordered deduplicated pairs using an independently frozen reference set."""

    proposed_pairs: Count
    correct_proposed_pairs: Count
    reference_eligible_true_pairs: Count
    explicit_abstentions: Count
    unproposed_eligible_true_pairs: Count
    proposed_true_families: Count
