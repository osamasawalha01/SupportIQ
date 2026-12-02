"""Run the isolated BGE reranker development comparison on pinned candidates."""

import argparse
import json
import os
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter_ns

from supportiq.retrieval import SearchHit

from .acquisition_io import safe_path
from .dense_baseline import _runtime, distribution
from .hybrid_baseline import _DEFAULT_ARCHIVES, Inputs, load_rankings, open_live
from .hybrid_evaluation import ReplayRetriever, SavedRanking
from .hybrid_retrieval import HybridRetriever, HybridTrace
from .release_models import regular_file
from .reranker import MODEL_PIN, TorchReranker, model_files, rank_passages
from .reranker_candidates import (
    DENSE,
    DEPTHS,
    candidate_pin,
    capture_depth30,
    pools,
    read_candidates,
    saved_depth20,
)
from .retrieval_baseline import run_queries
from .retrieval_context import result_digest
from .retrieval_evaluation import development_evidence
from .retrieval_selection import aggregate, paired
from .retrieval_tracking import REPORT

LOCAL = "data/processed/retrieval"
CANDIDATES = "rerank-depth30-v1.json"


@dataclass(frozen=True)
class QueryPool:
    query: str
    language: str
    depth20: tuple[SearchHit, ...]
    depth30: tuple[SearchHit, ...]

    def at(self, depth: int) -> tuple[SearchHit, ...]:
        return self.depth20 if depth == 20 else self.depth30


def queries(inputs: Inputs, traces: dict[int, list[HybridTrace]]) -> list[QueryPool]:
    k = inputs.rrf.k
    return [
        QueryPool(
            text, language, pools(left, depth=20, k=k), pools(right, depth=30, k=k)
        )
        for (language, text), left, right in zip(
            (
                item
                for case in inputs.partition.scenarios
                for item in case.variants.model_dump().items()
            ),
            traces[20],
            traces[30],
            strict=True,
        )
    ]


def representative(queries: list[QueryPool], count: int) -> list[QueryPool]:
    """Take evenly spaced length strata per language, with no relevance labels."""
    sample = []
    for language in sorted({row.language for row in queries}):
        ordered = sorted(
            (row for row in queries if row.language == language),
            key=lambda row: (
                max((len(hit.chunk.text) for hit in row.depth30), default=0),
                len(row.query),
            ),
        )
        for rank in range(count):
            sample.append(ordered[rank * (len(ordered) - 1) // (count - 1)])
    return sample


def _ms(start: int) -> float:
    return (perf_counter_ns() - start) / 1e6


def _measure(model: TorchReranker, query: str, hits: tuple[SearchHit, ...], batch: int):
    model.torch.cuda.synchronize()
    started = perf_counter_ns()
    pairs = model.encode(query, hits)
    values = model.logits(pairs, batch_size=batch)
    model.torch.cuda.synchronize()
    scores = {
        hit.chunk.chunk_id: score for hit, score in zip(hits, values, strict=True)
    }
    rank_passages(hits, scores, limit=max(1, len(hits)))
    return scores, [len(pair["input_ids"]) for pair in pairs], _ms(started)


def _ranked_ids(
    hits: tuple[SearchHit, ...], scores: dict[str, float]
) -> tuple[str, ...]:
    return tuple(hit.chunk.chunk_id for hit in rank_passages(hits, scores, limit=20))


def feasibility(model: TorchReranker, cases: list[QueryPool]) -> dict:
    selected = representative(cases, 2)
    _measure(model, selected[0].query, selected[0].depth30, 1)
    measurements = {}
    baseline = []
    for batch in (1, 4):
        model.torch.cuda.reset_peak_memory_stats()
        timings, lengths, changes, drift = [], [], 0, 0.0
        for i, row in enumerate(selected):
            scores, nums, elapsed = _measure(model, row.query, row.depth30, batch)
            timings.append(elapsed)
            lengths.extend(nums)
            if batch == 1:
                baseline.append(scores)
            else:
                drift = max(
                    drift,
                    max(
                        (
                            abs(value - baseline[i][key])
                            for key, value in scores.items()
                        ),
                        default=0.0,
                    ),
                )
                changes += _ranked_ids(row.depth30, scores) != _ranked_ids(
                    row.depth30, baseline[i]
                )
        measurements[str(batch)] = {
            "query_rerank_ms": distribution(timings),
            "pair_tokens": distribution(lengths),
            "peak_reserved_bytes": model.torch.cuda.max_memory_reserved(),
            "peak_allocated_bytes": model.torch.cuda.max_memory_allocated(),
            "changed_top20_rankings_vs_batch1": changes,
            "max_logit_delta_vs_batch1": drift,
        }
        # Before timing another batch size, release the prior activation cache.
        model.torch.cuda.empty_cache()
    return {
        "queries": len(selected),
        "model_context_tokens": model.max_tokens,
        "fp16_weights": next(model.model.parameters()).dtype == model.torch.float16,
        "gpu": model.torch.cuda.get_device_name(0),
        "batches": measurements,
    }


def score(model: TorchReranker, cases: list[QueryPool], batch_size: int) -> dict:
    scores, tokens = [], []
    model.torch.cuda.reset_peak_memory_stats()
    started = perf_counter_ns()
    for index, row in enumerate(cases, 1):
        values, lengths, _ = _measure(model, row.query, row.depth30, batch_size)
        scores.append(values)
        tokens.extend(lengths)
        if index % 60 == 0:
            print(f"Scored {index}/{len(cases)} development formulations", flush=True)
    repeat = {"queries": 0, "matching_top20": 0, "max_logit_delta": 0.0}
    positions = {id(row): index for index, row in enumerate(cases)}
    for row in representative(cases, 2):
        previous = scores[positions[id(row)]]
        fresh, _, _ = _measure(model, row.query, row.depth30, batch_size)
        repeat["queries"] += 1
        repeat["max_logit_delta"] = max(
            repeat["max_logit_delta"],
            max((abs(previous[key] - fresh[key]) for key in fresh), default=0.0),
        )
        repeat["matching_top20"] += all(
            _ranked_ids(row.at(depth), fresh) == _ranked_ids(row.at(depth), previous)
            for depth in DEPTHS
        )
    return {
        "scores": scores,
        "scores_sha256": result_digest(scores),
        "pair_tokens": distribution(tokens),
        "max_supported_tokens": model.max_tokens,
        "batch_size": batch_size,
        "peak_reserved_bytes": model.torch.cuda.max_memory_reserved(),
        "peak_allocated_bytes": model.torch.cuda.max_memory_allocated(),
        "score_and_repeat_ms": _ms(started),
        "repeat": repeat,
    }


def compare(
    inputs: Inputs,
    cases: list[QueryPool],
    traces: dict[int, list[HybridTrace]],
    scores: list[dict],
) -> dict:
    evidence = development_evidence(inputs.partition, inputs.bundle)
    if (
        sum(len(plan.owners) for plan in evidence.values())
        != inputs.config.gold_passages
    ):
        raise ValueError("reranker evaluation requires the pinned gold mapping")
    reductions, results = {}, {}
    limit = inputs.config.candidate_limit
    for depth in DEPTHS:
        for rerank in (False, True):
            name = f"depth{depth}-{'rerank' if rerank else 'rrf'}"
            saved = []
            for row, logits in zip(cases, scores, strict=True):
                if logits.keys() != {hit.chunk.chunk_id for hit in row.depth30}:
                    raise ValueError(
                        "score cache does not cover the exact candidate union"
                    )
                pool = row.at(depth)
                hits = (
                    rank_passages(pool, logits, limit=limit) if rerank else pool[:limit]
                )
                saved.append(
                    SavedRanking(row.query, "ok" if hits else "empty", hits, None)
                )
            replay = ReplayRetriever(saved, branch_limit=limit)
            rows, _ = run_queries(
                replay, inputs.partition, evidence, inputs.scope, inputs.config
            )
            reductions[name] = rows
            results[name] = aggregate(inputs, evidence, rows, traces[depth])
            if rerank:
                results[name]["paired_vs_control"] = paired(
                    reductions[f"depth{depth}-rrf"], rows
                )
                results[name]["paired_vs_selected"] = paired(
                    reductions["depth20-rrf"], rows
                )
    return results


def live(
    root: Path,
    inputs: Inputs,
    model: TorchReranker,
    cases: list[QueryPool],
    batch_size: int,
    cached_scores: list[dict],
) -> dict:
    timings = {}
    limit = inputs.config.candidate_limit
    sample = representative(cases, 4)
    positions = {id(row): index for index, row in enumerate(cases)}
    with open_live(root, inputs, DENSE) as (lexical, dense, encoder):
        for depth in DEPTHS:
            search = HybridRetriever(
                lexical, dense, inputs.scope, k=inputs.rrf.k, branch_limit=depth
            )
            retrieval, ranking, total = [], [], []
            parity = []
            for row in (sample[0], *sample):
                started = perf_counter_ns()
                pool = search.search(row.query, limit=2 * depth)
                observed = tuple(hit.chunk.chunk_id for hit in pool)
                expected = tuple(hit.chunk.chunk_id for hit in row.at(depth))
                if observed != expected:
                    raise ValueError(
                        "live candidate union differs from the pinned experiment"
                    )
                retrieved = _ms(started)
                scores, _, elapsed = _measure(model, row.query, pool, batch_size)
                rank_passages(pool, scores, limit=limit)
                retrieval.append(retrieved)
                ranking.append(elapsed)
                total.append(_ms(started))
                parity.append(
                    _ranked_ids(pool, scores)
                    == _ranked_ids(row.at(depth), cached_scores[positions[id(row)]])
                )
            timings[f"depth{depth}"] = {
                "first_request_ms": total[0],
                "warm_retrieval_plus_rerank_ms": distribution(total[1:]),
                "warm_candidate_retrieval_ms": distribution(retrieval[1:]),
                "warm_rerank_ms": distribution(ranking[1:]),
                "warm_rankings_equal_to_cached": sum(parity[1:]),
            }
        return {
            "runtime": _runtime(encoder),
            "batch_size": batch_size,
            "model_swaps": 0,
            **timings,
        }


def load_score_cache(path: Path, pin: dict, cases: list[QueryPool]) -> dict:
    saved = json.loads(path.read_bytes())
    if (
        not isinstance(saved, dict)
        or saved.get("pin") != pin
        or not isinstance(saved.get("scores"), list)
        or len(saved["scores"]) != len(cases)
        or type(saved.get("batch_size")) is not int
        or saved["batch_size"] not in (1, 4)
    ):
        raise ValueError("score archive differs from verified development inputs")
    for row, scores in zip(cases, saved["scores"], strict=True):
        if not isinstance(scores, dict) or scores.keys() != {
            hit.chunk.chunk_id for hit in row.depth30
        }:
            raise ValueError("score cache does not cover the exact candidate union")
        rank_passages(row.depth30, scores, limit=max(1, len(row.depth30)))
    if saved.get("scores_sha256") != result_digest(saved["scores"]):
        raise ValueError("score archive checksum mismatch")
    return saved


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "mode", choices=("capture", "feasibility", "score", "replay", "live")
    )
    parser.add_argument("--name", required=True)
    parser.add_argument("--batch", type=int, choices=(1, 4), default=1)
    parser.add_argument("--scores", default="rerank-scores-v1.json")
    args = parser.parse_args()
    if any(
        Path(name).name != name or not name.endswith(".json")
        for name in (args.name, args.scores)
    ):
        parser.error("output and score inputs must be JSON basenames")
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    root = Path.cwd()
    inputs = load_rankings(root, list(_DEFAULT_ARCHIVES))
    depths = {depth: candidate_pin(root, inputs, depth) for depth in DEPTHS}
    if args.mode == "capture":
        output = capture_depth30(root, inputs)
    else:
        traces = {
            20: saved_depth20(root, inputs),
            30: read_candidates(
                json.loads(regular_file(root, f"{LOCAL}/{CANDIDATES}").read_bytes()),
                inputs,
                depth=30,
                receipt=depths[30],
            ),
        }
        cases = queries(inputs, traces)
        pin = {
            "candidate_receipts": {str(key): value for key, value in depths.items()},
            "evaluation": inputs.reference["evaluation"],
            "model_pin_sha256": result_digest(
                json.loads(regular_file(root, MODEL_PIN).read_bytes())
            ),
        }
        if args.mode in {"replay", "live"}:
            saved = load_score_cache(
                regular_file(root, f"{LOCAL}/{args.scores}"), pin, cases
            )
        if args.mode == "replay":
            arms = compare(inputs, cases, traces, saved["scores"])
            reference = json.loads(regular_file(root, REPORT).read_bytes())
            if (
                arms["depth20-rrf"]["query_results_sha256"]
                != reference["reproducibility"]["query_results_sha256"]
                or arms["depth30-rrf"]["query_results_sha256"]
                != reference["trials"]["depth30-full"]["query_results_sha256"]
            ):
                raise ValueError("unchanged RRF controls do not reproduce Stage 2.4")
            output = {"pin": pin, "scores_sha256": saved["scores_sha256"], "arms": arms}
        else:
            if args.mode == "live" and saved["batch_size"] != args.batch:
                raise ValueError("live batch size differs from the cached experiment")
            started = perf_counter_ns()
            model = TorchReranker(*model_files(root))
            loaded = _ms(started)
            if args.mode == "feasibility":
                result = feasibility(model, cases)
            elif args.mode == "live":
                result = live(root, inputs, model, cases, args.batch, saved["scores"])
            else:
                result = score(model, cases, args.batch)
            output = {"pin": pin, "reranker_verified_load_ms": loaded, **result}
    with safe_path(root, f"{LOCAL}/{args.name}").open(
        "x", encoding="utf-8", newline="\n"
    ) as file:
        json.dump(output, file, allow_nan=False, sort_keys=True, indent=2)
        file.write("\n")
    print(f"Wrote {args.mode} development result: {args.name}")


if __name__ == "__main__":
    main()
