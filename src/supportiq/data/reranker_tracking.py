"""Import the aggregate reranker arms without changing the selected baseline runs."""

import argparse
import json
from pathlib import Path

from .acquisition_io import safe_path
from .retrieval_context import result_digest
from .retrieval_tracking import REPORT, import_cards

COMPARISON = "reports/retrieval/cloudflare-reranker/comparison.json"
MODEL_PIN = "config/retrieval/bge-reranker-v2-m3.json"
ARMS = ("depth20-rrf", "depth20-rerank", "depth30-rrf", "depth30-rerank")


def reranker_cards(report: dict, baseline: dict, model_pin: dict) -> dict[str, dict]:
    pin = report["pin"]
    evaluation = pin["evaluation"]
    if (
        report["schema_version"] != 1
        or evaluation["split"] != "development"
        or evaluation != baseline["evaluation"]
        or pin["model_pin_sha256"] != result_digest(model_pin)
        or pin["candidate_receipts"]
        != {
            "20": baseline["reproducibility"]["branch_ids_sha256"],
            "30": baseline["trials"]["depth30-full"]["branch_ids_sha256"],
        }
        or set(report["arms"]) != set(ARMS)
    ):
        raise ValueError(
            "reranker experiment differs from the approved development pins"
        )
    controls = {
        "depth20-rrf": baseline["reproducibility"]["query_results_sha256"],
        "depth30-rrf": baseline["trials"]["depth30-full"]["query_results_sha256"],
    }
    if any(
        report["arms"][name].get("query_results_sha256") != digest
        for name, digest in controls.items()
    ):
        raise ValueError(
            "reranker report does not reproduce the committed RRF controls"
        )
    return {
        f"bge-reranker-v2-m3-{name}": {
            "schema_version": 1,
            "kind": "reranker-ablation",
            "evaluation": evaluation,
            "pin": pin,
            "scores_sha256": report["scores_sha256"],
            "result": entry,
        }
        for name, entry in report["arms"].items()
    }


def main() -> None:
    argparse.ArgumentParser(description=__doc__).parse_args()
    root = Path.cwd()
    cards = reranker_cards(
        *(
            json.loads(safe_path(root, path).read_bytes())
            for path in (COMPARISON, REPORT, MODEL_PIN)
        )
    )
    print(
        json.dumps(
            import_cards(safe_path(root, "data/processed/retrieval/mlflow"), cards),
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
