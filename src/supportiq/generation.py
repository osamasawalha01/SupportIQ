"""Provider-neutral contracts for a bounded, structured model draft."""

from dataclasses import dataclass
from typing import Annotated, Literal, Protocol, Self

from pydantic import (
    Field,
    SerializeAsAny,
    StringConstraints,
    TypeAdapter,
    model_validator,
)

from supportiq.schemas._common import Contract, NonBlankText, RecordId

type DraftText = Annotated[NonBlankText, StringConstraints(max_length=1500)]


class ContextPassage(Contract):
    reference: RecordId
    text: Annotated[NonBlankText, StringConstraints(max_length=16000)]
    answer_eligible: bool = Field(strict=True)


class TitledPassage(ContextPassage):
    title: NonBlankText
    headings: tuple[NonBlankText, ...]


class HistoryTurn(Contract):
    role: Literal["user", "assistant"]
    content: Annotated[NonBlankText, StringConstraints(max_length=3000)]


class GenerationRequest(Contract):
    query: Annotated[NonBlankText, StringConstraints(max_length=2500)]
    evidence: tuple[SerializeAsAny[ContextPassage], ...] = Field(
        default=(), max_length=20
    )
    history: tuple[HistoryTurn, ...] = Field(default=(), max_length=4)

    @model_validator(mode="after")
    def unique_references(self) -> Self:
        if len({item.reference for item in self.evidence}) != len(self.evidence):
            raise ValueError("duplicate evidence references")
        return self


class DraftClaim(Contract):
    text: DraftText
    references: list[RecordId] = Field(min_length=1, max_length=4)


class AnswerDraft(Contract):
    outcome: Literal["answer"]
    claims: list[DraftClaim] = Field(min_length=1, max_length=6)
    question: None
    reason: None


class ClarificationDraft(Contract):
    outcome: Literal["clarify"]
    claims: list[DraftClaim] = Field(max_length=0)
    question: DraftText
    reason: None


class AbstentionDraft(Contract):
    outcome: Literal["abstain"]
    claims: list[DraftClaim] = Field(max_length=0)
    question: None
    reason: Literal["insufficient_evidence", "out_of_scope"]


# The same outcome-specific shapes drive the provider grammar and local validation.
type ModelDraft = AnswerDraft | ClarificationDraft | AbstentionDraft
DRAFT_ADAPTER: TypeAdapter[ModelDraft] = TypeAdapter(ModelDraft)


class AssessedAnswer(AnswerDraft):
    assessment: Literal["answerable"]


class AssessedClarification(ClarificationDraft):
    assessment: Literal["missing_user_information"]
    missing_information: Annotated[NonBlankText, StringConstraints(max_length=240)]


class EvidenceGap(AbstentionDraft):
    assessment: Literal["missing_documentation", "unsupported_request"]
    reason: Literal["insufficient_evidence"]


class OutsideScope(AbstentionDraft):
    assessment: Literal["out_of_scope"]
    reason: Literal["out_of_scope"]


type AssessedDraft = AssessedAnswer | AssessedClarification | EvidenceGap | OutsideScope
ASSESSED_DRAFT_ADAPTER: TypeAdapter[AssessedDraft] = TypeAdapter(AssessedDraft)


class ModelFailure(RuntimeError):
    """The local runtime is unavailable or failed."""


class ModelOutOfMemory(ModelFailure):
    """The runtime reported a memory allocation failure."""


class ModelTimeout(TimeoutError):
    """The request exceeded its deadline."""


class InvalidModelResponse(ValueError):
    """Wire or draft validation failed."""


class ContextOverflow(ValueError):
    def __init__(self, prompt_tokens: int, output_reserve: int, context_length: int):
        self.prompt_tokens = prompt_tokens
        self.output_reserve = output_reserve
        self.context_length = context_length
        super().__init__("rendered prompt and output reserve exceed the context window")


class PromptIntegrityError(InvalidModelResponse):
    """Preflight and runtime disagree about the text or token budget."""


@dataclass(frozen=True)
class GenerationMetrics:
    prompt_tokens: int
    generated_tokens: int
    total_seconds: float
    preflight_seconds: float
    model_load_seconds: float
    prompt_seconds: float
    generation_seconds: float
    generation_tokens_per_second: float
    thinking_detected: bool
    attempts: int


@dataclass(frozen=True)
class GenerationResult:
    draft: ModelDraft
    metrics: GenerationMetrics


class Generator(Protocol):
    def generate(self, request: GenerationRequest) -> GenerationResult: ...
