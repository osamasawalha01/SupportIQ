"""Bounded grounded answer workflow with explicit operational failures."""

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Literal

from langchain_core.runnables import RunnableLambda
from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context
from typing_extensions import NotRequired, TypedDict

from supportiq.data.chunk_models import ChunkRecord
from supportiq.data.retrieval_context import (
    RetrievalContext,
    SelectedRetrieval,
    retrieve_context,
)
from supportiq.generation import (
    AbstentionDraft,
    ClarificationDraft,
    ContextOverflow,
    EvidenceGap,
    GenerationMetrics,
    GenerationRequest,
    GenerationResult,
    Generator,
    HistoryTurn,
    InvalidModelResponse,
    ModelFailure,
    ModelOutOfMemory,
    ModelTimeout,
    PromptIntegrityError,
)
from supportiq.rag_evidence import (
    AnswerRejection,
    ClaimVerifier,
    EvidenceViolation,
    SupportedClaim,
    assess_support,
    issue_evidence,
    passages,
    resolve_claims,
    validate_clarification,
)
from supportiq.retrieval import Retriever


@dataclass(frozen=True)
class Answer:
    claims: tuple[SupportedClaim, ...]


@dataclass(frozen=True)
class Clarification:
    question: str


@dataclass(frozen=True)
class Abstention:
    reason: (
        Literal[
            "insufficient_evidence",
            "out_of_scope",
            "missing_documentation",
            "unsupported_request",
        ]
        | AnswerRejection
    )


@dataclass(frozen=True)
class WorkflowFailure:
    stage: Literal["retrieval", "assessment", "generation", "verification"]
    reason: str


type Response = Answer | Clarification | Abstention | WorkflowFailure


@dataclass(frozen=True)
class WorkflowRun:
    response: Response
    retrieval: RetrievalContext | None
    generation: GenerationMetrics | None


class _State(TypedDict):
    request: GenerationRequest
    retrieval: NotRequired[RetrievalContext]
    evidence: NotRequired[dict[str, ChunkRecord]]
    generation: NotRequired[GenerationResult]
    response: NotRequired[Response]


_FAILURES = {
    ContextOverflow: "context_overflow",
    ModelTimeout: "model_timeout",
    ModelOutOfMemory: "model_oom",
    PromptIntegrityError: "prompt_integrity",
    InvalidModelResponse: "invalid_model_response",
    ModelFailure: "model_error",
    EvidenceViolation: "evidence_integrity",
}


class GroundedRAG:
    """An instance binds to a scope issued by trusted server code at startup."""

    def __init__(
        self,
        config: SelectedRetrieval,
        scope: Mapping[str, ChunkRecord],
        retriever: Retriever,
        generator: Generator,
        verifier: ClaimVerifier,
    ) -> None:
        self.config = config
        self.scope = MappingProxyType(dict(scope))
        self.retriever = retriever
        self.generator = generator
        self.verifier = verifier
        graph = StateGraph(_State)
        graph.add_node("retrieve", self._retrieve)
        graph.add_node("assess", self._assess)
        graph.add_node("draft", RunnableLambda(self._draft))
        graph.add_node("verify", self._verify)
        graph.add_edge(START, "retrieve")
        for current, following in (
            ("retrieve", "assess"),
            ("assess", "draft"),
            ("draft", "verify"),
        ):
            graph.add_conditional_edges(
                current, self._finished, {True: END, False: following}
            )
        graph.add_edge("verify", END)
        self._graph = graph.compile()

    @staticmethod
    def _finished(state: _State) -> bool:
        return "response" in state

    def _retrieve(self, state: _State) -> dict:
        try:
            retrieved = retrieve_context(
                self.retriever,
                state["request"].query,
                release_id=self.config.release_id,
                scope=self.scope,
                candidate_limit=self.config.candidate_limit,
                context_budget=self.config.estimated_token_budget,
            )
        except ValueError:
            return {"response": WorkflowFailure("retrieval", "evidence_integrity")}
        if retrieved.status in {"error", "timeout"}:
            return {
                "retrieval": retrieved,
                "response": WorkflowFailure("retrieval", retrieved.status),
            }
        return {"retrieval": retrieved}

    def _assess(self, state: _State) -> dict:
        try:
            evidence = issue_evidence(state["retrieval"].packed, self.scope)
        except EvidenceViolation:
            return {"response": WorkflowFailure("assessment", "evidence_integrity")}
        if not evidence:
            return {"response": Abstention("insufficient_evidence")}
        return {"evidence": evidence}

    def _draft(self, state: _State) -> dict:
        request = state["request"].model_copy(
            update={"evidence": passages(state["evidence"])}
        )
        try:
            generated = self.generator.generate(request)
        except tuple(_FAILURES) as error:
            return {"response": WorkflowFailure("generation", _FAILURES[type(error)])}
        return {"generation": generated}

    def _verify(self, state: _State) -> dict:
        draft = state["generation"].draft
        query = state["request"].query
        try:
            if isinstance(draft, EvidenceGap):
                return {"response": Abstention(draft.assessment)}
            if isinstance(draft, AbstentionDraft):
                return {"response": Abstention(draft.reason)}
            if isinstance(draft, ClarificationDraft):
                validate_clarification(draft.question, query)
                return {"response": Clarification(draft.question)}
            claims = tuple(draft.claims)
            evidence = state["evidence"]
            citations = resolve_claims(claims, evidence, self.config.release_id)
            assessment = self.verifier.verify(query, claims, evidence)
            rejection = assess_support(assessment, claims, evidence)
            if rejection is None:
                return {"response": Answer(citations)}
            return {"response": Abstention(rejection)}
        except tuple(_FAILURES) as error:
            return {"response": WorkflowFailure("verification", _FAILURES[type(error)])}

    def run(self, query: str, *, history: tuple[HistoryTurn, ...] = ()) -> WorkflowRun:
        request = GenerationRequest(query=query, history=history)
        with tracing_context(enabled=False):
            result = self._graph.invoke(
                {"request": request}, config={"recursion_limit": 6}
            )
        generation = result.get("generation")
        return WorkflowRun(
            result["response"],
            result.get("retrieval"),
            generation.metrics if generation else None,
        )
