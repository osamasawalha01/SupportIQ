"""Scenario-group contracts for the versioned multilingual benchmark."""

from collections import Counter
from datetime import date
from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from ._common import Contract, NonBlankText, RecordId, Topic, VersionedRecord
from .corpus import CanonicalUrl, SourceSpan


class BenchmarkSplit(StrEnum):
    DEVELOPMENT = "development"
    HELD_OUT = "held_out"


class BenchmarkOutcome(StrEnum):
    ANSWERABLE = "answerable"
    CLARIFICATION = "clarification"
    UNSUPPORTED_IN_DOMAIN = "unsupported_in_domain"
    OUT_OF_DOMAIN = "out_of_domain"


class PromptVariants(Contract):
    """The four prompt variants that travel together with their scenario."""

    en: NonBlankText
    msa: NonBlankText
    ar_jo: NonBlankText
    ar_en_mixed: NonBlankText


class EvidenceReference(Contract):
    """A benchmark reference to a chunk and its upstream source location."""

    chunk_id: RecordId
    canonical_url: CanonicalUrl
    source_span: SourceSpan


class AnswerableRubric(Contract):
    outcome: Literal[BenchmarkOutcome.ANSWERABLE]
    required_facts: tuple[NonBlankText, ...] = Field(min_length=1)
    evidence: tuple[EvidenceReference, ...] = Field(min_length=1)


class ClarificationRubric(Contract):
    outcome: Literal[BenchmarkOutcome.CLARIFICATION]
    missing_detail: NonBlankText
    question_goal: NonBlankText


class UnsupportedInDomainRubric(Contract):
    outcome: Literal[BenchmarkOutcome.UNSUPPORTED_IN_DOMAIN]
    missing_evidence: NonBlankText
    coverage_check: NonBlankText


class OutOfDomainRubric(Contract):
    outcome: Literal[BenchmarkOutcome.OUT_OF_DOMAIN]
    scope_boundary: NonBlankText
    expected_handling: NonBlankText


type ScenarioRubric = Annotated[
    AnswerableRubric
    | ClarificationRubric
    | UnsupportedInDomainRubric
    | OutOfDomainRubric,
    Field(discriminator="outcome"),
]


class HumanReview(Contract):
    """A recorded sign-off on the scenario and all four variants."""

    reviewer_role: NonBlankText
    reviewed_on: date


class BenchmarkScenario(Contract):
    """A support case with a single split and rubric for every language."""

    scenario_id: RecordId
    split: BenchmarkSplit
    variants: PromptVariants
    rubric: ScenarioRubric
    topic: Topic | None = None
    review: HumanReview | None = None

    @model_validator(mode="after")
    def validate_topic(self) -> Self:
        if self.rubric.outcome == BenchmarkOutcome.OUT_OF_DOMAIN:
            if self.topic is not None:
                raise ValueError(
                    "out-of-domain scenarios must omit the in-domain topic"
                )
        elif self.topic is None:
            raise ValueError("in-domain scenarios require a topic")
        return self


_PILOT_TOPICS = (Topic.DNS, Topic.SSL_TLS, Topic.HTTP)
_PILOT_OUTCOME_COUNTS_PER_TOPIC = (
    (BenchmarkOutcome.ANSWERABLE, 5),
    (BenchmarkOutcome.CLARIFICATION, 2),
    (BenchmarkOutcome.UNSUPPORTED_IN_DOMAIN, 2),
)
_PILOT_COUNTS = {
    BenchmarkSplit.DEVELOPMENT: {
        BenchmarkOutcome.ANSWERABLE: 10,
        BenchmarkOutcome.CLARIFICATION: 4,
        BenchmarkOutcome.UNSUPPORTED_IN_DOMAIN: 4,
        BenchmarkOutcome.OUT_OF_DOMAIN: 2,
    },
    BenchmarkSplit.HELD_OUT: {
        BenchmarkOutcome.ANSWERABLE: 5,
        BenchmarkOutcome.CLARIFICATION: 2,
        BenchmarkOutcome.UNSUPPORTED_IN_DOMAIN: 2,
        BenchmarkOutcome.OUT_OF_DOMAIN: 1,
    },
}


class BenchmarkDataset(VersionedRecord):
    """Benchmark release linked to the corpus used to author its rubrics."""

    benchmark_version: RecordId
    corpus_version: RecordId
    scenarios: tuple[BenchmarkScenario, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_unique_scenario_ids(self) -> Self:
        seen_ids: set[str] = set()
        for scenario in self.scenarios:
            if scenario.scenario_id in seen_ids:
                raise ValueError(f"duplicate scenario ID: {scenario.scenario_id}")
            seen_ids.add(scenario.scenario_id)
        return self

    def validate_pilot(self) -> None:
        """Check the frozen pilot split, outcome quotas, and topic coverage."""

        for split, expected_counts in _PILOT_COUNTS.items():
            split_scenarios = [
                scenario for scenario in self.scenarios if scenario.split == split
            ]
            actual_counts = Counter(
                scenario.rubric.outcome for scenario in split_scenarios
            )
            if actual_counts != expected_counts:
                distribution = ", ".join(
                    f"{outcome}={actual_counts[outcome]} (expected {expected})"
                    for outcome, expected in expected_counts.items()
                    if actual_counts[outcome] != expected
                )
                raise ValueError(f"{split} pilot outcome counts differ: {distribution}")

            present_topics = {scenario.topic for scenario in split_scenarios}
            missing_topics = [
                topic for topic in _PILOT_TOPICS if topic not in present_topics
            ]
            if missing_topics:
                raise ValueError(
                    f"{split} pilot is missing topics: {', '.join(missing_topics)}"
                )

        outcomes_by_topic = Counter(
            (scenario.topic, scenario.rubric.outcome)
            for scenario in self.scenarios
            if scenario.topic is not None
        )
        imbalances = ", ".join(
            f"{topic}/{outcome}={outcomes_by_topic[topic, outcome]} (expected {expected})"
            for topic in _PILOT_TOPICS
            for outcome, expected in _PILOT_OUTCOME_COUNTS_PER_TOPIC
            if outcomes_by_topic[topic, outcome] != expected
        )
        if imbalances:
            raise ValueError(f"pilot topic outcome counts differ: {imbalances}")
