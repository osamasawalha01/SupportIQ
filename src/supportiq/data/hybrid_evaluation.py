"""Verified rank replay and evidence-loss accounting for the development benchmark."""

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from hashlib import sha256
from itertools import combinations

from supportiq.retrieval import SearchHit
from supportiq.schemas.benchmark_v2 import BenchmarkPartition

from .chunk_models import ChunkRecord
from .hybrid_retrieval import HybridTrace
from .retrieval_baseline import BaselineConfig, QueryResult
from .retrieval_evaluation import EvidencePlan


@dataclass(frozen=True)
class SavedRanking:
    query: str
    status: str
    hits: tuple[SearchHit, ...]
    packed_success: bool | None


def verify_rankings(
    archive: dict,
    reference: dict,
    method: str,
    partition: BenchmarkPartition,
    config: BaselineConfig,
    scope: Mapping[str, ChunkRecord],
) -> tuple[SavedRanking, ...]:
    pin = reference["evaluation"]
    receipt = reference["method_results"][method]
    if (
        archive["evaluation_split"] != "development"
        or archive["benchmark_version"] != partition.benchmark_version
        or archive["config"] != config.model_dump(mode="json")
        or archive["config_sha256"] != pin["config_sha256"]
    ):
        raise ValueError("saved rankings do not match the verified development inputs")
    if method == "bm25":
        if (
            archive["method"] != method
            or archive["manifest_sha256"] != pin["release_manifest_sha256"]
        ):
            raise ValueError("saved BM25 corpus identity mismatch")
    else:
        index = archive["index"]
        identity = index["identity"]
        if (
            archive["index_id"] != receipt["index_id"]
            or archive["model_revision"] != receipt["revision"]
            or identity["model"] != method
            or identity["release_manifest_sha256"] != pin["release_manifest_sha256"]
            or index["chunk_count"] != config.chunks
            or index["vectors_sha256"] != receipt["index_vectors_sha256"]
        ):
            raise ValueError("saved dense model or index identity mismatch")
    rows = archive["queries"]
    expected = [
        (case.scenario_id, language, text)
        for case in partition.scenarios
        for language, text in case.variants.model_dump().items()
    ]
    if len(rows) != len(expected) or len(rows) != pin["formulations"]:
        raise ValueError("saved rankings are missing development formulations")
    digest = sha256(
        json.dumps(rows, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    if digest != receipt["repeatability"]["canonical_query_results_sha256"]:
        raise ValueError("saved query rankings differ from the committed receipt")
    saved = []
    for row, (scenario, language, text) in zip(rows, expected, strict=True):
        ranked = row["ranked_chunk_ids"]
        status = row["status"]
        if (
            (row["scenario_id"], row["language"]) != (scenario, language)
            or status != ("ok" if ranked else "empty")
            or len(ranked) > config.candidate_limit
            or len(set(ranked)) != len(ranked)
            or any(ident not in scope for ident in ranked)
        ):
            raise ValueError(
                "saved ranking has an invalid formulation, scope or status"
            )
        packed = row["evidence"].get("packed")
        success = (
            None if packed is None else packed["facts_found"] == packed["facts_total"]
        )
        # RRF consumes ordinal positions. The raw provider score has no role in replay.
        saved.append(
            SavedRanking(
                text,
                status,
                tuple(SearchHit(scope[ident], 0.0) for ident in ranked),
                success,
            )
        )
    return tuple(saved)


class ReplayRetriever:
    def __init__(self, rankings: Sequence[SavedRanking], *, branch_limit: int) -> None:
        self.rankings = iter(rankings)
        self.branch_limit = branch_limit

    def search(self, query: str, *, limit: int) -> tuple[SearchHit, ...]:
        saved = next(self.rankings, None)
        if saved is None or query != saved.query or limit != self.branch_limit:
            raise ValueError(
                "replay query order or candidate window differs from the saved run"
            )
        return saved.hits


def matches_saved(
    trace: HybridTrace, lexical: SavedRanking, dense: SavedRanking
) -> bool:
    return all(
        live.status == saved.status
        and tuple(hit.chunk.chunk_id for hit in live.hits)
        == tuple(hit.chunk.chunk_id for hit in saved.hits)
        for live, saved in ((trace.lexical, lexical), (trace.dense, dense))
    )


@dataclass(frozen=True)
class Diagnosis:
    outcome: str | None
    shared_branch_candidates: int
    duplicate_packed_texts: int
    overlapping_packed_pairs: int
    partial_joint_option: bool
    missing_restriction_complement: bool
    partially_covered_multi_document: bool


def diagnose(
    row: QueryResult,
    trace: HybridTrace,
    plan: EvidencePlan | None,
    scope: Mapping[str, ChunkRecord],
) -> Diagnosis:
    union = tuple(
        dict.fromkeys(
            hit.chunk.chunk_id
            for branch in (trace.lexical, trace.dense)
            for hit in branch.hits
        )
    )
    shared = len(trace.lexical.hits) + len(trace.dense.hits) - len(union)
    packed = [scope[ident] for ident in row.packed_chunk_ids]
    overlap = sum(
        left.document_id == right.document_id
        and left.prepared_range.start < right.prepared_range.end
        and right.prepared_range.start < left.prepared_range.end
        for left, right in combinations(packed, 2)
    )
    outcome = None
    partial = restriction = multi = False
    if plan is not None:
        if row.status in {"timeout", "error"}:
            outcome = "branch_execution"
        elif not plan.score(union).joint_success:
            outcome = "candidate_retrieval"
            examined = union
        elif not plan.score(row.ranked_chunk_ids).joint_success:
            outcome = "fusion_cutoff"
            examined = row.ranked_chunk_ids
        elif not row.evidence["packed"].joint_success:
            outcome = "context_packing"
            examined = row.packed_chunk_ids
        else:
            outcome = "covered"
        if outcome in {"candidate_retrieval", "fusion_cutoff", "context_packing"}:
            present = set(examined)
            available = {
                ident
                for ident, owners in plan.owners.items()
                if present.issuperset(owners)
            }
            partial = any(
                not any(available.issuperset(option) for option in options)
                and any(available.intersection(option) for option in options)
                for options in plan.facts
            )
            restriction = any(
                ident in available
                and not any(available.issuperset(option) for option in options)
                for ident, options in plan.complements.items()
            )
            multi = (
                row.scenario_type == "multi_document"
                and plan.score(examined).facts_found > 0
            )
    return Diagnosis(
        outcome,
        shared,
        len(packed) - len({chunk.text for chunk in packed}),
        overlap,
        partial,
        restriction,
        multi,
    )


def paired_changes(rows: Sequence[QueryResult], saved: Sequence[SavedRanking]) -> dict:
    comparisons = {"all": {"gained": 0, "lost": 0, "paired": 0}}
    for row, baseline in zip(rows, saved, strict=True):
        previous = baseline.packed_success
        if previous is None:
            continue
        current = row.evidence["packed"].joint_success
        language = comparisons.setdefault(
            row.language, {"gained": 0, "lost": 0, "paired": 0}
        )
        for group in (language, comparisons["all"]):
            group["gained"] += current and not previous
            group["lost"] += previous and not current
            group["paired"] += 1
    return comparisons
