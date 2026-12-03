"""Run the three independent Stage 3.3 comparisons with local assets."""

import argparse
import json
import os
from collections import Counter
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from time import monotonic, perf_counter_ns

from profile_local_generation import PIN, gpu_samples, server

from supportiq.data.dense_baseline import _runtime, distribution
from supportiq.data.hybrid_baseline import _DEFAULT_ARCHIVES, load_rankings, open_live
from supportiq.data.hybrid_retrieval import HybridRetriever, fuse
from supportiq.data.reranker_candidates import DENSE, saved_depth20
from supportiq.data.retrieval_baseline import (
    QueryResult,
    _peak_process_ram_bytes,
    summarize_slices,
)
from supportiq.data.retrieval_context import (
    SELECTED_CONFIG,
    SelectedRetrieval,
    observe,
    pack_context,
    result_digest,
)
from supportiq.data.retrieval_evaluation import development_evidence
from supportiq.data.retrieval_selection import paired, require_prefix
from supportiq.data.retrieval_variants import (
    decompose,
    expansion,
    merge,
    pack_native_cost,
    words,
)
from supportiq.generation import GenerationRequest
from supportiq.ollama_generation import OllamaAssessedGenerator, OllamaPin
from supportiq.rag_evidence import issue_evidence, passages

CONFIG = Path("config/retrieval/cloudflare-stage33.json")
OUTPUT = Path("data/processed/retrieval/stage33")
REPORT = Path("reports/retrieval/cloudflare-stage33/summary.json")
ARMS = ("expansion", "decomposition", "packing")


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def ids(hits):
    return tuple(hit.chunk.chunk_id for hit in hits)


def elapsed(start):
    return (perf_counter_ns() - start) / 1e6


def emitted(query, mode, glossary):
    if mode == "expansion":
        extra = expansion(query, glossary)
        return (extra,) if extra else ()
    return decompose(query)


def score_rows(inputs, raws):
    plans = development_evidence(inputs.partition, inputs.bundle)
    rows = {}
    failures = {}
    eligible = {}
    timing = {}
    details = {}
    for arm, data in raws.items():
        values, misses, eligible_by_language, row_details = [], Counter(), Counter(), []
        for case, row in zip(
            (
                case
                for case in inputs.partition.scenarios
                for _ in case.variants.model_dump()
            ),
            data["rows"],
            strict=True,
        ):
            plan = plans.get(case.scenario_id)
            ranked, packed = tuple(row["ranked"]), tuple(row["packed"])
            scores = {}
            reason = None
            if plan:
                scores = {
                    f"at_{k}": plan.score(ranked, cutoff=k)
                    for k in inputs.config.depths
                }
                scores["packed"] = plan.score(packed)
                if row["status"] in {"timeout", "error"}:
                    reason = "branch_execution"
                elif not plan.score(row["union"]).joint_success:
                    reason = "candidate_retrieval"
                elif not plan.score(ranked).joint_success:
                    reason = "fusion_cutoff"
                elif not scores["packed"].joint_success:
                    reason = "context_packing"
                elif not plan.score(row["issued"]).joint_success:
                    reason = "evidence_restriction"
                else:
                    reason = "covered"
                misses[reason] += 1
                if plan.score(row["issued"]).joint_success:
                    eligible_by_language[row["language"]] += 1
                    eligible_by_language["overall"] += 1
                    eligible_by_language[case.rubric.scenario_type] += 1
            values.append(
                QueryResult(
                    case.scenario_id,
                    row["language"],
                    case.rubric.scenario_type,
                    case.topic or "none",
                    row["status"],
                    ranked,
                    packed,
                    row["estimated_tokens"],
                    row["skips"],
                    scores,
                )
            )
            row_details.append(
                {
                    "id": case.scenario_id,
                    "language": row["language"],
                    "first_failure": reason,
                }
            )
        rows[arm], failures[arm], eligible[arm], details[arm] = (
            values,
            dict(misses),
            dict(eligible_by_language),
            row_details,
        )
        timing[arm] = {
            "first_ms": data["rows"][0]["wall_ms"],
            "warm_ms": distribution([row["wall_ms"] for row in data["rows"][1:]]),
        }
    return rows, failures, eligible, timing, details


def search_arms(root, inputs, selected, config, saved, base, descriptors):
    records = {name: [] for name in ("baseline", "expansion", "decomposition")}
    notes = []
    with (
        gpu_samples() as gpu,
        open_live(root, inputs, DENSE) as (lexical, dense, encoder),
    ):
        hybrid = HybridRetriever(
            lexical,
            dense,
            inputs.scope,
            k=selected.fusion_k,
            branch_limit=selected.branch_limit,
            record=notes.append,
        )
        search_times = []
        for index, ((language, query), original) in enumerate(
            zip(descriptors, base, strict=True)
        ):
            search = observe(
                hybrid, query, limit=selected.candidate_limit, scope=inputs.scope
            )
            require_prefix(
                notes[-1],
                inputs.rankings["bm25"][index],
                inputs.rankings[DENSE][index],
                selected.branch_limit,
            )
            if ids(search.hits) != ids(original):
                raise ValueError("live original query differs from verified baseline")
            search_times.append(search.latency_ms)
            trace = saved[index]
            union = (*trace.lexical.hits, *trace.dense.hits)
            records["baseline"].append(
                finish(
                    original,
                    union,
                    language,
                    query,
                    search.latency_ms,
                    selected,
                    inputs.scope,
                )
            )
            records["expansion"].append(
                variant(
                    "expansion",
                    lexical,
                    hybrid,
                    notes,
                    original,
                    union,
                    language,
                    query,
                    search.latency_ms,
                    selected,
                    inputs.scope,
                    config,
                )
            )
        print("Completed 240 expansion and baseline requests", flush=True)
        for index, ((language, query), original) in enumerate(
            zip(descriptors, base, strict=True)
        ):
            trace = saved[index]
            records["decomposition"].append(
                variant(
                    "decomposition",
                    lexical,
                    hybrid,
                    notes,
                    original,
                    (*trace.lexical.hits, *trace.dense.hits),
                    language,
                    query,
                    search_times[index],
                    selected,
                    inputs.scope,
                    config,
                )
            )
        print("Completed 240 decomposition requests", flush=True)
        runtime = _runtime(encoder)
    runtime["sampled_peak_board_mib"] = max(used for used, _ in gpu)
    return {
        name: {"rows": rows, "runtime_shared_search_process": runtime}
        for name, rows in records.items()
    }


def finish(
    ranked, union, language, query, search_ms, selected, scope, *, pack=pack_context
):
    started = perf_counter_ns()
    packed, estimated, skips = pack(ranked, budget=selected.estimated_token_budget)
    issued = tuple(
        chunk.chunk_id
        for chunk in issue_evidence(tuple(scope[i] for i in packed), scope).values()
    )
    return {
        "language": language,
        "query_sha256": sha256(query.encode()).hexdigest(),
        "ranked": ids(ranked),
        "union": tuple(dict.fromkeys(ids(union))),
        "packed": packed,
        "issued": issued,
        "status": "ok" if ranked else "empty",
        "estimated_tokens": estimated,
        "skips": skips,
        "search_ms": search_ms,
        "wall_ms": search_ms + elapsed(started),
    }


def variant(
    mode,
    lexical,
    hybrid,
    notes,
    original,
    union,
    language,
    query,
    original_ms,
    selected,
    scope,
    config,
):
    started = perf_counter_ns()
    extras, extra_hits, statuses = [], [], []
    for text in emitted(query, mode, config["glossary"]):
        if mode == "decomposition":
            result = observe(hybrid, text, limit=selected.candidate_limit, scope=scope)
            extra_hits.extend((*notes[-1].lexical.hits, *notes[-1].dense.hits))
        else:
            result = observe(lexical, text, limit=selected.branch_limit, scope=scope)
            extra_hits.extend(result.hits)
        statuses.append(result.status)
        extras.append(result.hits)
    ranked = merge(
        original,
        extras,
        k=config["extra_rank_k"],
        weight=config["extra_rank_weight"],
        limit=selected.candidate_limit,
    )
    row = finish(
        ranked,
        (*union, *extra_hits),
        language,
        query,
        original_ms + elapsed(started),
        selected,
        scope,
    )
    if {"timeout", "error"}.intersection(statuses):
        # Keep the verified original result and expose the incomplete experiment separately.
        row = finish(
            original,
            union,
            language,
            query,
            original_ms + elapsed(started),
            selected,
            scope,
        )
    return row | {"extra_statuses": statuses}


def native_packing(config, selected, inputs, base, descriptors, originals):
    log = OUTPUT / "tokenizer-server.log"
    pin = OllamaPin.model_validate_json(PIN.read_bytes())
    costs, rows = {}, []
    with gpu_samples() as gpu, server(log, model=pin.model):
        model = OllamaAssessedGenerator(pin, log)
        started = perf_counter_ns()
        model._preflight(
            model._request(GenerationRequest(query="Context sizing.")),
            monotonic() + pin.deadline_seconds,
        )
        for chunk_id in sorted({ident for ranking in base for ident in ids(ranking)}):
            costs[chunk_id] = model.native_token_count(
                inputs.scope[chunk_id].text,
                monotonic() + pin.deadline_seconds,
                add_special=False,
                parse_special=False,
            )
        setup_ms = elapsed(started)
        for (language, query), hits, original in zip(
            descriptors, base, originals, strict=True
        ):

            def pack(ranking, *, budget):
                return pack_native_cost(
                    ranking, budget=budget, costs=costs, window=config["packing_window"]
                )

            row = finish(
                hits,
                tuple(inputs_to_hits(original["union"], inputs.scope)),
                language,
                query,
                original["search_ms"],
                selected,
                inputs.scope,
                pack=pack,
            )
            audited = {}
            for name, context in (("original", original), ("variant", row)):
                issued = issue_evidence(
                    tuple(inputs.scope[i] for i in context["packed"]), inputs.scope
                )
                request = GenerationRequest(query=query, evidence=passages(issued))
                started = perf_counter_ns()
                count = model._preflight(
                    model._request(request), monotonic() + pin.deadline_seconds
                )
                audited[name] = {
                    "prompt_tokens": count,
                    "render_and_count_ms": elapsed(started),
                }
            row["prompt_audit"] = audited
            row["wall_ms_with_token_audit"] = (
                row["wall_ms"] + audited["variant"]["render_and_count_ms"]
            )
            rows.append(row)
        print("Completed 240 packing comparisons and native prompt audits", flush=True)
    return {
        "rows": rows,
        "native_costs_sha256": result_digest(costs),
        "native_costs": len(costs),
        "setup_ms": setup_ms,
        "sampled_peak_board_mib": max(used for used, _ in gpu),
        "peak_process_ram_bytes": _peak_process_ram_bytes(),
        "pin_sha256": sha256(PIN.read_bytes()).hexdigest(),
        "context_tokens": pin.context_length,
        "output_reserve": pin.output_reserve,
    }


def inputs_to_hits(chunk_ids, scope):
    from supportiq.retrieval import SearchHit

    return (SearchHit(scope[ident], 0.0) for ident in chunk_ids)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("search", "packing", "report"))
    mode = parser.parse_args().mode
    os.environ.update(
        HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", LANGSMITH_TRACING="false"
    )
    root = Path.cwd()
    config_bytes = CONFIG.read_bytes()
    config = json.loads(config_bytes)
    selected = SelectedRetrieval.model_validate_json(Path(SELECTED_CONFIG).read_bytes())
    inputs = load_rankings(root, _DEFAULT_ARCHIVES)
    selected.verify_pins(
        inputs.reference["evaluation"], inputs.reference["method_results"][DENSE]
    )
    saved = saved_depth20(root, inputs)
    base = [
        fuse(
            trace.lexical.hits,
            trace.dense.hits,
            k=selected.fusion_k,
            limit=selected.candidate_limit,
        )
        for trace in saved
    ]
    descriptors = [
        (lang, text)
        for case in inputs.partition.scenarios
        for lang, text in case.variants.model_dump().items()
    ]
    source_chunks = [
        f" {' '.join(words(chunk.text))} " for chunk in inputs.scope.values()
    ]
    if any(
        not any(f" {' '.join(words(label))} " in text for text in source_chunks)
        for label in config["glossary"]
    ):
        raise ValueError("glossary target is absent from verified corpus")
    pin = {
        "benchmark_sha256": inputs.config.benchmark_sha256,
        "release_id": selected.release_id,
        "selected_config_sha256": sha256(
            Path(SELECTED_CONFIG).read_bytes()
        ).hexdigest(),
        "experiment_config_sha256": sha256(config_bytes).hexdigest(),
    }
    OUTPUT.mkdir(parents=True, exist_ok=True)
    if mode == "search":
        write(
            OUTPUT / "search.json",
            {
                "pins": pin,
                **search_arms(root, inputs, selected, config, saved, base, descriptors),
            },
        )
        return
    captured = json.loads((OUTPUT / "search.json").read_bytes())
    if captured.pop("pins") != pin:
        raise ValueError("captured search identity changed")
    if mode == "packing":
        write(
            OUTPUT / "packing.json",
            {
                "pins": pin,
                **native_packing(
                    config,
                    selected,
                    inputs,
                    base,
                    descriptors,
                    captured["baseline"]["rows"],
                ),
            },
        )
        return
    packing = json.loads((OUTPUT / "packing.json").read_bytes())
    if packing.pop("pins") != pin:
        raise ValueError("captured packing identity changed")
    captured["packing"] = packing
    for name, data in captured.items():
        for (language, query), original, row in zip(
            descriptors, base, data["rows"], strict=True
        ):
            ranked, packed, union = row["ranked"], row["packed"], set(row["union"])
            if (
                row["language"] != language
                or row["query_sha256"] != sha256(query.encode()).hexdigest()
                or len(ranked) != len(set(ranked))
                or len(ranked) > selected.candidate_limit
                or not set(ranked) <= union <= inputs.scope.keys()
                or packed != [ident for ident in ranked if ident in set(packed)]
                or (name in {"baseline", "packing"} and ranked != list(ids(original)))
            ):
                raise ValueError("captured ranking does not match the verified request")
            chunks = tuple(inputs.scope[ident] for ident in packed)
            issued = issue_evidence(chunks, inputs.scope)
            if (
                row["issued"] != [chunk.chunk_id for chunk in issued.values()]
                or sum(chunk.estimated_tokens for chunk in chunks)
                != row["estimated_tokens"]
                or row["estimated_tokens"] > selected.estimated_token_budget
            ):
                raise ValueError(
                    "captured packed context violates evidence or token policy"
                )
    summarize(config, inputs, pin, captured)


def summarize(config, inputs, pin, captured):
    rows, failures, eligible, timing, details = score_rows(inputs, captured)
    baseline = rows["baseline"]
    receipt = json.loads(
        Path("reports/retrieval/cloudflare-selection/comparison.json").read_bytes()
    )["reproducibility"]
    baseline_digest = result_digest([asdict(row) for row in baseline])
    if baseline_digest != receipt["query_results_sha256"]:
        raise ValueError("baseline replay differs from committed result identity")
    summary = {}
    for name, data in captured.items():
        results = rows[name]
        shifts = paired(baseline, results)
        gains, losses = [], []
        for left, right, detail in zip(baseline, results, details[name], strict=True):
            if not left.evidence:
                continue
            before, after = (
                left.evidence["packed"].joint_success,
                right.evidence["packed"].joint_success,
            )
            if before != after:
                (gains if after else losses).append(detail)
        arm = {
            "quality": summarize_slices(results, inputs.config.depths),
            "paired_vs_baseline": shifts,
            "gains": gains,
            "losses": losses,
            "failure_attribution": failures[name],
            "eligible_joint_success": eligible[name],
            "timing": timing[name],
            "resources": {key: value for key, value in data.items() if key != "rows"},
            "triggered": sum(bool(row.get("extra_statuses")) for row in data["rows"]),
            "extra_search_statuses": dict(
                Counter(
                    status
                    for row in data["rows"]
                    for status in row.get("extra_statuses", ())
                )
            ),
            "ranked_packed_sha256": result_digest(
                [[row.ranked_chunk_ids, row.packed_chunk_ids] for row in results]
            ),
        }
        if name == "packing":
            arm["warm_ms_with_token_audit"] = distribution(
                [row["wall_ms_with_token_audit"] for row in data["rows"][1:]]
            )
            arm["prompt_tokens"] = {
                label: distribution(
                    [
                        row["prompt_audit"][label]["prompt_tokens"]
                        for row in data["rows"]
                    ]
                )
                for label in ("original", "variant")
            }
        targets = config["targets"]
        overall = arm["quality"]["overall"]["evidence"]["packed"]["joint_successes"]
        multi = arm["quality"]["by_scenario_type"]["multi_document"]["evidence"][
            "packed"
        ]["joint_successes"]
        warm = arm.get("warm_ms_with_token_audit", timing[name]["warm_ms"])
        arm["gates"] = {
            "overall_coverage": overall >= targets["answerable"],
            "multi_document_coverage": multi >= targets["multi_document"],
            "no_net_language_regression": all(
                shifts[lang]["gains"] >= shifts[lang]["losses"]
                for lang in ("en", "msa", "ar_jo", "ar_en_mixed")
            ),
            "warm_p95": warm["p95"] <= config["warm_p95_limit_ms"],
            "no_optional_search_failures": not (
                {"timeout", "error"} & arm["extra_search_statuses"].keys()
            ),
        }
        summary[name] = arm
    write(
        REPORT,
        {
            "schema_version": 1,
            "split": "development",
            "pins": pin | {"baseline_results_sha256": baseline_digest},
            "gates": config["targets"] | {"warm_p95_ms": config["warm_p95_limit_ms"]},
            "arms": summary,
        },
    )


if __name__ == "__main__":
    main()
