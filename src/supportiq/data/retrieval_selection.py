"""Run the bounded development-only retrieval selection experiments offline."""

import argparse
import json
import os
from collections import Counter
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path
from time import perf_counter_ns

from .dense_baseline import _runtime, distribution
from .hybrid_baseline import _DEFAULT_ARCHIVES, Inputs, load_rankings, open_live
from .hybrid_evaluation import ReplayRetriever, SavedRanking, diagnose
from .hybrid_retrieval import HybridRetriever, HybridTrace
from .release_models import regular_file
from .retrieval_baseline import QueryResult, run_queries, summarize_slices
from .retrieval_context import (
    SELECTED_CONFIG,
    SelectedRetrieval,
    observe,
    pack_context,
    pack_distinct_sections,
    result_digest,
)
from .retrieval_evaluation import EvidencePlan, development_evidence

_MODEL = "qwen3-0.6b"
_WIDER_LIMIT = 30


def paired(
    before: Sequence[QueryResult], after: Sequence[QueryResult]
) -> dict[str, dict[str, int]]:
    result: dict[str, dict[str, int]] = {}
    for left, right in zip(before, after, strict=True):
        if (left.scenario_id, left.language) != (right.scenario_id, right.language):
            raise ValueError("paired runs must use the same ordered formulations")
        if not left.evidence:
            continue
        previous = left.evidence["packed"].joint_success
        current = right.evidence["packed"].joint_success
        for key in ("overall", left.language, left.scenario_type):
            counts = result.setdefault(key, {"queries": 0, "gains": 0, "losses": 0})
            counts["queries"] += 1
            counts["gains"] += current and not previous
            counts["losses"] += previous and not current
    return result


def replay(
    inputs: Inputs, evidence: dict[str, EvidencePlan], *, diverse: bool
) -> tuple[list[QueryResult], list[HybridTrace]]:
    limit = inputs.rrf.branch_limit
    traces: list[HybridTrace] = []
    lexical = ReplayRetriever(inputs.rankings["bm25"], branch_limit=limit)
    dense = ReplayRetriever(inputs.rankings[_MODEL], branch_limit=limit)
    retriever = HybridRetriever(
        lexical,
        dense,
        inputs.scope,
        k=inputs.rrf.k,
        branch_limit=limit,
        record=traces.append,
    )
    rows, _ = run_queries(
        retriever,
        inputs.partition,
        evidence,
        inputs.scope,
        inputs.config,
        pack=pack_distinct_sections if diverse else pack_context,
    )
    return rows, traces


def aggregate(
    inputs: Inputs,
    evidence: dict[str, EvidencePlan],
    rows: list[QueryResult],
    traces: list[HybridTrace],
) -> dict:
    misses = Counter(
        diagnose(row, trace, evidence.get(row.scenario_id), inputs.scope).outcome
        for row, trace in zip(rows, traces, strict=True)
    )
    misses.pop(None, None)
    return {
        "results": summarize_slices(rows, inputs.config.depths),
        "failure_attribution": dict(misses),
        "query_results_sha256": result_digest([asdict(row) for row in rows]),
        "branch_ids_sha256": result_digest(
            [
                [
                    [hit.chunk.chunk_id for hit in branch.hits]
                    for branch in (trace.lexical, trace.dense)
                ]
                for trace in traces
            ]
        ),
    }


def require_prefix(
    trace: HybridTrace, lexical: SavedRanking, dense: SavedRanking, limit: int
) -> None:
    for observed, saved in ((trace.lexical, lexical), (trace.dense, dense)):
        if observed.status != saved.status or tuple(
            hit.chunk.chunk_id for hit in observed.hits[:limit]
        ) != tuple(hit.chunk.chunk_id for hit in saved.hits):
            raise ValueError(
                "live branch does not reproduce the verified depth-20 prefix"
            )


def depth_trial(
    root: Path,
    inputs: Inputs,
    evidence: dict[str, EvidencePlan],
    baseline: list[QueryResult],
    traces: list[HybridTrace],
) -> dict:
    missing = [
        (index, row)
        for index, (row, trace) in enumerate(zip(baseline, traces, strict=True))
        if diagnose(row, trace, evidence.get(row.scenario_id), inputs.scope).outcome
        == "candidate_retrieval"
    ]
    if len(missing) != 17:
        raise ValueError(
            "the depth probe must reproduce the pinned 17 candidate-union losses"
        )
    setup = perf_counter_ns()
    with open_live(root, inputs, _MODEL) as (lexical, dense, encoder):
        live: list[HybridTrace] = []
        runtime = {"setup_ms": (perf_counter_ns() - setup) / 1e6}
        retriever = HybridRetriever(
            lexical,
            dense,
            inputs.scope,
            k=inputs.rrf.k,
            branch_limit=_WIDER_LIMIT,
            record=live.append,
        )
        config = inputs.config
        saved_lexical, saved_dense = inputs.rankings["bm25"], inputs.rankings[_MODEL]
        recovered = ranked_recovered = 0
        for index, row in missing:
            outcome = observe(
                retriever,
                saved_lexical[index].query,
                limit=config.candidate_limit,
                scope=inputs.scope,
            )
            trace = live[-1]
            require_prefix(
                trace, saved_lexical[index], saved_dense[index], inputs.rrf.branch_limit
            )
            plan = evidence[row.scenario_id]
            union = tuple(
                hit.chunk.chunk_id
                for branch in (trace.lexical, trace.dense)
                for hit in branch.hits
            )
            recovered += plan.score(union).joint_success
            ranked_recovered += plan.score(
                tuple(hit.chunk.chunk_id for hit in outcome.hits)
            ).joint_success
        trial = {
            "queries": len(missing),
            "union_recovered": recovered,
            "ranked_recovered": ranked_recovered,
        }
        if not recovered:
            return {"probe": trial}

        # Use a fresh process for independent verification. Within this measured
        # pass, warm the same four queries as the original live benchmark.
        for query in inputs.partition.scenarios[0].variants.model_dump().values():
            result = observe(
                retriever, query, limit=config.candidate_limit, scope=inputs.scope
            )
            if result.status in {"error", "timeout"}:
                raise RuntimeError("depth trial warm-up failed")
        live.clear()
        dense.timings.clear()
        dense.scores.clear()
        rows, times = run_queries(
            retriever, inputs.partition, evidence, inputs.scope, config
        )
        for trace, left, right in zip(live, saved_lexical, saved_dense, strict=True):
            require_prefix(trace, left, right, inputs.rrf.branch_limit)
        return {
            "probe": trial,
            "full": aggregate(inputs, evidence, rows, live),
            "paired_vs_depth20": paired(baseline, rows),
            "runtime": {
                **runtime,
                **_runtime(encoder),
                "warm_retrieval_ms": distribution(times),
                "warm_lexical_ms": distribution(
                    [trace.lexical.latency_ms for trace in live]
                ),
                "warm_dense_encoding_ms": distribution(
                    [timing.encode_ms for timing in dense.timings]
                ),
                "warm_dense_vector_search_ms": distribution(
                    [timing.vector_search_ms for timing in dense.timings]
                ),
            },
        }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("packing", "depth", "verify"))
    parser.add_argument(
        "--name", required=True, help="JSON basename in ignored retrieval outputs"
    )
    args = parser.parse_args()
    if Path(args.name).name != args.name or not args.name.endswith(".json"):
        parser.error("--name must be a JSON basename")
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    root = Path.cwd()
    inputs = load_rankings(root, list(_DEFAULT_ARCHIVES))
    if args.mode == "verify":
        selected = SelectedRetrieval.model_validate_json(
            regular_file(root, SELECTED_CONFIG).read_bytes()
        )
        selected.verify_pins(
            inputs.reference["evaluation"], inputs.reference["method_results"][_MODEL]
        )
    evidence = development_evidence(inputs.partition, inputs.bundle)
    if (
        sum(len(plan.owners) for plan in evidence.values())
        != inputs.config.gold_passages
    ):
        raise ValueError("invalid development gold mapping")
    rows, traces = replay(inputs, evidence, diverse=False)
    report = {
        "evaluation_split": "development",
        "evaluation": inputs.reference["evaluation"],
        "rrf_k": inputs.rrf.k,
        "baseline_depth": inputs.rrf.branch_limit,
        "depth_trial_limit": _WIDER_LIMIT,
        "baseline": aggregate(inputs, evidence, rows, traces),
    }
    if args.mode == "depth":
        report["depth_trial"] = depth_trial(root, inputs, evidence, rows, traces)
    elif args.mode == "packing":
        alternative, alternative_traces = replay(inputs, evidence, diverse=True)
        report["packing_trial"] = {
            **aggregate(inputs, evidence, alternative, alternative_traces),
            "paired_vs_rank_order": paired(rows, alternative),
        }
    path = root / "data" / "processed" / "retrieval" / args.name
    with path.open("x", encoding="utf-8", newline="\n") as output:
        json.dump(report, output, indent=2, sort_keys=True, allow_nan=False)
        output.write("\n")
    print(f"Wrote {args.mode} development report to {args.name}")


if __name__ == "__main__":
    main()
