"""Development retrieval scoring from verified source passages and fact options."""

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from math import isfinite, log2
from time import perf_counter_ns

from supportiq.retrieval import Retriever, SearchHit
from supportiq.schemas.benchmark import BenchmarkSplit
from supportiq.schemas.benchmark_v2 import AnswerRubric, BenchmarkPartition

from .benchmark_validation import PassageMapping, map_partition_evidence
from .chunk_models import ChunkRecord
from .release_models import Bundle


@dataclass(frozen=True)
class EvidenceScore:
    passages_found: int
    passages_total: int
    facts_found: int
    facts_total: int
    reciprocal_rank: float
    ndcg: float | None

    @property
    def joint_success(self) -> bool:
        return self.facts_found == self.facts_total


@dataclass(frozen=True)
class EvidencePlan:
    owners: Mapping[str, tuple[str, ...]]
    facts: tuple[tuple[tuple[str, ...], ...], ...]
    complements: Mapping[str, list[tuple[str, ...]]]
    binary_qrels: frozenset[str] | None

    @classmethod
    def from_mapping(
        cls, rubric: AnswerRubric, mappings: Mapping[str, PassageMapping]
    ) -> "EvidencePlan":
        """Use the release-validated mapping, including its complement checks."""
        owners = {ident: passage.core_chunk_ids for ident, passage in mappings.items()}
        complements = defaultdict(list)
        for fact in rubric.facts:
            for option in fact.alternatives:
                for entry in option.complements:
                    complements[entry.restricted_passage].append(
                        entry.supporting_passages
                    )
        qrels = None
        if not complements and all(len(ids) == 1 for ids in owners.values()):
            qrels = frozenset(ids[0] for ids in owners.values())
        return cls(
            owners=owners,
            facts=tuple(
                tuple(option.passage_ids for option in fact.alternatives)
                for fact in rubric.facts
            ),
            complements=dict(complements),
            binary_qrels=qrels,
        )

    def score(
        self, chunk_ids: Sequence[str], *, cutoff: int | None = None
    ) -> EvidenceScore:
        if cutoff is not None:
            if cutoff < 1:
                raise ValueError("evidence cutoff must be positive")
            chunk_ids = chunk_ids[:cutoff]
        miss = len(chunk_ids) + 1
        ranks = {}
        for rank, ident in enumerate(chunk_ids, 1):
            ranks.setdefault(ident, rank)
        complete = {
            ident: max(ranks.get(owner, miss) for owner in owners)
            for ident, owners in self.owners.items()
        }
        eligible = complete.copy()
        for ident, options in self.complements.items():
            support_rank = min(
                max(complete[support] for support in option) for option in options
            )
            eligible[ident] = max(complete[ident], support_rank)
        first = min(eligible.values())
        facts_found = sum(
            any(
                all(complete[ident] < miss for ident in option)
                for option in alternatives
            )
            for alternatives in self.facts
        )
        ndcg = None
        if self.binary_qrels is not None and cutoff is not None:
            ideal = min(cutoff, len(self.binary_qrels))
            gain = sum(
                1 / log2(rank + 1)
                for ident, rank in ranks.items()
                if ident in self.binary_qrels
            )
            ndcg = gain / sum(1 / log2(rank + 1) for rank in range(1, ideal + 1))
        return EvidenceScore(
            passages_found=sum(rank < miss for rank in eligible.values()),
            passages_total=len(complete),
            facts_found=facts_found,
            facts_total=len(self.facts),
            reciprocal_rank=0.0 if first == miss else 1 / first,
            ndcg=ndcg,
        )


def development_evidence(
    partition: BenchmarkPartition, bundle: Bundle
) -> dict[str, EvidencePlan]:
    if partition.split != BenchmarkSplit.DEVELOPMENT:
        raise ValueError("retrieval scoring requires the development partition")
    mappings = map_partition_evidence(partition, bundle)
    return {
        case.scenario_id: EvidencePlan.from_mapping(
            case.rubric, mappings[case.scenario_id]
        )
        for case in partition.scenarios
        if isinstance(case.rubric, AnswerRubric)
    }


def pack_context(
    hits: Sequence[SearchHit], *, budget: int
) -> tuple[tuple[str, ...], int, int]:
    """Pack whole chunks in rank order, returning IDs, tokens used and skips."""
    selected = []
    used = skipped = 0
    for hit in hits:
        tokens = hit.chunk.estimated_tokens
        if used + tokens > budget:
            skipped += 1
            continue
        selected.append(hit.chunk.chunk_id)
        used += tokens
    return tuple(selected), used, skipped


@dataclass(frozen=True)
class RetrievalObservation:
    hits: tuple[SearchHit, ...]
    latency_ms: float
    status: str


class RetrievalExecutionError(RuntimeError):
    """An operational retrieval failure, distinct from invalid evidence."""


def observe(
    retriever: Retriever, query: str, *, limit: int, scope: Mapping[str, ChunkRecord]
) -> RetrievalObservation:
    started = perf_counter_ns()
    try:
        hits = retriever.search(query, limit=limit)
    except TimeoutError:
        return RetrievalObservation((), (perf_counter_ns() - started) / 1e6, "timeout")
    except RetrievalExecutionError:
        return RetrievalObservation((), (perf_counter_ns() - started) / 1e6, "error")
    elapsed = (perf_counter_ns() - started) / 1e6
    seen = set()
    if len(hits) > limit:
        raise ValueError("retriever returned more than the candidate limit")
    for hit in hits:
        ident = hit.chunk.chunk_id
        if ident in seen or scope.get(ident) != hit.chunk or not isfinite(hit.score):
            raise ValueError(
                "retriever returned duplicate, unverified or invalid evidence"
            )
        seen.add(ident)
    return RetrievalObservation(hits, elapsed, "ok" if hits else "empty")
