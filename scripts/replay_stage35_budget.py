"""Replay the Stage 3.5 evidence-budget audit from verified local rankings."""

import json
from pathlib import Path
from statistics import median

from diagnose_separated_grounding import DRAFT, DRAFT_ADAPTER
from groq_generation import COMPLETION, MODELS, payload, reservation

from supportiq.data.hybrid_baseline import _DEFAULT_ARCHIVES, load_rankings
from supportiq.data.hybrid_retrieval import fuse
from supportiq.data.reranker_candidates import saved_depth20
from supportiq.data.retrieval_context import (
    SELECTED_CONFIG,
    SelectedRetrieval,
    pack_context,
)
from supportiq.data.retrieval_evaluation import development_evidence
from supportiq.generation import GenerationRequest
from supportiq.rag_evidence import issue_evidence, passages

BUDGETS = (2000, 2500, 3000, 4000)
LANGUAGES = ("en", "msa", "ar_jo", "ar_en_mixed")


def coverage(keys):
    return {
        "overall": len(keys),
        "multi_document": sum(kind == "multi_document" for _, _, kind in keys),
        "languages": {
            label: sum(language == label for _, language, _ in keys)
            for label in LANGUAGES
        },
    }


def replay(ranked_rows, evidence, scope, budget):
    packed_success, issued_success, prefiltered_success = set(), set(), set()
    eligible_tokens = []
    restricted_occurrences = restricted_requests = restricted_tokens = 0
    input_reserve = []
    for ranked, case, language, query in ranked_rows:
        packed, used, _ = pack_context(ranked, budget=budget)
        issued = issue_evidence(tuple(scope[ident] for ident in packed), scope)
        eligible = tuple(chunk.chunk_id for chunk in issued.values())
        prefiltered, _, _ = pack_context(
            tuple(
                hit
                for hit in ranked
                if not hit.chunk.evidence.requires_additional_evidence
            ),
            budget=budget,
        )
        eligible_size = sum(chunk.estimated_tokens for chunk in issued.values())
        eligible_tokens.append(eligible_size)
        restricted_occurrences += len(packed) - len(eligible)
        restricted_requests += packed != eligible
        restricted_tokens += used - eligible_size
        request = GenerationRequest(query=query, evidence=passages(issued))
        body = payload(
            MODELS[0],
            DRAFT,
            request.model_dump(mode="json", exclude={"history"}),
            DRAFT_ADAPTER,
        )
        input_reserve.append(reservation(body) - COMPLETION)
        if plan := evidence.get(case.scenario_id):
            key = (case.scenario_id, language, case.rubric.scenario_type)
            for ids, successes in (
                (packed, packed_success),
                (eligible, issued_success),
                (prefiltered, prefiltered_success),
            ):
                if plan.score(ids).joint_success:
                    successes.add(key)
    return issued_success, {
        "budget": budget,
        "packed": coverage(packed_success),
        "issued": coverage(issued_success),
        "eligibility_first": coverage(prefiltered_success),
        "eligible_tokens_median": median(eligible_tokens),
        "restricted_requests": restricted_requests,
        "restricted_chunk_occurrences": restricted_occurrences,
        "restricted_estimated_tokens": restricted_tokens,
        "max_groq_input_reservation": max(input_reserve),
        "groq_requests_exceeding_8000_tpm": sum(
            tokens + COMPLETION > 8000 for tokens in input_reserve
        ),
    }


def main():
    root = Path.cwd()
    selected = SelectedRetrieval.model_validate_json(
        (root / SELECTED_CONFIG).read_bytes()
    )
    inputs = load_rankings(root, _DEFAULT_ARCHIVES)
    selected.verify_pins(
        inputs.reference["evaluation"], inputs.reference["method_results"]["qwen3-0.6b"]
    )
    descriptors = (
        (case, language, query)
        for case in inputs.partition.scenarios
        for language, query in case.variants.model_dump().items()
    )
    rows = [
        (
            fuse(
                trace.lexical.hits,
                trace.dense.hits,
                k=selected.fusion_k,
                limit=selected.candidate_limit,
            ),
            case,
            language,
            query,
        )
        for trace, (case, language, query) in zip(
            saved_depth20(root, inputs), descriptors, strict=True
        )
    ]
    if len(rows) != 240:
        raise ValueError("expected all 240 development formulations")
    evidence = development_evidence(inputs.partition, inputs.bundle)
    results = []
    baseline = None
    for budget in BUDGETS:
        issued, summary = replay(rows, evidence, inputs.scope, budget)
        if baseline is None:
            baseline = issued
        results.append(
            summary
            | {"gains": sorted(issued - baseline), "losses": sorted(baseline - issued)}
        )
    print(
        json.dumps(
            {
                "release_id": selected.release_id,
                "benchmark_sha256": inputs.config.benchmark_sha256,
                "split": "development",
                "formulations": len(rows),
                "results": results,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
