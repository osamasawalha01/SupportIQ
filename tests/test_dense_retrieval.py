import sys
from contextlib import closing
from hashlib import sha1, sha256
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from supportiq.data import dense_assets, dense_baseline, dense_index
from supportiq.data.chunk_models import ChunkRecord
from supportiq.dense_encoder import (
    QWEN_INSTRUCTION,
    TorchEncoder,
    format_input,
    validate_vector,
)


def test_official_pin_has_the_expected_inference_only_files():
    bge = dense_assets.read_spec(Path.cwd(), "bge-m3")
    qwen = dense_assets.read_spec(Path.cwd(), "qwen3-0.6b")
    assert bge.repository == "BAAI/bge-m3" and bge.context_tokens == 8192
    assert (
        qwen.repository == "Qwen/Qwen3-Embedding-0.6B" and qwen.context_tokens == 32768
    )
    with pytest.raises(ValueError, match="aliases"):
        dense_assets.ModelLock(
            schema_version=1, models={"bge-m3": qwen, "qwen3-0.6b": bge}
        )
    with pytest.raises(ValueError, match="inference files"):
        dense_assets.ModelSpec.model_validate({**bge.model_dump(), "files": {}})
    with pytest.raises(ValueError, match="one upstream digest"):
        dense_assets.ArtifactPin(size=4)


def test_asset_verification_rejects_missing_extra_resized_and_modified_files(tmp_path):
    files = {}
    for name in (
        "config.json",
        "model.safetensors",
        "tokenizer.json",
        "tokenizer_config.json",
    ):
        data = name.encode()
        (tmp_path / name).write_bytes(data)
        if name == "config.json":
            digest = sha1(f"blob {len(data)}\0".encode() + data, usedforsecurity=False)
            files[name] = dense_assets.ArtifactPin(
                size=len(data), git_blob=digest.hexdigest()
            )
        else:
            files[name] = dense_assets.ArtifactPin(
                size=len(data), sha256=sha256(data).hexdigest()
            )
    spec = dense_assets.ModelSpec(
        repository="Qwen/Qwen3-Embedding-0.6B",
        revision="a" * 40,
        context_tokens=32768,
        files=files,
    )
    (tmp_path / ".cache").mkdir()
    dense_assets.verify_artifacts(tmp_path, spec)
    surplus = tmp_path / "generation_config.json"
    surplus.touch()
    with pytest.raises(ValueError, match="allowlist"):
        dense_assets.verify_artifacts(tmp_path, spec)
    surplus.unlink()
    artifact = tmp_path / "model.safetensors"
    original = artifact.read_bytes()
    artifact.write_bytes(b"size")
    with pytest.raises(ValueError, match="size mismatch"):
        dense_assets.verify_artifacts(tmp_path, spec)
    artifact.write_bytes(b"!" * len(original))
    with pytest.raises(ValueError, match="digest mismatch"):
        dense_assets.verify_artifacts(tmp_path, spec)
    artifact.unlink()
    with pytest.raises(ValueError, match="allowlist"):
        dense_assets.verify_artifacts(tmp_path, spec)


def _unit(axis):
    return [float(index == axis) for index in range(1024)]


def test_query_instruction_token_boundary_and_unit_vectors():
    query = "ليش DNS مش شغال؟"
    assert format_input("bge-m3", query, query=True) == query
    assert format_input("qwen3-0.6b", query, query=False) == query
    assert (
        format_input("qwen3-0.6b", query, query=True)
        == f"Instruct: {QWEN_INSTRUCTION}\nQuery:{query}"
    )
    encoder = TorchEncoder.__new__(TorchEncoder)
    encoder.context_tokens = 4
    encoder.name = "qwen3-0.6b"

    def tokenize(text, *, truncation, verbose):
        assert not truncation and not verbose
        return {
            "input_ids": ([1, 2, 3, 4, 5] if text.endswith(query) else [1, 2, 3, 4])
        }

    encoder.tokenizer = tokenize
    assert encoder.token_length("valid", query=False) == 4
    with pytest.raises(ValueError, match="5 tokens"):
        encoder.token_length(query, query=True)
    with pytest.raises(ValueError, match="0 tokens"):
        encoder.verify_length(0)
    validate_vector(_unit(0))
    for malformed in ([], [float("nan")] * 1024):
        with pytest.raises(ValueError, match="finite"):
            validate_vector(malformed)
    with pytest.raises(ValueError, match="unit norm"):
        validate_vector([0.0] * 1024)
    assert dense_baseline.distribution([8, 2, 6, 4]) == {
        "count": 4,
        "p50": 4,
        "p95": 8,
        "max": 8,
    }


def test_overlong_embedding_input_stops_before_model_forward():
    encoder = TorchEncoder.__new__(TorchEncoder)
    encoder.context_tokens = 4
    encoder.name = "qwen3-0.6b"
    encoder._model = Mock()
    encoder.tokenizer = Mock(return_value={"input_ids": SimpleNamespace(shape=(1, 5))})

    with pytest.raises(ValueError, match="5 tokens"):
        encoder.encode("DNS DNS", query=True)

    assert encoder.tokenizer.call_args.kwargs["truncation"] is False
    encoder._model.assert_not_called()


@pytest.fixture
def index_identity():
    return dense_index.IndexIdentity(
        schema_version=1,
        release_id="cf-" + "a" * 64,
        release_manifest_sha256="b" * 64,
        model="bge-m3",
        model_pin_sha256="c" * 64,
        encoder_sha256="d" * 64,
        context_tokens=8192,
        query_instruction=None,
        device="cuda",
        cuda_build="12.8",
        backends={"torch": "fixture"},
    )


class SyntheticEncoder:
    def synchronize(self):
        pass

    def encode(self, text, *, query):
        return _unit(int(text))


def _scope(count):
    return {
        f"chunk-{index:03}": ChunkRecord.model_construct(
            chunk_id=f"chunk-{index:03}", text=str(index % 2)
        )
        for index in range(count)
    }


@pytest.mark.parametrize(
    ("failure", "error_type", "message"),
    [
        ("gold", ValueError, "gold passage count"),
        ("scope", ValueError, "every unique verified corpus chunk"),
        ("assets", ValueError, "artifact digest mismatch"),
        ("index", FileNotFoundError, "manifest.json"),
    ],
)
def test_dense_evaluation_stops_before_opening_qdrant_on_invalid_inputs(
    tmp_path, monkeypatch, failure, error_type, message
):
    source_config = Path(dense_baseline._BASE_CONFIG)
    config = dense_baseline.BaselineConfig.model_validate_json(
        source_config.read_bytes()
    )
    config = config.model_copy(update={"chunks": 1, "gold_passages": 1})
    config_path = tmp_path / source_config
    config_path.parent.mkdir(parents=True)
    config_path.write_text(config.model_dump_json(), encoding="utf-8")
    partition = SimpleNamespace(benchmark_version="fixture-v2", scenarios=())
    bundle = SimpleNamespace(
        chunks={"fixture-doc": list(_scope(0 if failure == "scope" else 1).values())},
        manifest=config,
    )
    gold = (
        {} if failure == "gold" else {"fixture": SimpleNamespace(owners={"p": "hit"})}
    )
    spec = dense_assets.read_spec(Path.cwd(), "qwen3-0.6b")
    qdrant_factory = Mock()
    encoder = Mock(device="cpu", context_tokens=32768)
    encoder_factory = Mock(return_value=encoder)
    verify = Mock(
        side_effect=ValueError("artifact digest mismatch")
        if failure == "assets"
        else None
    )
    index_path = tmp_path / "unpublished-index"
    index_path.mkdir()

    monkeypatch.setitem(
        sys.modules, "qdrant_client", SimpleNamespace(QdrantClient=qdrant_factory)
    )
    monkeypatch.setattr(dense_baseline, "load_inputs", lambda *_: (partition, bundle))
    monkeypatch.setattr(dense_baseline, "development_evidence", lambda *_: gold)
    monkeypatch.setattr(dense_baseline, "read_spec", lambda *_: spec)
    monkeypatch.setattr(dense_baseline, "model_directory", lambda *_: tmp_path)
    monkeypatch.setattr(dense_baseline, "verify_artifacts", verify)
    monkeypatch.setattr(dense_baseline, "TorchEncoder", encoder_factory)
    monkeypatch.setattr(dense_baseline, "safe_path", lambda *_: index_path)
    monkeypatch.setattr(dense_baseline, "version", lambda _: "fixture")

    with pytest.raises(error_type, match=message):
        dense_baseline.execute(tmp_path, "qwen3-0.6b", device="cpu", action="evaluate")

    qdrant_factory.assert_not_called()
    if failure == "index":
        assert not list(index_path.iterdir())
    else:
        encoder_factory.assert_not_called()


def test_persistent_index_reopens_and_orders_ties_across_cutoff(
    tmp_path, index_identity
):
    qdrant = pytest.importorskip("qdrant_client")
    scope = _scope(65)
    encoder = SyntheticEncoder()
    target = tmp_path / "first" / index_identity.fingerprint
    manifest = dense_index.build_index(target, index_identity, scope, encoder)
    assert manifest.chunk_count == 65
    with pytest.raises(FileExistsError, match="already exists"):
        dense_index.build_index(target, index_identity, scope, encoder)
    wrong_model = index_identity.model_copy(update={"model": "qwen3-0.6b"})
    assert wrong_model.fingerprint != index_identity.fingerprint
    for _ in range(2):
        with closing(qdrant.QdrantClient(path=str(target / "qdrant"))) as client:
            assert (
                dense_index.verify_index(client, target, index_identity, scope)
                == manifest
            )
            with pytest.raises(ValueError, match="expected identity"):
                dense_index.verify_index(client, target, wrong_model, scope)
            retriever = dense_index.DenseRetriever(
                client, index_identity, scope, encoder
            )
            hits = retriever.search("1", limit=3)
            assert [hit.chunk for hit in hits] == [
                scope[f"chunk-{index:03}"] for index in (1, 3, 5)
            ]
            assert retriever.scores[-1] == (1.0, 1.0, 1.0)
            assert len(retriever.search("0", limit=65)) == 65
            assert retriever.search("   ", limit=3) == ()
            with pytest.raises(ValueError, match="positive"):
                retriever.search("0", limit=0)


def test_interrupted_index_is_not_published(tmp_path, index_identity):
    pytest.importorskip("qdrant_client")
    target = tmp_path / "first" / index_identity.fingerprint

    class InterruptedEncoder(SyntheticEncoder):
        def encode(self, text, *, query):
            raise RuntimeError("synthetic device failure")

    with pytest.raises(RuntimeError, match="synthetic device"):
        dense_index.build_index(target, index_identity, _scope(2), InterruptedEncoder())
    assert not target.exists()
    assert not list(target.parent.iterdir())


def test_index_checksums_the_reopened_cosine_vectors(tmp_path, index_identity):
    qdrant = pytest.importorskip("qdrant_client")
    target = tmp_path / index_identity.fingerprint
    scope = _scope(1)

    class RoundedEncoder(SyntheticEncoder):
        def encode(self, text, *, query):
            return [0.7071, 0.7071] + [0.0] * 1022

    manifest = dense_index.build_index(target, index_identity, scope, RoundedEncoder())
    with closing(qdrant.QdrantClient(path=str(target / "qdrant"))) as client:
        assert (
            dense_index.verify_index(client, target, index_identity, scope) == manifest
        )


def test_index_verification_rejects_bad_vectors_scope_and_incomplete_build(
    tmp_path, index_identity
):
    qdrant = pytest.importorskip("qdrant_client")
    from qdrant_client.models import Distance, PointStruct, VectorParams

    scope = _scope(2)
    target = tmp_path / index_identity.fingerprint
    dense_index.build_index(target, index_identity, scope, SyntheticEncoder())
    name = "chunks"
    with closing(qdrant.QdrantClient(path=str(target / "qdrant"))) as client:
        points, _ = client.scroll(name, with_payload=True)
        first = points[0]
        client.upsert(
            name, [PointStruct(id=first.id, vector=_unit(5), payload=first.payload)]
        )
        with pytest.raises(ValueError, match="checksum"):
            dense_index.verify_index(client, target, index_identity, scope)
        client.upsert(
            name,
            [
                PointStruct(
                    id=first.id, vector=_unit(0), payload={"release_id": "other"}
                )
            ],
        )
        with pytest.raises(ValueError, match="verified release scope"):
            dense_index.verify_index(client, target, index_identity, scope)
        client.delete(name, points_selector=[point.id for point in points])
        with pytest.raises(ValueError, match="complete verified corpus"):
            dense_index.verify_index(client, target, index_identity, scope)
        client.delete_collection(name)
        client.create_collection(
            name, vectors_config=VectorParams(size=2, distance=Distance.COSINE)
        )
        with pytest.raises(ValueError, match="cosine vector format"):
            dense_index.verify_index(client, target, index_identity, scope)


def test_invalid_point_receipts_fail_closed(index_identity):
    qdrant = pytest.importorskip("qdrant_client")
    from qdrant_client.models import Distance, VectorParams

    scope = _scope(1)
    with closing(qdrant.QdrantClient(":memory:")) as client:
        client.create_collection(
            "chunks", vectors_config=VectorParams(size=1024, distance=Distance.COSINE)
        )
        point = SimpleNamespace(
            id=dense_index._point_id(index_identity, "chunk-000"),
            payload={"release_id": index_identity.release_id, "chunk_id": "chunk-000"},
            vector=None,
        )
        client.scroll = lambda *args, **kwargs: ([point], None)
        with pytest.raises(ValueError, match="missing vectors"):
            dense_index.collection_digest(client, index_identity, scope)
        point.vector = _unit(0)
        client.scroll = lambda *args, **kwargs: ([point, point], None)
        with pytest.raises(ValueError, match="duplicate"):
            dense_index.collection_digest(client, index_identity, scope)
