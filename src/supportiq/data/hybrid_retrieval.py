"""Public-scope lexical and dense fusion with explicit branch outcomes."""

from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from time import perf_counter_ns

from supportiq.retrieval import Retriever, SearchHit

from .chunk_models import ChunkRecord
from .retrieval_evaluation import (
    RetrievalExecutionError,
    RetrievalObservation,
    observe,
)


def fuse(
    lexical: Sequence[SearchHit], dense: Sequence[SearchHit], *, k: int, limit: int
) -> tuple[SearchHit, ...]:
    """Fuse verified branches with 1-based reciprocal ranks."""
    scores: dict[str, float] = defaultdict(float)
    chunks = {}
    for branch in (lexical, dense):
        for rank, hit in enumerate(branch, 1):
            ident = hit.chunk.chunk_id
            scores[ident] += 1 / (k + rank)
            chunks[ident] = hit.chunk
    ranked = sorted(scores, key=lambda ident: (-scores[ident], ident))[:limit]
    return tuple(SearchHit(chunks[ident], scores[ident]) for ident in ranked)


@dataclass(frozen=True)
class HybridTrace:
    lexical: RetrievalObservation
    dense: RetrievalObservation
    fusion_ms: float | None


class HybridRetriever:
    def __init__(
        self,
        lexical: Retriever,
        dense: Retriever,
        scope: Mapping[str, ChunkRecord],
        *,
        k: int,
        branch_limit: int,
        record: Callable[[HybridTrace], None] | None = None,
    ) -> None:
        if k < 1 or branch_limit < 1:
            raise ValueError("RRF parameters must be positive")
        self.lexical = lexical
        self.dense = dense
        self.scope = scope
        self.k = k
        self.branch_limit = branch_limit
        self.record = record

    def _branch(self, retriever: Retriever, text: str) -> RetrievalObservation:
        started = perf_counter_ns()
        try:
            return observe(retriever, text, limit=self.branch_limit, scope=self.scope)
        except (OSError, RuntimeError):
            # Integrity failures from observe are ValueError and abort the whole run.
            return RetrievalObservation(
                (), (perf_counter_ns() - started) / 1e6, "error"
            )

    def search(self, query: str, *, limit: int) -> tuple[SearchHit, ...]:
        if limit < 1:
            raise ValueError("search limit must be positive")
        lexical = self._branch(self.lexical, query)
        dense = self._branch(self.dense, query)
        statuses = {lexical.status, dense.status}
        if statuses & {"error", "timeout"}:
            if self.record is not None:
                self.record(HybridTrace(lexical, dense, None))
            if "error" in statuses:
                raise RetrievalExecutionError("hybrid branch execution failed")
            raise TimeoutError("hybrid branch timed out")

        started = perf_counter_ns()
        hits = fuse(lexical.hits, dense.hits, k=self.k, limit=limit)
        elapsed = (perf_counter_ns() - started) / 1e6
        if self.record is not None:
            self.record(HybridTrace(lexical, dense, elapsed))
        return hits
