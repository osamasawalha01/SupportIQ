"""Freeze and run the Stage 3.2 development-only Qwen3 8B route diagnostic."""

import argparse
import json
import os
from collections import Counter
from hashlib import sha256
from pathlib import Path
from time import monotonic

from diagnose_separated_grounding import (
    ROUTE_ADAPTER,
    AbstainRoute,
    AnswerRoute,
    ClarifyRoute,
    DiagnosticCalls,
    qwen_pin,
    run_case,
)
from profile_grounded_rag import LANGUAGES, REPORTS
from profile_local_generation import gpu_samples, server
from pydantic import TypeAdapter

from supportiq.data.hybrid_baseline import open_pinned_live
from supportiq.data.hybrid_retrieval import HybridRetriever
from supportiq.data.release_models import record_bytes, regular_file
from supportiq.data.retrieval_baseline import BaselineConfig, load_inputs
from supportiq.data.retrieval_context import (
    SELECTED_CONFIG,
    SelectedRetrieval,
    retrieve_context,
)
from supportiq.generation import GenerationRequest
from supportiq.ollama_generation import PORT, MinistralPin, OllamaGenerator, loopback
from supportiq.rag_evidence import issue_evidence, passages

STEM = "stage32-qwen8b-capability"
PLAN = Path("reports/generation/stage-3-2/qwen8b-capability-plan.json")
RUBRIC = Path("docs/STAGE_3_2_QWEN8B_CAPABILITY.md")
QUOTAS = {
    "unsupported_in_domain": 3,
    "out_of_domain": 3,
    "clarification": 4,
    "multi_document": 3,
    "straightforward": 3,
}
REQUEST_ORDER = (
    "straightforward",
    "multi_document",
    "clarification",
    "unsupported_in_domain",
    "out_of_domain",
)
PRIOR = (
    "stage32-sim8192.json",
    "stage32-seq8192.json",
    "stage32-corrected-final-sim8192.json",
)
CLARIFY = TypeAdapter(ClarifyRoute)


def freeze(partition, baseline, selected):
    prior_files = {name: (REPORTS / name).read_bytes() for name in PRIOR}
    used = {
        row["scenario_id"]
        for data in prior_files.values()
        for row in json.loads(data)["rows"]
    }
    excluded_families = {
        case.family_id for case in partition.scenarios if case.scenario_id in used
    }
    groups = {}
    for topic, count in QUOTAS.items():
        groups[topic] = []
        candidates = [
            case
            for case in partition.scenarios
            if case.family_id not in excluded_families
            and case.rubric.scenario_type == topic
        ]
        candidates.sort(
            key=lambda case: sha256(f"{STEM}:{case.scenario_id}".encode()).digest()
        )
        for case in candidates:
            if case.family_id in excluded_families:
                continue
            excluded_families.add(case.family_id)
            groups[topic].append(case.scenario_id)
            count -= 1
            if not count:
                break
        if count:
            raise ValueError(f"insufficient unused families for {topic}")
    scenarios = [ident for topic in REQUEST_ORDER for ident in groups[topic]]
    rows = [
        {"id": ident, "language": LANGUAGES[index % 4]}
        for index, ident in enumerate(scenarios)
    ]
    return {
        "schema_version": 1,
        "split": "development",
        "benchmark_sha256": baseline.benchmark_sha256,
        "retrieval_sha256": sha256(selected).hexdigest(),
        "rubric_sha256": sha256(RUBRIC.read_bytes()).hexdigest(),
        "prior_trace_sha256": {
            name: sha256(data).hexdigest() for name, data in prior_files.items()
        },
        "excluded_prior_scenarios": len(used),
        "cases": rows,
    }


class OracleCalls(DiagnosticCalls):
    """Supply only the action in this experimental arm, without gold content."""

    def __init__(self, model, action):
        super().__init__(model)
        self.action = action

    def call(self, phase, system, data, adapter):
        if phase != "route":
            return super().call(phase, system, data, adapter)
        if adapter is not ROUTE_ADAPTER:
            raise ValueError("unexpected router contract")
        if self.action == "answer":
            return AnswerRoute(action="answer")
        if self.action == "abstain":
            return AbstainRoute(action="abstain", reason="missing_documentation")
        return super().call(
            "oracle_missing_fact",
            system
            + " In this diagnostic the action is fixed to clarify. Identify the missing fact.",
            data,
            CLARIFY,
        )


def inputs():
    root = Path.cwd()
    baseline_bytes = regular_file(
        root, "config/retrieval/cloudflare-bm25.json"
    ).read_bytes()
    baseline = BaselineConfig.model_validate_json(baseline_bytes)
    partition, bundle = load_inputs(root, baseline)
    selected_bytes = regular_file(root, SELECTED_CONFIG).read_bytes()
    selected = SelectedRetrieval.model_validate_json(selected_bytes)
    report = json.loads(
        regular_file(
            root, "reports/retrieval/cloudflare-dense/summary.json"
        ).read_bytes()
    )
    receipt = report["method_results"]["qwen3-0.6b"]
    selected.verify_pins(report["evaluation"], receipt)
    if (
        sha256(baseline_bytes).hexdigest() != selected.lexical_config_sha256
        or sha256(record_bytes(bundle.manifest)).hexdigest()
        != selected.release_manifest_sha256
    ):
        raise ValueError("retrieval input identity mismatch")
    return partition, bundle, baseline, selected, selected_bytes, receipt


def execute(mode, bundle, baseline, selected, receipt, items, oracle_actions):
    root = Path.cwd()
    stem = f"{STEM}-{mode}"
    log = REPORTS / f"{stem}-server.log"
    scope = {
        chunk.chunk_id: chunk for chunks in bundle.chunks.values() for chunk in chunks
    }
    pin = qwen_pin(
        MinistralPin.model_validate_json(
            Path("config/generation/ollama-ministral3-diagnostic.json").read_bytes()
        )
    )
    if pin.context_length != 8192 or pin.output_reserve != 512:
        raise ValueError("unexpected model context settings")
    rows = []
    with (
        gpu_samples() as gpu,
        server(log, model=pin.model),
        open_pinned_live(root, bundle, scope, baseline, receipt, "qwen3-0.6b") as (
            lexical,
            dense,
            encoder,
        ),
    ):
        model = OllamaGenerator(pin, log)
        retriever = HybridRetriever(
            lexical,
            dense,
            scope,
            k=selected.fusion_k,
            branch_limit=selected.branch_limit,
        )
        for ident, language, query in items:
            start = monotonic()
            context = retrieve_context(
                retriever,
                query,
                release_id=selected.release_id,
                scope=scope,
                candidate_limit=selected.candidate_limit,
                context_budget=selected.estimated_token_budget,
            )
            evidence = issue_evidence(context.packed, scope)
            calls = (
                OracleCalls(model, oracle_actions[ident])
                if oracle_actions
                else DiagnosticCalls(model)
            )
            result = (
                {"outcome": "failure", "failure": "retrieval_" + context.status}
                if context.status in ("timeout", "error")
                else run_case(
                    calls,
                    GenerationRequest(query=query, evidence=passages(evidence)),
                    evidence,
                    selected.release_id,
                )
            )
            elapsed = monotonic() - start
            resident = loopback(PORT, "/api/ps", None, monotonic() + 5)["models"]
            rows.append(
                {
                    "id": ident,
                    "language": language,
                    "ranked": [hit.chunk.chunk_id for hit in context.ranked],
                    "issued": {ref: chunk.chunk_id for ref, chunk in evidence.items()},
                    "retrieval_ms": context.latency_ms,
                    "estimated_evidence_tokens": context.estimated_tokens,
                    "wall_seconds": elapsed,
                    "calls": calls.calls,
                    "generator_cpu_bytes": sum(
                        entry["size"] - entry["size_vram"] for entry in resident
                    ),
                    **result,
                }
            )
            print(
                len(rows),
                language,
                result.get("route", {}).get("action"),
                result["outcome"],
                flush=True,
            )
        encoder.synchronize()
    return {
        "mode": mode,
        "plan_sha256": sha256(PLAN.read_bytes()).hexdigest(),
        "model_digest": pin.digest,
        "context_tokens": pin.context_length,
        "peak_board_mib": max(used for used, _ in gpu),
        "rows": rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("freeze", "normal", "oracle"))
    mode = parser.parse_args().mode
    os.environ.update(
        HF_HUB_OFFLINE="1",
        TRANSFORMERS_OFFLINE="1",
        LANGSMITH_TRACING="false",
        LANGCHAIN_TRACING_V2="false",
    )
    partition, bundle, baseline, selected, selected_bytes, receipt = inputs()
    frozen = freeze(partition, baseline, selected_bytes)
    if mode == "freeze":
        with PLAN.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(json.dumps(frozen, indent=2) + "\n")
        print(Counter(row["language"] for row in frozen["cases"]), flush=True)
        return
    if json.loads(PLAN.read_bytes()) != frozen:
        raise ValueError("selection or scoring protocol changed since the freeze")
    output = REPORTS / f"{STEM}-{mode}.json"
    if output.exists():
        raise ValueError("run already exists")
    scenarios = {case.scenario_id: case for case in partition.scenarios}
    items = [
        (
            row["id"],
            row["language"],
            getattr(scenarios[row["id"]].variants, row["language"]),
        )
        for row in frozen["cases"]
    ]
    oracle_actions = (
        {ident: scenarios[ident].rubric.expected_action for ident, _, _ in items}
        if mode == "oracle"
        else {}
    )
    report = execute(mode, bundle, baseline, selected, receipt, items, oracle_actions)
    with output.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(report, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
