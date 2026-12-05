"""Build and track a development evaluation receipt from verified saved rankings."""

import argparse
import json
from hashlib import sha256
from pathlib import Path

from supportiq.data.retrieval_context import SELECTED_CONFIG, result_digest
from supportiq.data.retrieval_tracking import import_cards

RECEIPT = "reports/evaluation/stage-4-2/retrieval-receipt.json"
PROMOTION = "reports/mvp/evidence-budget-candidate/summary.json"
METHOD = "bm25+qwen3-0.6b-stage42-budget3000"
SCORER_FILES = (
    "scripts/stage42_evaluation.py",
    "src/supportiq/data/development_receipt.py",
    "src/supportiq/data/benchmark_validation.py",
    "src/supportiq/data/retrieval_evaluation.py",
    "src/supportiq/data/retrieval_context.py",
    "src/supportiq/data/hybrid_retrieval.py",
    "src/supportiq/rag_evidence.py",
)


def digest_file(root: Path, path: str) -> str:
    from supportiq.data.release_models import regular_file

    return sha256(regular_file(root, path).read_bytes()).hexdigest()


def verify_promotion(receipt, promotion):
    evaluation = receipt["evaluation"]
    result = receipt["result"]
    reference = promotion["replay"]
    counts = reference["candidate"]["coverage"]
    if (
        promotion["status"] != "promoted_default"
        or promotion["split"] != evaluation["split"]
        or promotion["baseline_config_sha256"] != evaluation["baseline_config_sha256"]
        or reference["candidate_sha256"] != evaluation["retrieval_config_sha256"]
        or reference["benchmark_sha256"] != evaluation["benchmark_sha256"]
        or reference["release_id"] != evaluation["release_id"]
        or promotion["live"]["candidate"]["profile"] != evaluation["retrieval_profile"]
        or reference["candidate"]["budget"] != evaluation["estimated_token_budget"]
        or result["overall"]["formulations"] != reference["formulations_per_arm"]
        or result["overall"]["complete_evidence"]["numerator"] != counts["overall"]
        or result["by_scenario_type"]["multi_document"]["complete_evidence"][
            "numerator"
        ]
        != counts["multi_document"]
        or {
            key: row["complete_evidence"]["numerator"]
            for key, row in result["by_language"].items()
        }
        != counts["languages"]
    ):
        raise ValueError(
            "replay or input identities differ from the accepted promotion"
        )


def build_receipt(root: Path) -> dict:
    from supportiq.data.development_receipt import (
        SCORER_VERSION,
        observe_ranked,
        summarize,
    )
    from supportiq.data.hybrid_baseline import _DEFAULT_ARCHIVES, load_rankings
    from supportiq.data.hybrid_retrieval import fuse
    from supportiq.data.release_models import regular_file
    from supportiq.data.reranker_candidates import branch_ids, saved_depth20
    from supportiq.data.retrieval_evaluation import development_evidence
    from supportiq.evidence_service import (
        CANDIDATE_CONFIG,
        DEFAULT_EVIDENCE_PROFILE,
        read_evidence_profile,
    )

    selected, budget = read_evidence_profile(root, DEFAULT_EVIDENCE_PROFILE)
    inputs = load_rankings(root, _DEFAULT_ARCHIVES)
    dense = inputs.reference["method_results"]["qwen3-0.6b"]
    selected.verify_pins(inputs.reference["evaluation"], dense)
    traces = saved_depth20(root, inputs)
    plans = development_evidence(inputs.partition, inputs.bundle)
    descriptors = [
        (case.scenario_id, language, case.rubric.scenario_type)
        for case in inputs.partition.scenarios
        for language in case.variants.model_dump()
    ]
    expected = {(ident, lang): kind for ident, lang, kind in descriptors}
    if len(expected) != 240:
        raise ValueError("expected 240 distinct development formulations")
    rows = [
        observe_ranked(
            ident,
            language,
            kind,
            fuse(
                trace.lexical.hits,
                trace.dense.hits,
                k=selected.fusion_k,
                limit=selected.candidate_limit,
            ),
            inputs.scope,
            plans.get(ident),
            budget,
        )
        for trace, (ident, language, kind) in zip(traces, descriptors, strict=True)
    ]
    receipt = {
        "schema_version": 1,
        "method": METHOD,
        "kind": "development-evidence-replay",
        "evaluation": {
            "split": "development",
            "benchmark_version": inputs.partition.benchmark_version,
            "benchmark_sha256": inputs.config.benchmark_sha256,
            "scenario_groups": len(inputs.partition.scenarios),
            "scenario_families": len(
                {case.family_id for case in inputs.partition.scenarios}
            ),
            "release_id": selected.release_id,
            "release_manifest_sha256": selected.release_manifest_sha256,
            "index_id": selected.index_id,
            "index_vectors_sha256": selected.index_vectors_sha256,
            "encoder_revision": dense["revision"],
            "retrieval_profile": DEFAULT_EVIDENCE_PROFILE,
            "estimated_token_budget": budget,
            "baseline_config_sha256": digest_file(root, SELECTED_CONFIG),
            "lexical_config_sha256": selected.lexical_config_sha256,
            "retrieval_config_sha256": digest_file(root, CANDIDATE_CONFIG),
            "promotion_receipt_sha256": digest_file(root, PROMOTION),
            "branch_ranking_ids_sha256": result_digest(branch_ids(traces)),
            "scorer_version": SCORER_VERSION,
            "scorer_files_sha256": {
                path: digest_file(root, path) for path in SCORER_FILES
            },
            "ranking_artifact_digests": {
                method: inputs.reference["method_results"][method]["repeatability"][
                    "canonical_query_results_sha256"
                ]
                for method in ("bm25", "qwen3-0.6b")
            },
        },
        "result": summarize(rows, expected),
        "measurement_scope": {
            "retrieval": "verified saved-ranking replay with runtime evidence restrictions",
            "latency_and_operational_failures": None,
            "runtime_generation": None,
            "runtime_generation_reason": "generated answers are disabled",
            "historical_generation_diagnostics": [
                "reports/generation/stage-3-5-1/summary.json",
                "reports/generation/evidence-extraction/summary.json",
                "reports/generation/groq-feasibility/summary.json",
            ],
        },
    }
    verify_promotion(receipt, json.loads(regular_file(root, PROMOTION).read_bytes()))
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("evaluate", "track"))
    parser.add_argument("--verified-replay", type=Path)
    args = parser.parse_args()
    root = Path.cwd()
    if args.action == "evaluate":
        print(json.dumps(build_receipt(root), indent=2))
    else:
        if args.verified_replay is None:
            parser.error(
                "track requires --verified-replay from the CPU evaluation environment"
            )
        payload = (root / RECEIPT).read_bytes()
        if args.verified_replay.read_bytes() != payload:
            raise ValueError("receipt differs from a fresh development replay")
        directory = root / "data/processed/retrieval/mlflow"
        print(
            json.dumps(
                import_cards(directory, {METHOD: json.loads(payload)}), sort_keys=True
            )
        )


if __name__ == "__main__":
    main()
