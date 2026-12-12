import sys
from contextlib import contextmanager
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from supportiq.compute_device import CudaUnavailableError, resolve_device
from supportiq.data.dense_index import IndexIdentity
from supportiq.data.hybrid_baseline import _verified_query_identity
from supportiq.evidence_api import create_app


class GpuOutOfMemory(RuntimeError):
    pass


@pytest.mark.parametrize(
    ("mode", "available", "broken", "expected"),
    [
        ("cpu", True, False, "cpu"),
        ("auto", True, False, "cuda"),
        ("auto", False, False, "cpu"),
        ("auto", True, True, "cpu"),
        ("cuda", True, False, "cuda"),
        ("cuda", False, False, None),
        ("cuda", True, True, None),
    ],
)
def test_compute_mode_probes_only_when_requested(
    monkeypatch, mode, available, broken, expected
):
    checks = []

    def is_available():
        checks.append("availability")
        return available

    def kernel(_value, *, device, dtype):
        assert device == "cuda" and dtype == "FP16"
        checks.append("kernel")
        if broken:
            raise RuntimeError("private driver detail")
        return SimpleNamespace(add_=lambda _value: None)

    monkeypatch.setitem(
        sys.modules,
        "torch",
        SimpleNamespace(
            cuda=SimpleNamespace(
                is_available=is_available, synchronize=lambda: checks.append("sync")
            ),
            ones=kernel,
            float16="FP16",
            OutOfMemoryError=GpuOutOfMemory,
        ),
    )
    if expected is None:
        with pytest.raises(
            CudaUnavailableError, match="restart with --compute-device cpu"
        ):
            resolve_device(mode)
    else:
        assert resolve_device(mode) == expected
    if mode == "cpu":
        assert checks == []
    elif expected == "cuda":
        assert checks == ["availability", "kernel", "sync"]


def test_auto_does_not_hide_gpu_resource_failure(monkeypatch):
    def exhausted(*args, **kwargs):
        raise GpuOutOfMemory

    monkeypatch.setitem(
        sys.modules,
        "torch",
        SimpleNamespace(
            cuda=SimpleNamespace(is_available=lambda: True),
            ones=exhausted,
            float16="FP16",
            OutOfMemoryError=GpuOutOfMemory,
        ),
    )
    with pytest.raises(GpuOutOfMemory):
        resolve_device("auto")


@pytest.fixture
def index_identity():
    return IndexIdentity(
        schema_version=1,
        release_id="cf-" + "1" * 64,
        release_manifest_sha256="2" * 64,
        model="qwen3-0.6b",
        model_pin_sha256="3" * 64,
        encoder_sha256="4" * 64,
        device="cuda",
        cuda_build="12.8",
        context_tokens=32768,
        query_instruction="pinned",
        backends={"torch": "2.10.0+cu128", "transformers": "4.57.6"},
    )


def test_cpu_queries_reuse_the_exact_cuda_index(index_identity):
    cpu = index_identity.model_copy(
        update={
            "device": "cpu",
            "cuda_build": None,
            "backends": {**index_identity.backends, "torch": "2.10.0+cpu"},
        }
    )
    assert (
        _verified_query_identity(cpu, index_identity, index_identity.fingerprint)
        is index_identity
    )
    assert (
        _verified_query_identity(
            index_identity, index_identity, index_identity.fingerprint
        )
        is index_identity
    )


@pytest.mark.parametrize(
    "change",
    [
        {"model": "bge-m3"},
        {"query_instruction": "changed"},
        {"model_pin_sha256": "5" * 64},
        {"encoder_sha256": "5" * 64},
        {"context_tokens": 1024},
        {"release_manifest_sha256": "5" * 64},
        {"backends": {"torch": "2.11.0+cpu", "transformers": "4.57.6"}},
    ],
)
def test_cpu_alternate_encoder_or_build_cannot_reuse_index(index_identity, change):
    cpu = index_identity.model_copy(
        update={"device": "cpu", "cuda_build": None, **change}
    )
    with pytest.raises(ValueError, match="committed index identity"):
        _verified_query_identity(cpu, index_identity, index_identity.fingerprint)


def test_cpu_cannot_replace_the_trusted_index_fingerprint(index_identity):
    cpu = index_identity.model_copy(update={"device": "cpu", "cuda_build": None})
    with pytest.raises(ValueError, match="committed index identity"):
        _verified_query_identity(cpu, index_identity, "5" * 64)


def test_readiness_reports_device_or_sanitized_startup_failure():
    @contextmanager
    def cpu():
        yield SimpleNamespace(
            compute_device="cpu", selected=SimpleNamespace(release_id="test-release")
        )

    @contextmanager
    def unavailable():
        raise CudaUnavailableError("private driver detail")
        yield

    with TestClient(create_app(cpu), base_url="http://localhost") as client:
        assert client.get("/health/ready").json()["compute_device"] == "cpu"
    with TestClient(create_app(unavailable), base_url="http://localhost") as client:
        reply = client.get("/health/ready")
        assert reply.status_code == 503
        assert reply.json()["problem"] == "cuda_unavailable"
        assert "private driver detail" not in reply.text
