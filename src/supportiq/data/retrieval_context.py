"""Construct a scoped context for the answer workflow from verified hits."""

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from hashlib import sha256
from math import isfinite
from time import perf_counter_ns
from typing import Literal

from supportiq.retrieval import Retriever, SearchHit
from supportiq.schemas._common import SHA256, VersionedRecord

from .chunk_models import ChunkRecord

type RetrievalStatus = Literal["ok", "empty", "timeout", "error"]
SELECTED_CONFIG = "config/retrieval/cloudflare-selected.json"


class SelectedRetrieval(VersionedRecord):
    release_id: str
    release_manifest_sha256: SHA256
    method: Literal["bm25+qwen3-0.6b"]
    index_id: SHA256
    index_vectors_sha256: SHA256
    lexical_config_sha256: SHA256
    fusion_k: Literal[60]
    branch_limit: Literal[20]
    candidate_limit: Literal[20]
    estimated_token_budget: Literal[2000]
    packing: Literal["rank"]

    def verify_pins(self, evaluation: Mapping, dense_receipt: Mapping) -> None:
        if (
            self.release_id != evaluation["release_id"]
            or self.release_manifest_sha256 != evaluation["release_manifest_sha256"]
            or self.lexical_config_sha256 != evaluation["config_sha256"]
            or self.candidate_limit != evaluation["candidate_limit"]
            or self.estimated_token_budget
            != evaluation["context_budget_estimated_tokens"]
            or self.index_id != dense_receipt["index_id"]
            or self.index_vectors_sha256 != dense_receipt["index_vectors_sha256"]
        ):
            raise ValueError("invalid stage handoff configuration")


@dataclass(frozen=True)
class RetrievalContext:
    """Keep rank order, provenance, and evidence restrictions for every hit."""

    release_id: str
    status: RetrievalStatus
    ranked: tuple[SearchHit, ...]
    packed: tuple[ChunkRecord, ...]
    estimated_tokens: int
    budget_skips: int
    latency_ms: float


def result_digest(value: object) -> str:
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(data.encode()).hexdigest()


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
    status: RetrievalStatus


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


def pack_distinct_sections(
    hits: Sequence[SearchHit], *, budget: int
) -> tuple[tuple[str, ...], int, int]:
    """Try the highest-ranked chunk per section first, then fill from repeats."""
    first, later = [], []
    seen = set()
    for hit in hits:
        section = (hit.chunk.document_id, tuple(h.line for h in hit.chunk.heading_path))
        if section in seen:
            later.append(hit)
        else:
            first.append(hit)
            seen.add(section)
    ids, used, skipped = pack_context((*first, *later), budget=budget)
    selected = set(ids)
    return (
        tuple(hit.chunk.chunk_id for hit in hits if hit.chunk.chunk_id in selected),
        used,
        skipped,
    )


def retrieve_context(
    retriever: Retriever,
    query: str,
    *,
    release_id: str,
    scope: Mapping[str, ChunkRecord],
    candidate_limit: int,
    context_budget: int,
) -> RetrievalContext:
    """Receive a trusted release scope and preserve restrictions for downstream use."""
    if not release_id or candidate_limit < 1 or context_budget < 1:
        raise ValueError("retrieval context requires a release and positive budgets")
    observation = observe(retriever, query, limit=candidate_limit, scope=scope)
    ids, used, skipped = pack_context(observation.hits, budget=context_budget)
    return RetrievalContext(
        release_id,
        observation.status,
        observation.hits,
        tuple(scope[ident] for ident in ids),
        used,
        skipped,
        observation.latency_ms,
    )
