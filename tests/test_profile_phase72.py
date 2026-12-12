import json
import subprocess
import sys
from contextlib import contextmanager
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import Mock

import pytest


@pytest.fixture
def runner(monkeypatch):
    monkeypatch.syspath_prepend("scripts")
    import profile_phase72

    return profile_phase72


def test_worker_guard_reports_exact_threshold_and_deadline(runner):
    guard = runner.MemoryGuard()
    guard.last_sample_at = 10
    floor = runner.RAM_FLOOR_BYTES
    runner.check_worker_guards(guard, None, floor, 10, 11)
    with pytest.raises(runner.TrialStop) as low_ram:
        runner.check_worker_guards(guard, None, floor - 1, 10, 11)
    assert low_ram.value.code == "fast_ram_below_floor"
    assert low_ram.value.details["triggering_ram_bytes"] == floor - 1
    with pytest.raises(runner.TrialStop) as expired:
        runner.check_worker_guards(guard, None, floor, 11, 11)
    assert expired.value.code == "trial_deadline"
    with pytest.raises(runner.TrialStop) as stale:
        runner.check_worker_guards(guard, None, floor, 100, 101)
    assert stale.value.code == "telemetry_stale"


@pytest.mark.parametrize(
    "defect", ["pid_reused", "wrong_parent", "foreign_member", None]
)
def test_process_attribution_requires_creation_time_and_owned_ancestry(
    runner, tmp_path, defect
):
    launcher = tmp_path / "launcher.exe"
    interpreter = tmp_path / "interpreter.exe"
    launcher.touch()
    interpreter.touch()
    worker = runner.WindowsWorker.__new__(runner.WindowsWorker)
    worker.process = SimpleNamespace(pid=17)
    worker.python = launcher
    worker.job = object()
    worker.members = lambda: (17, 19 if defect == "foreign_member" else 18)
    worker.handles = {17: object()}
    child_handle = object()
    worker.open_process = Mock(return_value=child_handle)
    worker.memory_access = 1
    worker.process_api = SimpleNamespace(
        GetProcessTimes=lambda _: {
            "CreationTime": SimpleNamespace(
                isoformat=lambda: "changed" if defect == "pid_reused" else "original"
            )
        }
    )
    worker.job_api = SimpleNamespace(
        IsProcessInJob=lambda handle, job: handle is child_handle and job is worker.job
    )
    worker.get_process = lambda pid: SimpleNamespace(
        exe=lambda: str(launcher if pid == 17 else interpreter),
        ppid=lambda: 20 if defect == "wrong_parent" else 17,
    )
    identity = {"pid": 18, "parent_pid": 17, "created_at": "original"}
    if defect is None:
        worker.attribute(identity)
        assert worker.identity == identity
        worker.open_process.assert_called_once_with(1, False, 18)
    else:
        with pytest.raises(runner.AttributionError):
            worker.attribute(identity)


@pytest.mark.parametrize("after", [2, 3, 1])
def test_process_tree_samples_same_interval_and_rejects_unseen_child(runner, after):
    worker = runner.WindowsWorker.__new__(runner.WindowsWorker)
    worker.identity = {"pid": 18}
    worker.process = SimpleNamespace(pid=17)
    worker.handles = {17: "launcher handle", 18: "interpreter handle"}
    worker.members = lambda: (17, 18)
    worker.process_api = SimpleNamespace(
        GetProcessMemoryInfo=lambda handle: {
            "WorkingSetSize": 10 if handle == "launcher handle" else 80,
            "PagefileUsage": 2 if handle == "launcher handle" else 120,
        }
    )
    worker.accounting = Mock(
        side_effect=[
            {"ActiveProcesses": 2, "TotalProcesses": 2},
            {
                "ActiveProcesses": 1 if after == 1 else 2,
                "TotalProcesses": max(2, after),
            },
        ]
    )
    if after == 3:
        with pytest.raises(
            runner.AttributionError, match="unexpected process creation"
        ):
            worker.sample()
    elif after == 1:
        assert worker.sample() is None
    else:
        assert worker.sample() == {
            "owned_member_count": 2,
            "tree_working_set_bytes": 90,
            "tree_private_commit_bytes": 122,
            "interpreter_working_set_bytes": 80,
        }


def test_short_supported_platform_child_does_not_invalidate_snapshot(runner):
    worker = runner.WindowsWorker.__new__(runner.WindowsWorker)
    worker.process = SimpleNamespace(pid=17)
    worker.identity = {"pid": 18}
    worker.handles = {17: object(), 18: object()}
    worker.members = lambda: (17, 18)
    worker.accounting = lambda: {"ActiveProcesses": 2, "TotalProcesses": 3}
    worker.process_api = SimpleNamespace(
        GetProcessMemoryInfo=lambda _: {
            "WorkingSetSize": 10,
            "PagefileUsage": 20,
        }
    )
    assert worker.sample(lambda: True)["tree_working_set_bytes"] == 20
    with pytest.raises(runner.AttributionError, match="unexpected process creation"):
        worker.sample()


def test_platform_audit_allows_only_exact_system_version_fallback(
    runner, monkeypatch, tmp_path
):
    import phase72_process_tree as process_tree

    def scoped(audit, args):
        audit("subprocess.Popen", args)

    monkeypatch.setattr(process_tree.platform, "_syscmd_ver", scoped)
    monkeypatch.setitem(
        sys.modules,
        "win32api",
        SimpleNamespace(GetSystemDirectory=lambda: str(tmp_path)),
    )
    shell = tmp_path / "cmd.exe"
    shell.touch()
    emit = Mock()
    audit = runner.platform_command_audit(emit)
    args = (str(shell), f'{shell} /c "ver"', None, None)
    with pytest.raises(runner.AttributionError):
        audit("subprocess.Popen", args)
    with pytest.raises(runner.AttributionError):
        scoped(audit, (str(shell), f'{shell} /c "exit & ver"', None, None))
    scoped(audit, args)
    emit.assert_called_once_with("platform_version_helper")
    with pytest.raises(runner.AttributionError):
        scoped(audit, args)


def test_cleanup_requires_zero_active_members_and_closes_handles(runner, monkeypatch):
    import phase72_process_tree as process_tree

    worker = runner.WindowsWorker.__new__(runner.WindowsWorker)
    worker.job = Mock()
    worker.job_api = Mock()
    worker.process = Mock(pid=17)
    worker.handles = {17: Mock(), 18: Mock()}
    worker.assigned = True
    worker.cleanup_confirmed = False
    worker.accounting = lambda: {"ActiveProcesses": 1}
    monkeypatch.setattr(process_tree, "monotonic", Mock(side_effect=[0, 1, 6]))
    with pytest.raises(TimeoutError, match="still owns active processes"):
        worker.close()
    worker.job_api.TerminateJobObject.assert_called_once_with(worker.job, 1)
    worker.job.Close.assert_called_once_with()
    for handle in worker.handles.values():
        handle.Close.assert_called_once_with()
    assert not worker.cleanup_confirmed


def test_worker_flushes_progress_and_keeps_raw_error_out_of_receipt(
    runner, monkeypatch, tmp_path
):
    monkeypatch.setattr(sys, "addaudithook", Mock())
    monkeypatch.setattr(runner, "platform_command_audit", Mock())
    monkeypatch.setattr(runner, "current_identity", lambda _: {"pid": 72})
    progress = tmp_path / "worker-progress.jsonl"
    for name in runner.CHECKPOINTS:
        progress.with_name(f"{name}.ack").touch()

    def fail():
        assert runner.progress_summary(progress)["requests_completed"] == 1
        raise ValueError("private details")

    def exercise(mode, emit):
        assert mode == "cpu"
        emit("startup_ready", device="cpu")
        emit("request_completed", request=1, elapsed_ms=31)
        emit("request_started", request=2)
        runner.record_stage(fail, "synthetic", emit)()

    monkeypatch.setattr(runner, "worker_result", exercise)
    with pytest.raises(ValueError):
        runner.child("cpu", progress, tmp_path / "python")
    with progress.open("ab") as stream:
        stream.write(b'{"event":')  # Interrupted final write.
    summary = runner.progress_summary(progress)
    assert summary["effective_device"] == "cpu"
    assert summary["last_initialization_event"]["event"] == "stage_failed"
    assert summary["last_request_event"]["request"] == 2
    assert summary["worker_failure"]["error_type"] == "ValueError"
    assert summary["requests_completed"] == 1
    assert "private details" not in progress.read_text()


def test_startup_probes_are_restored_before_serial_requests(runner, monkeypatch):
    from supportiq import evidence_service

    def search(*_):
        return SimpleNamespace(status="evidence_found", evidence=[])

    monkeypatch.setattr(evidence_service.EvidenceService, "search", search)
    monkeypatch.setattr(evidence_service.EvidenceService, "__init__", lambda _: None)

    @contextmanager
    def open_service(root, *, compute_mode):
        service = evidence_service.EvidenceService()
        service.compute_device = compute_mode
        service.profile_sha256 = "synthetic"
        service.selected = SimpleNamespace(release_id="release", index_id="index")
        service.search("synthetic warmup", "startup")
        yield service
        assert evidence_service.EvidenceService.search is search

    monkeypatch.setattr(evidence_service, "open_evidence_service", open_service)
    events = []
    result = runner.worker_result(
        "cpu", lambda name, **data: events.append((name, data))
    )
    assert result["device"] == "cpu"
    assert len(result["requests"]) == 1
    stages = [(name, data["stage"]) for name, data in events if "stage" in data]
    assert stages == [
        ("stage_completed", "runtime_imports"),
        ("stage_started", "warmup_search"),
        ("stage_completed", "warmup_search"),
    ]


@pytest.mark.parametrize(
    "cause",
    ["pdh_guard_rejected", "fast_ram_below_floor", "worker_nonzero_exit", "completed"],
)
def test_guarded_reports_primary_exit_reason_and_peaks(
    runner, monkeypatch, tmp_path, cause
):
    from stage43_memory_guard import MemorySample

    output = tmp_path / "receipt"
    identity = {"pid": 18, "parent_pid": 17, "created_at": "synthetic"}

    class FakeWorker:
        def __init__(self, command, **kwargs):
            assert "--worker" in command and kwargs["stdin"] == subprocess.DEVNULL
            launches.append(command)
            self.cleanup_confirmed = False
            self.identity = None
            self.process = SimpleNamespace(pid=17, poll=self.poll, wait=self.wait)
            self.exit_code = None
            self.events = iter(runner.CHECKPOINTS)
            self.progress = output / "worker-progress.jsonl"
            self.stdout = kwargs["stdout"]
            self.publish()

        def poll(self):
            return self.exit_code

        def publish(self):
            event = next(self.events, None)
            if event is None:
                self.stdout.write(
                    json.dumps(
                        {
                            "device": "cpu",
                            "requests": [{"ms": 23}],
                            "interpreter_identity": identity,
                            "peak_interpreter_working_set_bytes": 1152 * 2**20,
                        }
                    ).encode()
                )
                self.exit_code = 0
            else:
                with self.progress.open("a", encoding="utf-8") as stream:
                    stream.write(
                        json.dumps(
                            {"event": event, "identity": identity, "device": "cpu"}
                        )
                        + "\n"
                    )

        def wait(self, timeout):
            if self.exit_code is None:
                if cause == "worker_nonzero_exit":
                    self.exit_code = -1073741819
                else:
                    self.publish()
            return self.exit_code

        def attribute(self, claim):
            self.identity = claim

        def accounting(self):
            return {"TotalProcesses": 2}

        def sample(self, platform_helper_observed):
            return {
                "owned_member_count": 2,
                "interpreter_working_set_bytes": 1024 * 2**20,
                "tree_working_set_bytes": 1028 * 2**20,
                "tree_private_commit_bytes": 1250 * 2**20,
            }

        def close(self):
            if self.exit_code is None:
                self.exit_code = 1
            self.cleanup_confirmed = True

    collector = SimpleNamespace(stdout=object())
    gpu = object()
    low_bytes = runner.RAM_FLOOR_BYTES - 100
    fast_bytes = low_bytes if cause == "fast_ram_below_floor" else 3 * 2**30

    def frames(*_):
        available_gib = 4 if cause == "pdh_guard_rejected" else 5
        yield (
            datetime.now(UTC).isoformat(),
            runner.monotonic(),
            MemorySample(available_gib * 2**30, 6 * 2**30, 12 * 2**30, None, 0),
            None,
        )

    launches = []

    def popen(command, **kwargs):
        assert kwargs["stdin"] == subprocess.DEVNULL
        launches.append(command)
        match len(launches):
            case 1:
                return collector
            case 2:
                kwargs["stdout"].write(b"10\n12\n")
                return gpu
            case _:
                pytest.fail("unexpected monitor launch")

    stopped = []

    def stop_monitor(handle):
        stopped.append(handle)
        if handle is collector and cause == "worker_nonzero_exit":
            raise subprocess.TimeoutExpired("synthetic", 5)

    monkeypatch.setattr(runner, "WindowsWorker", FakeWorker)
    monkeypatch.setattr(runner, "preflight", lambda _: {"status": "passed"})
    monkeypatch.setattr(runner, "read_frames", frames)
    monkeypatch.setattr(runner, "fast_available_ram", lambda: fast_bytes)
    monkeypatch.setattr(
        runner,
        "subprocess",
        SimpleNamespace(
            Popen=popen,
            DEVNULL=subprocess.DEVNULL,
            PIPE=subprocess.PIPE,
            TimeoutExpired=subprocess.TimeoutExpired,
            SubprocessError=subprocess.SubprocessError,
        ),
    )
    monkeypatch.setattr(runner, "stop_monitor", stop_monitor)
    if cause == "completed":
        result = runner.guarded(tmp_path, output, tmp_path / "python", "cpu")
        assert result["requests"] == [{"ms": 23}]
        assert result["peak_interpreter_working_set_mib"] == 1152
        assert result["peak_sampled_tree_working_set_mib"] == 1028
        assert result["peak_sampled_tree_private_commit_mib"] == 1250
        assert result["peak_board_vram_mib"] == 12
    else:
        with pytest.raises(runner.TrialStop) as failure:
            runner.guarded(tmp_path, output, tmp_path / "python", "cpu")
        assert failure.value.code == cause
        assert not (output / "receipt.json").exists()

    report = json.loads((output / "termination.json").read_bytes())
    assert report["reason"] == cause
    if cause == "pdh_guard_rejected":
        assert len(launches) == 1
        assert stopped == [collector]
        assert report["worker_pid"] is None
        assert report["last_pdh_available_gib"] is None
        assert report["collector_fault"]["sample"]["available_bytes"] == 4 * 2**30
        return
    assert report["last_fast_ram_bytes"] == fast_bytes
    assert report["last_pdh_available_gib"] == 5
    assert report["worker_elapsed_s"] >= 0
    assert report["requests_completed"] == int(cause == "completed")
    assert report["worker_tree_cleanup_confirmed"] is True
    assert report["worker_exit_code"] is not None
    assert gpu in stopped and collector in stopped
    if cause == "fast_ram_below_floor":
        assert report["triggering_ram_bytes"] == low_bytes
        assert report["worker_exit_code"] == 1
    if cause == "worker_nonzero_exit":
        assert report["worker_exit_hex"] == "0xC0000005"
        assert report["cleanup_errors"] == [
            {"component": "pdh", "error_type": "TimeoutExpired"}
        ]
