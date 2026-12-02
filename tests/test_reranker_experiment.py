import json
import sys
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from supportiq.data import reranker_experiment as experiment
from supportiq.data.chunk_models import ChunkRecord
from supportiq.data.hybrid_retrieval import HybridTrace
from supportiq.data.retrieval_context import RetrievalObservation, result_digest
from supportiq.data.retrieval_evaluation import EvidencePlan
from supportiq.retrieval import SearchHit
from supportiq.schemas.benchmark import BenchmarkSplit


def make_trace(left, right):
    def branch(hits):
        return RetrievalObservation(tuple(hits), 0.0, "ok" if hits else "empty")

    return HybridTrace(branch(left), branch(right), 0.0)


@pytest.fixture
def experiment_inputs(monkeypatch):
    scope = {
        key: ChunkRecord.model_construct(chunk_id=key, text=key, estimated_tokens=5)
        for key in ("near", "extra", "required")
    }
    near, extra, required = (SearchHit(c, 0.7) for c in scope.values())
    scenario = SimpleNamespace(
        scenario_id="one",
        variants=SimpleNamespace(model_dump=lambda: {"en": "query", "ar_jo": "empty"}),
        rubric=SimpleNamespace(scenario_type="multi_document"),
        topic="dns",
    )
    inputs = SimpleNamespace(
        partition=SimpleNamespace(
            split=BenchmarkSplit.DEVELOPMENT, scenarios=[scenario]
        ),
        bundle=object(),
        scope=scope,
        config=SimpleNamespace(
            candidate_limit=1, context_budget=2000, depths=(1,), gold_passages=1
        ),
        rrf=SimpleNamespace(k=60),
        reference={"evaluation": {"split": "development"}},
    )
    traces = {
        20: [make_trace((near,), (near, extra)), make_trace((), ())],
        30: [make_trace((near, required), (near, extra, required)), make_trace((), ())],
    }
    rows = experiment.queries(inputs, traces)
    scores = [{"near": 0.0, "extra": 1.0, "required": 2.0}, {}]
    plan = EvidencePlan(
        owners={"fact": ("required",)},
        facts=((("fact",),),),
        complements={},
        binary_qrels=frozenset({"required"}),
    )
    monkeypatch.setattr(experiment, "development_evidence", lambda *_: {"one": plan})
    return SimpleNamespace(inputs=inputs, traces=traces, rows=rows, scores=scores)


def test_four_arm_replay_preserves_controls_and_scores_only_in_scope(experiment_inputs):
    f = experiment_inputs
    assert [item.chunk.chunk_id for item in f.rows[0].at(20)] == ["near", "extra"]
    assert f.rows[1].at(30) == ()
    report = experiment.compare(f.inputs, f.rows, f.traces, f.scores)
    assert list(report) == [
        "depth20-rrf",
        "depth20-rerank",
        "depth30-rrf",
        "depth30-rerank",
    ]
    assert report["depth20-rrf"]["failure_attribution"] == {"candidate_retrieval": 2}
    assert report["depth30-rrf"]["failure_attribution"] == {
        "fusion_cutoff": 1,
        "candidate_retrieval": 1,
    }
    assert report["depth30-rerank"]["failure_attribution"] == {
        "covered": 1,
        "candidate_retrieval": 1,
    }
    assert report["depth30-rerank"]["paired_vs_control"]["multi_document"]["gains"] == 1
    assert result_digest(report) == result_digest(
        experiment.compare(f.inputs, f.rows, f.traces, f.scores)
    )


def test_replay_rejects_different_gold_or_incomplete_scores(experiment_inputs):
    f = experiment_inputs
    with pytest.raises(ValueError, match="exact candidate union"):
        experiment.compare(f.inputs, f.rows, f.traces, [{"near": 5.0}, {}])
    f.inputs.config.gold_passages = 2
    with pytest.raises(ValueError, match="pinned gold mapping"):
        experiment.compare(f.inputs, f.rows, f.traces, f.scores)


@pytest.fixture
def fake_gpu():
    cuda = Mock()
    cuda.max_memory_reserved.return_value = 40
    cuda.max_memory_allocated.return_value = 30
    cuda.get_device_name.return_value = "fixture device"
    model = Mock()
    model.torch.cuda = cuda
    model.torch.float16 = "fp16"
    model.model.parameters.return_value = iter([SimpleNamespace(dtype="fp16")])
    model.max_tokens = 128
    model.encode.side_effect = lambda query, hits: [
        {"input_ids": [len(query), i]} for i, _ in enumerate(hits)
    ]
    model.logits.side_effect = lambda pairs, batch_size: [
        float(pair["input_ids"][1] * (1 if batch_size == 4 else -1)) for pair in pairs
    ]
    return model


def test_gpu_measurements_check_batch_drift_and_fixed_batch_repeatability(
    experiment_inputs, fake_gpu
):
    f = experiment_inputs
    snapshot = experiment.feasibility(fake_gpu, f.rows)
    assert snapshot["fp16_weights"]
    assert snapshot["batches"]["4"]["changed_top20_rankings_vs_batch1"] == 2
    assert snapshot["batches"]["4"]["max_logit_delta_vs_batch1"] == 4
    assert snapshot["batches"]["1"]["query_rerank_ms"]["count"] == 4
    receipt = experiment.score(fake_gpu, f.rows, 4)
    assert receipt["scores_sha256"] == result_digest(receipt["scores"])
    assert receipt["scores"][1] == {}
    assert receipt["repeat"] == {
        "queries": 4,
        "matching_top20": 4,
        "max_logit_delta": 0.0,
    }


def test_measure_rejects_short_or_nonfinite_model_responses(
    experiment_inputs, fake_gpu
):
    hits = experiment_inputs.rows[0].depth30
    fake_gpu.logits.side_effect = None
    fake_gpu.logits.return_value = [0.0]
    with pytest.raises(ValueError, match="shorter"):
        experiment._measure(fake_gpu, "query", hits, 4)
    fake_gpu.logits.return_value = [0.0, 1.0, float("inf")]
    with pytest.raises(ValueError, match="invalid scores"):
        experiment._measure(fake_gpu, "query", hits, 4)


def test_live_profiler_checks_pool_identity_and_reports_parity(
    experiment_inputs, fake_gpu, monkeypatch
):
    f = experiment_inputs
    monkeypatch.setattr(
        experiment, "open_live", lambda *_: nullcontext((None, None, "encoder"))
    )
    monkeypatch.setattr(experiment, "_runtime", lambda encoder: {"backend": encoder})
    search_for_depth = {
        depth: Mock(
            search=Mock(
                side_effect=lambda query, limit, depth=depth: (
                    f.rows[0] if query == "query" else f.rows[1]
                ).at(depth)
            )
        )
        for depth in (20, 30)
    }
    monkeypatch.setattr(
        experiment,
        "HybridRetriever",
        lambda *_, branch_limit, **__: search_for_depth[branch_limit],
    )
    timings = experiment.live(Path("."), f.inputs, fake_gpu, f.rows, 4, f.scores)
    assert timings["runtime"] == {"backend": "encoder"}
    assert timings["depth20"]["warm_rankings_equal_to_cached"] == 8
    assert timings["depth30"]["warm_retrieval_plus_rerank_ms"]["count"] == 8
    search_for_depth[20].search.side_effect = None
    search_for_depth[20].search.return_value = f.rows[0].depth30
    with pytest.raises(ValueError, match="live candidate union differs"):
        experiment.live(Path("."), f.inputs, fake_gpu, f.rows, 4, f.scores)


@pytest.fixture
def cli(experiment_inputs, monkeypatch, tmp_path):
    f = experiment_inputs
    monkeypatch.chdir(tmp_path)

    def write(path, payload):
        destination = tmp_path / path
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(json.dumps(payload), encoding="utf-8")
        return destination

    monkeypatch.setattr(experiment, "load_rankings", lambda *_: f.inputs)
    monkeypatch.setattr(experiment, "candidate_pin", lambda *args: str(args[-1]))
    monkeypatch.setattr(experiment, "saved_depth20", lambda *_: f.traces[20])
    monkeypatch.setattr(experiment, "read_candidates", lambda *_a, **_kw: f.traces[30])
    write(f"{experiment.LOCAL}/{experiment.CANDIDATES}", [])
    model_pin = {"artifact": "fixture"}
    write(experiment.MODEL_PIN, model_pin)
    saved = {
        "pin": {
            "candidate_receipts": {"20": "20", "30": "30"},
            "evaluation": f.inputs.reference["evaluation"],
            "model_pin_sha256": result_digest(model_pin),
        },
        "batch_size": 4,
        "scores": f.scores,
        "scores_sha256": result_digest(f.scores),
    }
    cache = write(f"{experiment.LOCAL}/rerank-scores-v1.json", saved)
    arms = experiment.compare(f.inputs, f.rows, f.traces, f.scores)
    reference = {
        "reproducibility": {
            "query_results_sha256": arms["depth20-rrf"]["query_results_sha256"]
        },
        "trials": {
            "depth30-full": {
                "query_results_sha256": arms["depth30-rrf"]["query_results_sha256"]
            }
        },
    }
    write(experiment.REPORT, reference)

    def run(mode, *extra, name="run.json"):
        monkeypatch.setattr(sys, "argv", ["experiment", mode, "--name", name, *extra])
        experiment.main()
        return tmp_path / experiment.LOCAL / name

    return SimpleNamespace(
        write=write, run=run, cache=cache, saved=saved, reference=reference
    )


def test_replay_cli_is_byte_identical_and_requires_committed_controls(cli):
    first = cli.run("replay", name="one.json")
    second = cli.run("replay", name="two.json")
    assert first.read_bytes() == second.read_bytes()
    cli.reference["trials"]["depth30-full"]["query_results_sha256"] = "incorrect"
    cli.write(experiment.REPORT, cli.reference)
    with pytest.raises(ValueError, match="RRF controls"):
        cli.run("replay")
    assert not first.with_name("run.json").exists()


@pytest.mark.parametrize(
    ("changes", "error"),
    [
        ({"batch_size": True}, "verified development inputs"),
        ({"pin": {}}, "verified development inputs"),
        ({"scores": []}, "verified development inputs"),
        ({"scores": [{}, {}]}, "exact candidate union"),
        ({"scores": [3, {}]}, "exact candidate union"),
        ({"scores_sha256": "incorrect"}, "checksum mismatch"),
    ],
)
def test_cli_rejects_corrupt_score_cache_before_using_gpu(
    cli, monkeypatch, changes, error
):
    cli.write(f"{experiment.LOCAL}/{cli.cache.name}", cli.saved | changes)
    loader = Mock()
    monkeypatch.setattr(experiment, "TorchReranker", loader)
    with pytest.raises(ValueError, match=error):
        cli.run("live", "--batch", "4")
    loader.assert_not_called()
    assert not cli.cache.with_name("run.json").exists()


def test_cli_blocks_unsafe_path_and_batch_mismatch(cli, monkeypatch):
    loader = Mock()
    monkeypatch.setattr(experiment, "TorchReranker", loader)
    with pytest.raises(SystemExit):
        cli.run("live", name="../escape.json")
    with pytest.raises(ValueError, match="batch size differs"):
        cli.run("live")
    loader.assert_not_called()


def test_cli_inference_failure_publishes_no_partial_scores(cli, fake_gpu, monkeypatch):
    fake_gpu.logits.side_effect = RuntimeError("inference failed")
    monkeypatch.setattr(experiment, "model_files", lambda root: ("fixture", root))
    monkeypatch.setattr(experiment, "TorchReranker", lambda *_: fake_gpu)
    with pytest.raises(RuntimeError, match="inference failed"):
        cli.run("score", "--batch", "4")
    assert not cli.cache.with_name("run.json").exists()
