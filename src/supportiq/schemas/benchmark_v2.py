"""Expanded multilingual benchmark contracts, independent of chunk boundaries."""

from collections import Counter
from datetime import date
from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import Field, StringConstraints, model_validator

from ._common import SHA256, Contract, NonBlankText, RecordId
from .benchmark import BenchmarkSplit, PromptVariants
from .corpus import CanonicalUrl, SourceSpan

type CorpusReleaseId = Annotated[
    str, StringConstraints(strict=True, pattern=r"^cf-[a-f0-9]{64}$")
]


class ScenarioType(StrEnum):
    STRAIGHTFORWARD = "straightforward"
    MULTI_DOCUMENT = "multi_document"
    CLARIFICATION = "clarification"
    UNSUPPORTED_IN_DOMAIN = "unsupported_in_domain"
    OUT_OF_DOMAIN = "out_of_domain"


class WorkflowAction(StrEnum):
    ANSWER = "answer"
    CLARIFY = "clarify"
    ABSTAIN = "abstain"


class BenchmarkTopic(StrEnum):
    """Freeze the approved evaluation scope independently of acquisition."""

    DNS = "dns"
    SSL_TLS = "ssl_tls"
    HTTP_ORIGIN = "http_origin"
    CDN_CACHING = "cdn_caching"
    SECURITY_WAF = "security_waf"
    GENERAL_DIAGNOSTICS = "general_diagnostics"


class GoldPassage(Contract):
    passage_id: RecordId
    document_id: RecordId
    canonical_url: CanonicalUrl
    source_span: SourceSpan
    excerpt: NonBlankText


class Complement(Contract):
    restricted_passage: RecordId
    supporting_passages: tuple[RecordId, ...] = Field(min_length=1)
    rationale: NonBlankText


class EvidenceOption(Contract):
    """Every passage in this option is needed to establish the fact."""

    passage_ids: tuple[RecordId, ...] = Field(min_length=1)
    complements: tuple[Complement, ...] = ()

    @model_validator(mode="after")
    def validate_members(self) -> Self:
        members = set(self.passage_ids)
        if len(members) != len(self.passage_ids):
            raise ValueError("an evidence option must not repeat passages")
        targets = {entry.restricted_passage for entry in self.complements}
        if len(targets) != len(self.complements) or not targets <= members:
            raise ValueError("each complemented passage must be a unique option member")
        for entry in self.complements:
            supports = set(entry.supporting_passages)
            if len(supports) != len(entry.supporting_passages) or not supports <= (
                members - targets
            ):
                raise ValueError(
                    "complements must be distinct non-target option members"
                )
        return self


class RequiredFact(Contract):
    fact_id: RecordId
    statement: NonBlankText
    alternatives: tuple[EvidenceOption, ...] = Field(min_length=1)


class AnswerRubric(Contract):
    scenario_type: Literal[ScenarioType.STRAIGHTFORWARD, ScenarioType.MULTI_DOCUMENT]
    expected_action: Literal[WorkflowAction.ANSWER]
    passages: tuple[GoldPassage, ...] = Field(min_length=1)
    facts: tuple[RequiredFact, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_gold_plan(self) -> Self:
        passages = {passage.passage_id: passage for passage in self.passages}
        if len(passages) != len(self.passages) or len(
            {
                (item.document_id, item.source_span, item.excerpt)
                for item in self.passages
            }
        ) != len(passages):
            raise ValueError("gold passages and passage IDs must be unique")
        if len({fact.fact_id for fact in self.facts}) != len(self.facts):
            raise ValueError("required fact IDs must be unique")

        used = set()
        articles_for_all_facts = set(item.document_id for item in self.passages)
        files_for_all_facts = set(item.source_span.source for item in self.passages)
        for fact in self.facts:
            alternatives = {
                frozenset(option.passage_ids) for option in fact.alternatives
            }
            if len(alternatives) != len(fact.alternatives):
                raise ValueError(
                    "a required fact must have distinct evidence alternatives"
                )
            single_articles, single_files = set(), set()
            for option in alternatives:
                if not option <= passages.keys():
                    raise ValueError("evidence option names an unknown passage")
                used.update(option)
                articles = {passages[key].document_id for key in option}
                files = {passages[key].source_span.source for key in option}
                if len(articles) == 1:
                    single_articles.update(articles)
                if len(files) == 1:
                    single_files.update(files)
            articles_for_all_facts.intersection_update(single_articles)
            files_for_all_facts.intersection_update(single_files)
        if used != passages.keys():
            raise ValueError("every gold passage must support a required fact")
        if self.scenario_type == ScenarioType.MULTI_DOCUMENT:
            if articles_for_all_facts or files_for_all_facts:
                raise ValueError(
                    "multi-document evidence must require distinct articles and source files"
                )
        elif not articles_for_all_facts:
            raise ValueError(
                "a straightforward answer must be supportable by one article"
            )
        return self


class ClarifyRubric(Contract):
    scenario_type: Literal[ScenarioType.CLARIFICATION]
    expected_action: Literal[WorkflowAction.CLARIFY]
    missing_detail: NonBlankText
    question_goal: NonBlankText
    why_material: NonBlankText


class UnsupportedRubric(Contract):
    scenario_type: Literal[ScenarioType.UNSUPPORTED_IN_DOMAIN]
    expected_action: Literal[WorkflowAction.ABSTAIN]
    missing_evidence: NonBlankText
    coverage_check: NonBlankText
    safe_next_step: NonBlankText | None = None


class ScopeRubric(Contract):
    scenario_type: Literal[ScenarioType.OUT_OF_DOMAIN]
    expected_action: Literal[WorkflowAction.ABSTAIN]
    scope_boundary: NonBlankText
    expected_handling: NonBlankText


type Rubric = Annotated[
    AnswerRubric | ClarifyRubric | UnsupportedRubric | ScopeRubric,
    Field(discriminator="scenario_type"),
]


class ReviewerSignoff(Contract):
    reviewer_id: RecordId
    reviewed_on: date


class ScenarioReview(Contract):
    technical_rubric: ReviewerSignoff
    multilingual_equivalence: ReviewerSignoff
    family_and_leakage: ReviewerSignoff


class ScenarioV2(Contract):
    scenario_id: RecordId
    family_id: RecordId
    topic: BenchmarkTopic | None
    variants: PromptVariants
    rubric: Rubric
    author_id: RecordId
    protected_literals: tuple[NonBlankText, ...] = ()
    review: ScenarioReview | None = None

    @model_validator(mode="after")
    def validate_scope_and_review(self) -> Self:
        if (self.topic is None) != (
            self.rubric.scenario_type == ScenarioType.OUT_OF_DOMAIN
        ):
            raise ValueError(
                "exactly the out-of-domain scenarios must omit a technical topic"
            )
        if self.review is not None and self.author_id in (
            self.review.technical_rubric.reviewer_id,
            self.review.multilingual_equivalence.reviewer_id,
            self.review.family_and_leakage.reviewer_id,
        ):
            raise ValueError("benchmark authors cannot sign off their own scenario")
        return self


_COUNTS = {
    BenchmarkSplit.DEVELOPMENT: {
        ScenarioType.STRAIGHTFORWARD: 18,
        ScenarioType.MULTI_DOCUMENT: 12,
        ScenarioType.CLARIFICATION: 12,
        ScenarioType.UNSUPPORTED_IN_DOMAIN: 12,
        ScenarioType.OUT_OF_DOMAIN: 6,
    },
    BenchmarkSplit.HELD_OUT: {
        ScenarioType.STRAIGHTFORWARD: 12,
        ScenarioType.MULTI_DOCUMENT: 8,
        ScenarioType.CLARIFICATION: 8,
        ScenarioType.UNSUPPORTED_IN_DOMAIN: 8,
        ScenarioType.OUT_OF_DOMAIN: 4,
    },
}


class BenchmarkPartition(Contract):
    """Store each split separately so development never opens a custody payload."""

    schema_version: Annotated[int, Field(strict=True, ge=2, le=2)]
    benchmark_version: RecordId
    corpus_release_id: CorpusReleaseId
    split: BenchmarkSplit
    scenarios: tuple[ScenarioV2, ...] = Field(min_length=1)

    def _validate_quotas(self) -> None:
        if (
            Counter(scenario.rubric.scenario_type for scenario in self.scenarios)
            != _COUNTS[self.split]
        ):
            raise ValueError(
                f"{self.split} exceeds or falls short of the approved scenario quotas"
            )

    def _validate_topics(self) -> None:
        topics = {scenario.topic for scenario in self.scenarios} - {None}
        if topics != set(BenchmarkTopic):
            raise ValueError(f"{self.split} must cover all six technical topics")

    def validate_structure(self) -> None:
        """Require full split quotas and topic coverage without certifying review."""
        self._validate_quotas()
        self._validate_topics()

    def validate_final(self) -> None:
        self._validate_quotas()
        if any(scenario.review is None for scenario in self.scenarios):
            raise ValueError(f"{self.split} lacks mandatory independent human review")
        self._validate_topics()


class HoldoutSeal(Contract):
    """Public-safe commitment to the private canonical partition payload."""

    schema_version: Annotated[int, Field(strict=True, ge=2, le=2)]
    benchmark_version: RecordId
    corpus_release_id: CorpusReleaseId
    commitment: SHA256
