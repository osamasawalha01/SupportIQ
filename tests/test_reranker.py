import json
import sys
from contextlib import nullcontext
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from supportiq.data import (
    reranker,
    reranker_candidates,
    reranker_tracking,
    retrieval_tracking,
)
from supportiq.data.chunk_models import ChunkRecord, EvidencePolicy
from supportiq.data.hybrid_evaluation import SavedRanking
from supportiq.data.reranker import (
    FILES,
    MODEL_PIN,
    RerankerSpec,
    TorchReranker,
    rank_passages,
)
from supportiq.data.reranker_candidates import (
    branch_ids,
    candidate_pin,
    pools,
    read_candidates,
    saved_depth20,
)
from supportiq.data.reranker_tracking import ARMS, reranker_cards
from supportiq.data.retrieval_context import result_digest
from supportiq.data.retrieval_tracking import REPORT
from supportiq.retrieval import SearchHit


def hit(ident):
    return SearchHit(
        ChunkRecord.model_construct(
            chunk_id=ident,
            text=f"Passage {ident}",
            evidence=EvidencePolicy(
                exclusions_reviewed=False,
                restrictions=(),
                requires_additional_evidence=True,
            ),
        ),
        0.0,
    )


def test_ranking_reuses_exact_chunks_and_uses_rrf_for_ties():
    a, b, c = (hit(ident) for ident in "abc")
    ranked = rank_passages((a, b, c), {"a": -4, "b": 2, "c": 2}, limit=2)
    assert [row.chunk.chunk_id for row in ranked] == ["b", "c"]
    assert ranked[0].chunk is b.chunk
    assert ranked[0].chunk.evidence.requires_additional_evidence
    assert rank_passages((), {}, limit=2) == ()


@pytest.mark.parametrize(
    ("order", "scores", "limit", "message"),
    [
        ("a", {"a": 1}, 0, "positive"),
        ("aa", {"a": 1}, 2, "duplicate"),
        ("ab", {"a": 1}, 2, "invalid scores"),
        ("a", {"a": float("nan")}, 2, "invalid scores"),
    ],
)
def test_ranking_refuses_invalid_inputs(order, scores, limit, message):
    with pytest.raises(ValueError, match=message):
        rank_passages(tuple(hit(ident) for ident in order), scores, limit=limit)


def test_pinned_repository_requires_all_inference_files():
    payload = json.loads(Path(MODEL_PIN).read_bytes())
    assert set(RerankerSpec.model_validate(payload).files) == set(payload["files"])
    del payload["files"]["tokenizer.json"]
    with pytest.raises(ValueError, match="inference allowlist"):
        RerankerSpec.model_validate(payload)


def test_pair_encoding_preserves_query_and_disallows_truncation():
    model = object.__new__(TorchReranker)
    model.tokenizer = Mock(
        return_value={"input_ids": [[0, 42, 2]], "attention_mask": [[1, 1, 1]]}
    )
    model.max_tokens = 3
    assert model.encode("original", ()) == []
    assert model.encode("original", (hit("a"),))[0]["input_ids"] == [0, 42, 2]
    model.tokenizer.assert_called_once_with(
        ["original"], ["Passage a"], truncation=False
    )
    model.max_tokens = 2
    with pytest.raises(ValueError, match="exceeds"):
        model.encode("original", (hit("a"),))


@pytest.fixture
def inputs():
    a, b, c = (hit(ident) for ident in "abc")
    reference = json.loads(Path(REPORT).read_bytes())["evaluation"]
    return SimpleNamespace(
        scope={row.chunk.chunk_id: row.chunk for row in (a, b, c)},
        rankings={
            "bm25": (SavedRanking("original", "ok", (a,), None),),
            "qwen3-0.6b": (SavedRanking("original", "ok", (b,), None),),
        },
        rrf=SimpleNamespace(branch_limit=1),
        reference={"evaluation": reference},
    )


def test_verified_candidate_cache_preserves_exact_replay_and_pool_order(
    inputs, monkeypatch
):
    rows = [[["a", "b"], ["b", "c"]]]
    traces = read_candidates(rows, inputs, depth=2, receipt=result_digest(rows))
    assert branch_ids(traces) == rows
    assert [item.chunk.chunk_id for item in pools(traces[0], depth=2, k=60)] == [
        "b",
        "a",
        "c",
    ]
    assert [item.chunk.chunk_id for item in pools(traces[0], depth=1, k=60)] == [
        "a",
        "b",
    ]
    shallow = [[["a"], ["b"]]]
    monkeypatch.setattr(
        reranker_candidates, "candidate_pin", lambda *_: result_digest(shallow)
    )
    assert branch_ids(saved_depth20(Path.cwd(), inputs)) == shallow


def test_candidate_pin_rejects_unrelated_evaluation(inputs):
    root = Path.cwd()
    assert candidate_pin(root, inputs, 20) != candidate_pin(root, inputs, 30)
    inputs.reference["evaluation"] = {"split": "invalid"}
    with pytest.raises(ValueError, match="receipt mismatch"):
        candidate_pin(root, inputs, 30)


@pytest.mark.parametrize(
    ("rows", "matching_digest", "error"),
    [
        ([[["a"], ["b"]]], False, "receipt"),
        ([[["a", "a"], ["b"]]], True, "duplicate"),
        ([[["a", "bad"], ["b"]]], True, "scope"),
        ([[["a", "b", "c"], ["b"]]], True, "duplicate"),
        ([[["c"], ["b"]]], True, "prefix"),
        ([], True, "every development formulation"),
    ],
)
def test_candidate_cache_refuses_corruption(inputs, rows, matching_digest, error):
    receipt = result_digest(rows) if matching_digest else "invalid"
    with pytest.raises(ValueError, match=error):
        read_candidates(rows, inputs, depth=2, receipt=receipt)


def test_ledger_adds_only_arms_from_pinned_development():
    baseline = json.loads(Path(REPORT).read_bytes())
    model = json.loads(Path(MODEL_PIN).read_bytes())
    report = {
        "schema_version": 1,
        "pin": {
            "evaluation": baseline["evaluation"],
            "model_pin_sha256": result_digest(model),
            "candidate_receipts": {
                "20": baseline["reproducibility"]["branch_ids_sha256"],
                "30": baseline["trials"]["depth30-full"]["branch_ids_sha256"],
            },
        },
        "scores_sha256": "a" * 64,
        "arms": {name: {"packed_successes": index} for index, name in enumerate(ARMS)},
    }
    controls = {
        "depth20-rrf": baseline["reproducibility"]["query_results_sha256"],
        "depth30-rrf": baseline["trials"]["depth30-full"]["query_results_sha256"],
    }
    for name, digest in controls.items():
        report["arms"][name]["query_results_sha256"] = digest
    cards = reranker_cards(report, baseline, model)
    assert len(cards) == 4
    assert all(name.startswith("bge-reranker-v2-m3-") for name in cards)
    assert cards["bge-reranker-v2-m3-depth20-rerank"]["result"]["packed_successes"] == 1
    report["arms"]["depth30-rrf"]["query_results_sha256"] = "different"
    with pytest.raises(ValueError, match="committed RRF controls"):
        reranker_cards(report, baseline, model)
    report["pin"]["candidate_receipts"]["30"] = "different"
    with pytest.raises(ValueError, match="development pins"):
        reranker_cards(report, baseline, model)


@pytest.fixture
def verified_model(tmp_path, monkeypatch):
    revision = "a" * 40
    directory = (
        tmp_path / f"data/processed/retrieval/models/bge-reranker-v2-m3/{revision}"
    )
    directory.mkdir(parents=True)
    files = {}
    for filename in FILES:
        data = filename.encode()
        (directory / filename).write_bytes(data)
        files[filename] = {"size": len(data), "sha256": sha256(data).hexdigest()}
    pin = tmp_path / MODEL_PIN
    pin.parent.mkdir(parents=True)
    pin.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "repository": "BAAI/bge-reranker-v2-m3",
                "revision": revision,
                "files": files,
            }
        ),
        encoding="utf-8",
    )
    torch = SimpleNamespace(float16=object(), inference_mode=nullcontext)
    config = SimpleNamespace(
        model_type="xlm-roberta",
        num_labels=1,
        max_position_embeddings=18,
        pad_token_id=1,
    )
    model = Mock(config=config)
    model.eval.return_value = model
    model.to.return_value = model
    weights = Mock(return_value=model)
    tokenizer = Mock(model_max_length=25, padding_side="right")
    token_loader = Mock(return_value=tokenizer)
    monkeypatch.setitem(sys.modules, "torch", torch)
    monkeypatch.setitem(
        sys.modules,
        "transformers",
        SimpleNamespace(
            AutoTokenizer=SimpleNamespace(from_pretrained=token_loader),
            AutoModelForSequenceClassification=SimpleNamespace(from_pretrained=weights),
        ),
    )
    return SimpleNamespace(
        pinned=reranker.model_files(tmp_path),
        config=config,
        model=model,
        weights=weights,
        token_loader=token_loader,
        tokenizer=tokenizer,
        torch=torch,
    )


def test_loads_only_verified_local_artifacts_and_validates_architecture(verified_model):
    f = verified_model
    model = TorchReranker(*f.pinned)
    assert model.max_tokens == 16
    f.weights.assert_called_once_with(
        f.pinned[1],
        torch_dtype=f.torch.float16,
        local_files_only=True,
        trust_remote_code=False,
        use_safetensors=True,
    )
    f.token_loader.assert_called_once_with(
        f.pinned[1], local_files_only=True, trust_remote_code=False
    )
    f.model.to.assert_called_once_with("cuda")
    f.config.num_labels = 2
    with pytest.raises(ValueError, match="architecture"):
        TorchReranker(*f.pinned)


def test_digest_failure_blocks_tokenizer_and_weight_loading(verified_model):
    f = verified_model
    path = f.pinned[1] / "model.safetensors"
    path.write_bytes(b"x" * path.stat().st_size)
    with pytest.raises(ValueError, match="digest mismatch"):
        TorchReranker(*f.pinned)
    f.token_loader.assert_not_called()
    f.weights.assert_not_called()


def test_batches_restore_input_order_and_reject_malformed_logits(verified_model):
    f = verified_model
    model = TorchReranker(*f.pinned)
    padded = f.tokenizer.pad.return_value
    padded.to.return_value = {"input_ids": "fixture"}
    values = f.model.return_value.logits.flatten.return_value.float.return_value.tolist
    values.side_effect = [[2.0, 3.0], [1.0]]
    pairs = [{"input_ids": [1, 2, 3]}, {"input_ids": [2]}, {"input_ids": [3, 4]}]
    assert model.logits(pairs, batch_size=2) == [1.0, 2.0, 3.0]
    assert f.tokenizer.pad.call_args_list[0].args[0] == pairs[1:]
    padded.to.assert_called_with("cuda")
    with pytest.raises(ValueError, match="batch size"):
        model.logits(pairs, batch_size=0)
    f.tokenizer.padding_side = "left"
    with pytest.raises(ValueError, match="right padding"):
        model.logits(pairs, batch_size=2)
    f.tokenizer.padding_side = "right"
    values.side_effect = [[], [float("inf"), 0.0]]
    for _ in range(2):
        with pytest.raises(ValueError, match="invalid batch logits"):
            model.logits(pairs, batch_size=2)


def test_capture_checks_committed_digest_and_propagates_failed_branches(
    inputs, monkeypatch
):
    lexical = Mock(search=Mock(return_value=(SearchHit(inputs.scope["a"], 0.1),)))
    dense = Mock(
        search=Mock(
            return_value=(
                SearchHit(inputs.scope["b"], 0.2),
                SearchHit(inputs.scope["c"], 0.1),
            )
        )
    )
    inputs.rrf.k = 60
    rows = [[["a"], ["b", "c"]]]
    monkeypatch.setattr(
        reranker_candidates, "open_live", lambda *_: nullcontext((lexical, dense, None))
    )
    candidate_pin = Mock(return_value=result_digest(rows))
    monkeypatch.setattr(reranker_candidates, "candidate_pin", candidate_pin)
    assert reranker_candidates.capture_depth30(Path("."), inputs) == rows
    candidate_pin.return_value = "wrong"
    with pytest.raises(ValueError, match="stage receipt"):
        reranker_candidates.capture_depth30(Path("."), inputs)
    dense.search.side_effect = TimeoutError()
    with pytest.raises(TimeoutError, match="branch timed out"):
        reranker_candidates.capture_depth30(Path("."), inputs)


def test_tracking_cli_surfaces_ledger_failure_without_success_message(
    monkeypatch, capsys
):
    importer = Mock(side_effect=OSError("ledger unavailable"))
    monkeypatch.setattr(sys, "argv", ["reranker_tracking"])
    monkeypatch.setattr(reranker_tracking, "import_cards", importer)
    with pytest.raises(OSError, match="ledger unavailable"):
        reranker_tracking.main()
    directory, cards = importer.call_args.args
    assert directory.name == "mlflow"
    assert set(cards) == {f"bge-reranker-v2-m3-{arm}" for arm in ARMS}
    assert not capsys.readouterr().out


@pytest.fixture
def ledger(monkeypatch, tmp_path):
    local = tmp_path / "ledger"
    local.mkdir()
    uri = (local / "artifacts").as_uri()
    client = Mock()
    monkeypatch.setitem(
        sys.modules,
        "mlflow.entities",
        SimpleNamespace(
            Metric=Mock(), Param=Mock(), ViewType=SimpleNamespace(ALL="all")
        ),
    )
    monkeypatch.setitem(
        sys.modules,
        "mlflow.tracking",
        SimpleNamespace(MlflowClient=Mock(return_value=client)),
    )
    client.get_experiment_by_name.return_value = SimpleNamespace(
        artifact_location=uri, lifecycle_stage="active", experiment_id="1"
    )
    card = {
        "kind": "reranker-ablation",
        "evaluation": {"benchmark_sha256": "fixture", "release_id": "release"},
        "result": {"packed": 1},
    }
    method = "bge-reranker-v2-m3-depth20-rerank"
    run = SimpleNamespace(
        info=SimpleNamespace(
            lifecycle_stage="active",
            status="FINISHED",
            run_id="run",
            start_time=1,
            artifact_uri=f"{uri}/run/artifacts",
        ),
        data=SimpleNamespace(
            params={
                "method": method,
                "kind": card["kind"],
                "split": "development",
                **card["evaluation"],
            },
            metrics={"packed": 1.0},
        ),
    )
    client.search_runs.return_value = [run]
    artifact = local / "aggregate.json"
    artifact.write_text(json.dumps(card), encoding="utf-8")
    client.download_artifacts.return_value = str(artifact)
    return SimpleNamespace(
        local=local, client=client, run=run, artifact=artifact, cards={method: card}
    )


def test_finished_tracking_run_rejects_corrupt_readback_without_republishing(ledger):
    assert retrieval_tracking.import_cards(ledger.local, ledger.cards) == {
        "imported": 0,
        "verified_existing": 1,
    }
    ledger.artifact.write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="completed tracking record differs"):
        retrieval_tracking.import_cards(ledger.local, ledger.cards)
    ledger.client.log_batch.assert_not_called()
    ledger.client.set_terminated.assert_not_called()
    assert not (ledger.local / ".writer.lock").exists()


def test_interrupted_tracking_write_leaves_run_unfinished_and_releases_lock(ledger):
    ledger.run.info.status = "RUNNING"
    ledger.client.log_dict.side_effect = OSError("artifact write failed")
    with pytest.raises(OSError, match="artifact write failed"):
        retrieval_tracking.import_cards(ledger.local, ledger.cards)
    ledger.client.log_batch.assert_called_once()
    ledger.client.create_run.assert_not_called()
    ledger.client.set_terminated.assert_not_called()
    assert not (ledger.local / ".writer.lock").exists()
