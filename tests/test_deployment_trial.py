import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import pytest


@pytest.fixture
def runner(monkeypatch):
    monkeypatch.syspath_prepend("scripts")
    import stage55_trial

    return stage55_trial


def test_only_loopback_socket_operations_are_allowed(runner, capsys):
    runner.offline_socket_event("socket.connect", (None, ("127.0.0.1", 8000)))
    runner.offline_socket_event("socket.bind", (None, ("::1", 8000)))
    runner.offline_socket_event("socket.getaddrinfo", ("localhost", 8000))
    assert not capsys.readouterr().out
    with pytest.raises(PermissionError, match="non-loopback"):
        runner.offline_socket_event("socket.connect", (None, ("192.0.2.1", 443)))
    with pytest.raises(PermissionError, match="non-loopback"):
        runner.offline_socket_event("socket.getaddrinfo", ("private.example", 443))
    assert capsys.readouterr().out.splitlines() == [runner.EGRESS_MARKER] * 2


def test_disconnected_gate_fails_closed_before_resource_or_worker_start(
    runner, tmp_path, monkeypatch
):
    import stage55_runtime

    monkeypatch.setattr(stage55_runtime, "verify_workspace", lambda *_: None)
    monkeypatch.setattr(
        runner.subprocess,
        "run",
        lambda *_, **__: type("NetworkStatus", (), {"stdout": "2\n"})(),
    )

    def prohibited(*_):
        pytest.fail("active network must block before preflight or service startup")

    monkeypatch.setattr(runner, "preflight", prohibited)
    monkeypatch.setattr(runner, "run", prohibited)
    output = tmp_path / "trial"
    with pytest.raises(runner.GuardStop, match="no active network adapters"):
        runner.trial(tmp_path, "irrelevant", tmp_path, output)
    assert json.loads((output / "acceptance.json").read_bytes())["status"] == "blocked"


def test_service_child_imports_without_the_parent_deployment_tool(runner, tmp_path):
    # Model the candidate without starting Uvicorn or importing CUDA.
    command = """
import sys
from importlib.abc import MetaPathFinder

class CandidateImports(MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname == 'supportiq.deployment':
            raise ModuleNotFoundError(fullname)

sys.meta_path.insert(0, CandidateImports())
import stage55_trial
assert callable(stage55_trial.serve)
assert 'stage55_runtime' not in sys.modules
"""
    result = subprocess.run(
        [sys.executable, "-B", "-c", command],
        cwd=tmp_path,
        env={**os.environ, "PYTHONPATH": str(Path(runner.__file__).resolve().parent)},
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 0, result.stderr


def test_startup_exit_survives_cleanup_failure_in_receipt(
    runner, tmp_path, monkeypatch
):
    import stage55_runtime

    class InlineThread:
        def __init__(self, target, args=(), **_):
            self.target = target
            self.args = args

        def start(self):
            if self.args:
                self.target(*self.args)

        def join(self, timeout):
            pass

    child = Mock()
    child.poll.return_value = 1
    child.wait.return_value = 1
    pdh, gpu = Mock(), Mock()
    pdh.poll.return_value = gpu.poll.return_value = None
    gpu.wait.side_effect = OSError("private diagnostics")
    popen = Mock(side_effect=[pdh, gpu, child])
    monkeypatch.setattr(runner.subprocess, "Popen", popen)
    monkeypatch.setattr(runner, "Thread", InlineThread)
    monkeypatch.setattr(runner, "validate_frame_time", Mock())
    monkeypatch.setattr(runner, "MemoryGuard", Mock())
    monkeypatch.setattr(
        runner,
        "read_frames",
        lambda *_: [("valid", 1, SimpleNamespace(available_bytes=6 * 2**30), {})],
    )
    monkeypatch.setattr(stage55_runtime, "verify_workspace", Mock())
    monkeypatch.setattr(runner, "require_disconnected", Mock())
    monkeypatch.setattr(runner, "preflight", lambda _: {"status": "passed"})
    monkeypatch.setattr(runner, "socket", MagicMock())
    monkeypatch.setattr(
        runner, "read_active", lambda _: SimpleNamespace(active="release")
    )
    monkeypatch.setattr(runner, "read_release", lambda *_: SimpleNamespace(chunks={}))
    monkeypatch.setattr(runner, "request", Mock())
    output = tmp_path / "trial"
    with pytest.raises(
        runner.GuardStop, match=r"exited before readiness \(exit code 1\)"
    ):
        runner.trial(tmp_path, "irrelevant", tmp_path, output)
    receipt = json.loads((output / "acceptance.json").read_bytes())
    assert receipt == {
        "status": "blocked",
        "exit_code": 1,
        "reason": "evidence API exited before readiness (exit code 1)",
        "cleanup_errors": [
            "API shutdown: service exited unsuccessfully",
            "GPU collector shutdown: OSError",
        ],
    }
    runner.request.assert_not_called()
    pdh.terminate.assert_called_once()
    pdh.wait.assert_called_once_with(timeout=5)
    assert popen.call_args.kwargs["stdin"] == subprocess.DEVNULL


def test_readiness_timeout_uses_remaining_deadline(runner, monkeypatch):
    child = Mock()
    child.poll.return_value = None
    monkeypatch.setattr(runner, "monotonic", Mock(side_effect=[169.75, 170]))
    monkeypatch.setattr(runner, "sleep", Mock())
    monkeypatch.setattr(runner, "request", Mock(side_effect=TimeoutError))
    with pytest.raises(runner.GuardStop, match="within 170 seconds"):
        runner.wait_for_readiness(child, "release", 0, Mock())
    runner.request.assert_called_once_with("/health/ready", timeout=0.25)


def test_capacity_requires_explicit_busy_and_reports_completed_latency_separately(
    runner,
):
    assert runner.classify(503, b'{"code":"busy"}', "release", {}) == "busy"
    assert runner.classify(503, b'{"code":"not_ready"}', "release", {}) == "unexpected"
    rows = [("success", 400)] * 30 + [("busy", 5)] * 30
    result = runner.summarize(rows, duration=20)
    assert result["passes"] and result["completion_fraction"] == 0.5
    assert result["attempts_per_second"] == 3 and result["success_per_second"] == 1.5
    assert result["p95_ms"] == {"success": 400, "busy": 5, "unexpected": None}
    assert not runner.summarize(rows[:-1] + [("unexpected", 1)], duration=20)["passes"]
    assert not runner.summarize([("busy", 3)] * 60, duration=20)["passes"]
