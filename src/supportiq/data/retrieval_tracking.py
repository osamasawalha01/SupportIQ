"""Import aggregate development retrieval evidence into local MLflow."""

import argparse
import json
import math
import os
from contextlib import contextmanager
from pathlib import Path
from time import time_ns

from .acquisition_io import safe_path
from .retrieval_context import SELECTED_CONFIG, SelectedRetrieval, result_digest

REPORT = "reports/retrieval/cloudflare-selection/comparison.json"
EXPERIMENT = "supportiq-cloudflare-development-retrieval"
BASELINES = ("bm25", "bge-m3", "qwen3-0.6b", "bm25+bge-m3", "bm25+qwen3-0.6b")
SOURCE = "reports/retrieval/cloudflare-hybrid/summary.json"
DENSE_SOURCE = "reports/retrieval/cloudflare-dense/summary.json"


@contextmanager
def _writer(directory: Path):
    lock = safe_path(directory, ".writer.lock")
    with lock.open("xb"):
        pass
    try:
        yield
    finally:
        lock.unlink()


def run_cards(report: dict, reference: dict, dense_reference: dict) -> dict[str, dict]:
    """Reject a changed baseline, non-development records, and unknown trials."""
    evaluation = report["evaluation"]
    if (
        report["schema_version"] != 1
        or evaluation["split"] != "development"
        or evaluation != reference["evaluation"]
        or evaluation != dense_reference["evaluation"]
        or report["source_summary_sha256"] != result_digest(reference)
        or report["dense_summary_sha256"] != result_digest(dense_reference)
    ):
        raise ValueError("tracking report differs from the pinned development evidence")
    baseline = report["baselines"]
    if set(baseline) != set(BASELINES):
        raise ValueError(
            "tracking requires all five committed retrieval configurations"
        )
    for name, entry in baseline.items():
        if entry["committed"] != reference["method_results"][name]:
            raise ValueError(f"historical retrieval metrics changed: {name}")
        if entry["rank_receipt"] != dense_reference["method_results"].get(name, {}).get(
            "repeatability"
        ):
            raise ValueError(f"historical ranking receipt changed: {name}")
    trials = report["trials"]
    if not {"distinct-sections", "depth30-probe"}.issubset(trials) or (
        set(trials) - {"distinct-sections", "depth30-probe", "depth30-full"}
    ):
        raise ValueError("tracking report has missing or unknown selection experiments")
    selection = SelectedRetrieval.model_validate(report["selection"])
    winner = dense_reference["method_results"]["qwen3-0.6b"]
    selection.verify_pins(evaluation, winner)
    return {
        name: {
            "schema_version": 1,
            "method": name,
            "evaluation": evaluation,
            "kind": kind,
            "result": entry,
        }
        for entries, kind in ((baseline, "baseline"), (trials, "selection-trial"))
        for name, entry in entries.items()
    }


def numeric_metrics(values: dict, prefix: str = "") -> dict[str, float]:
    """Log scalar metrics and keep the full aggregate card as the JSON artifact."""
    metrics = {}
    for key, value in values.items():
        name = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict):
            metrics.update(numeric_metrics(value, name))
        elif type(value) in (float, int):
            scalar = float(value)
            if not math.isfinite(scalar):
                raise ValueError(f"non-finite metric: {name}")
            metrics[name] = scalar
        elif isinstance(value, list) and all(
            type(item) in (int, float) for item in value
        ):
            metrics.update(
                numeric_metrics({str(i): item for i, item in enumerate(value)}, name)
            )
    return metrics


def _matches(client, run, params: dict, metrics: dict, card: dict) -> bool:
    if any(run.data.params.get(key) != value for key, value in params.items()):
        return False
    if run.data.metrics != metrics:
        return False
    artifact = Path(client.download_artifacts(run.info.run_id, "aggregate.json"))
    return json.loads(artifact.read_bytes()) == card


def import_cards(directory: Path, cards: dict[str, dict]) -> dict[str, int]:
    # Explicit local URIs and disabled telemetry isolate this client from
    # external services, including an inherited MLFLOW_TRACKING_URI.
    os.environ["MLFLOW_DISABLE_TELEMETRY"] = "true"
    os.environ["MLFLOW_DISABLE_AGENT_HINT"] = "1"
    from mlflow.entities import Metric, Param, ViewType
    from mlflow.tracking import MlflowClient

    artifacts = safe_path(directory, "artifacts")
    artifacts.mkdir(exist_ok=True)
    artifact_uri = artifacts.as_uri()
    sqlite_path = safe_path(directory, "tracking.sqlite").as_posix()
    if "?" in sqlite_path:
        raise ValueError("SQLite tracking path cannot contain a query delimiter")
    uri = "sqlite:///" + sqlite_path
    imported = verified = 0
    with _writer(directory):
        client = MlflowClient(tracking_uri=uri)
        experiment = client.get_experiment_by_name(EXPERIMENT)
        if experiment is None:
            experiment_id = client.create_experiment(
                EXPERIMENT, artifact_location=artifact_uri
            )
        else:
            if (
                experiment.artifact_location != artifact_uri
                or experiment.lifecycle_stage != "active"
            ):
                raise ValueError(
                    "tracking experiment does not use the expected local artifact store"
                )
            experiment_id = experiment.experiment_id
        for method, card in cards.items():
            key = result_digest(card)
            matches = client.search_runs(
                [experiment_id],
                f"tags.supportiq_digest = '{key}'",
                run_view_type=ViewType.ALL,
            )
            if len(matches) > 1:
                raise ValueError(f"duplicate tracking identity: {method}")
            run = (
                matches[0]
                if matches
                else client.create_run(
                    experiment_id, run_name=method, tags={"supportiq_digest": key}
                )
            )
            if run.info.lifecycle_stage != "active":
                raise ValueError(f"tracking record has been deleted: {method}")
            run_id = run.info.run_id
            if run.info.artifact_uri != f"{artifact_uri}/{run_id}/artifacts":
                raise ValueError(
                    "tracking run does not use the expected local artifact location"
                )
            params = {
                "method": method,
                "kind": card["kind"],
                "split": "development",
                "benchmark_sha256": card["evaluation"]["benchmark_sha256"],
                "release_id": card["evaluation"]["release_id"],
            }
            metrics = numeric_metrics(card["result"])
            if run.info.status == "FINISHED":
                if not _matches(client, run, params, metrics, card):
                    raise ValueError(f"completed tracking record differs: {method}")
                verified += 1
                continue
            # A prior interrupted import resumes this exact run. Log the same
            # metric step and timestamp on retry to keep history idempotent.
            timestamp = run.info.start_time or time_ns() // 1_000_000
            client.log_batch(
                run_id,
                params=[Param(name, value) for name, value in params.items()],
                metrics=[
                    Metric(name, value, timestamp, 0) for name, value in metrics.items()
                ],
            )
            client.log_dict(run_id, card, "aggregate.json")
            if not _matches(client, client.get_run(run_id), params, metrics, card):
                raise ValueError(f"tracking read-back differs: {method}")
            client.set_terminated(run_id)
            imported += 1
    return {"imported": imported, "verified_existing": verified}


def main() -> None:
    argparse.ArgumentParser(description=__doc__).parse_args()
    root = Path.cwd()
    report, reference, dense_reference = (
        json.loads(safe_path(root, name).read_bytes())
        for name in (REPORT, SOURCE, DENSE_SOURCE)
    )
    cards = run_cards(report, reference, dense_reference)
    selection = SelectedRetrieval.model_validate_json(
        safe_path(root, SELECTED_CONFIG).read_bytes()
    )
    if selection.model_dump(mode="json") != report["selection"]:
        raise ValueError("selected configuration differs from the comparison report")
    directory = safe_path(root, "data/processed/retrieval/mlflow")
    directory.mkdir(parents=True, exist_ok=True)
    print(json.dumps(import_cards(directory, cards), sort_keys=True))


if __name__ == "__main__":
    main()
