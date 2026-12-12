"""Guarded one-query Windows memory trial using the pinned public evidence assets."""

import argparse
import json
import os
import subprocess
import sys
from contextlib import ExitStack
from datetime import UTC, datetime
from functools import wraps
from pathlib import Path
from threading import Event, Thread
from time import monotonic, perf_counter, sleep

from phase72_process_tree import (
    AttributionError,
    WindowsWorker,
    current_identity,
    current_peak_working_set,
    platform_command_audit,
)
from stage43_memory_guard import (
    GuardStop,
    MemoryGuard,
    collector_command,
    counters,
    preflight,
    read_frames,
    validate_frame_time,
)
from stage55_trial import (
    QUERIES,
    fast_available_ram,
    offline_socket_event,
    stop_monitor,
)

RAM_FLOOR_BYTES = 2 * 2**30
WORKER_SECONDS = 170
REQUEST_MS = 5000
REPRESENTATIVE_QUERY = QUERIES[0]
CHECKPOINTS = ("worker_started", "startup_ready", "request_completed")


class TrialStop(GuardStop):
    def __init__(self, code: str, message: str, **details):
        super().__init__(message)
        self.code = code
        self.details = details


def utc_now() -> str:
    return datetime.now(UTC).isoformat()


def record_stage(function, stage, emit):
    @wraps(function)
    def measured(*args, **kwargs):
        emit("stage_started", stage=stage)
        try:
            result = function(*args, **kwargs)
        except Exception as error:
            emit("stage_failed", stage=stage, error_type=type(error).__name__)
            raise
        emit("stage_completed", stage=stage)
        return result

    return measured


def worker_result(mode, emit):
    from supportiq import dense_encoder, evidence_service
    from supportiq.data import hybrid_baseline

    emit("stage_completed", stage="runtime_imports")
    stages = (
        (evidence_service, "_verified_profile", "profile_verification"),
        (evidence_service, "read_release", "release_verification"),
        (hybrid_baseline, "verify_artifacts", "model_artifact_verification"),
        (hybrid_baseline, "resolve_device", "device_selection"),
        (dense_encoder.TorchEncoder, "__init__", "torch_tokenizer_and_config"),
        (hybrid_baseline, "verify_index", "vector_index_verification"),
        (hybrid_baseline.BM25, "__init__", "bm25_initialization"),
        (dense_encoder.TorchEncoder, "load", "model_weight_loading"),
        (evidence_service.EvidenceService, "search", "warmup_search"),
    )
    start = perf_counter()
    with ExitStack() as lifetime:
        with ExitStack() as instrumentation:
            for owner, name, stage in stages:
                original = getattr(owner, name)
                instrumentation.callback(setattr, owner, name, original)
                setattr(owner, name, record_stage(original, stage, emit))
            service = lifetime.enter_context(
                evidence_service.open_evidence_service(Path.cwd(), compute_mode=mode)
            )
        startup = perf_counter() - start
        emit("startup_ready", device=service.compute_device, startup_s=startup)
        samples = []
        emit("request_started", request=1)
        start = perf_counter()
        result = service.search(REPRESENTATIVE_QUERY, "probe-0")
        elapsed = 1000 * (perf_counter() - start)
        if elapsed > REQUEST_MS or result.status != "evidence_found":
            reason = (
                "request_deadline" if elapsed > REQUEST_MS else "no_verified_evidence"
            )
            emit("request_rejected", request=1, elapsed_ms=elapsed, reason=reason)
            raise TrialStop(reason, "representative retrieval acceptance check failed")
        emit("request_completed", request=1, elapsed_ms=elapsed)
        samples.append(
            {"ms": elapsed, "chunks": [item.chunk_id for item in result.evidence]}
        )
        return {
            "device": service.compute_device,
            "startup_s": startup,
            "release_id": service.selected.release_id,
            "index_id": service.selected.index_id,
            "profile_sha256": service.profile_sha256,
            "requests": samples,
        }


def child(mode: str, progress: Path, python: Path) -> None:
    started = monotonic()
    with progress.open("x", encoding="utf-8", buffering=1) as stream:

        def emit(event, **fields):
            tick = monotonic()
            stream.write(
                json.dumps(
                    {
                        "at_utc": utc_now(),
                        "monotonic_s": tick,
                        "elapsed_s": tick - started,
                        "event": event,
                        **fields,
                    }
                )
                + "\n"
            )
            if event in CHECKPOINTS:
                while not progress.with_name(f"{event}.ack").is_file():
                    if monotonic() - started >= WORKER_SECONDS:
                        raise TrialStop(
                            "checkpoint_timeout", "no memory checkpoint acknowledgement"
                        )
                    sleep(0.02)

        sys.addaudithook(offline_socket_event)
        try:
            sys.addaudithook(platform_command_audit(emit))
            identity = current_identity(python)
            emit("worker_started", identity=identity)
            emit("stage_started", stage="runtime_imports")
            result = worker_result(mode, emit)
            result["interpreter_identity"] = identity
            result["peak_interpreter_working_set_bytes"] = current_peak_working_set()
            print(json.dumps(result), flush=True)
        except Exception as error:
            reason = error.code if isinstance(error, TrialStop) else "worker_exception"
            emit("worker_failed", reason=reason, error_type=type(error).__name__)
            raise
        emit("worker_completed")


def progress_summary(path: Path) -> dict:
    summary = {"requests_completed": 0, "requests_expected": 1}
    if not path.exists():
        return summary
    with path.open("rb") as stream:
        for line in stream:
            if not line.endswith(b"\n"):
                break  # A worker killed during a write may leave a partial final line.
            event = json.loads(line)
            summary["last_worker_event"] = event
            if event["event"].startswith("stage_"):
                summary["last_initialization_event"] = event
            if event["event"] == "startup_ready":
                summary["effective_device"] = event["device"]
            if event["event"] == "request_completed":
                summary["requests_completed"] += 1
            if event["event"].startswith("request_"):
                summary["last_request_event"] = event
            if event["event"] == "worker_failed":
                summary["worker_failure"] = event
            if event["event"] == "platform_version_helper":
                summary["platform_helper_observed"] = True
    return summary


def check_worker_guards(guard, fault, fast_bytes, now, deadline):
    if fault is not None:
        raise TrialStop(fault["code"], fault["message"], collector_fault=fault)
    try:
        guard.check_freshness(now)
    except GuardStop as error:
        raise TrialStop(
            "telemetry_stale", str(error), last_pdh_tick=guard.last_sample_at
        ) from error
    if fast_bytes < RAM_FLOOR_BYTES:
        raise TrialStop(
            "fast_ram_below_floor",
            "available RAM below runtime floor",
            triggering_ram_bytes=fast_bytes,
            triggering_ram_gib=fast_bytes / 2**30,
        )
    if now >= deadline:
        raise TrialStop("trial_deadline", "worker exceeded its 170-second deadline")


def guarded(workspace: Path, output: Path, python: Path, mode: str) -> dict:
    output.mkdir()
    volume = str(workspace.anchor).rstrip("\\/")
    columns = counters([volume])
    guard = MemoryGuard()
    fresh = Event()
    resources = []
    faults = []
    counter_issues = []

    def sampling(stream):
        frame = None
        try:
            for at, tick, sample, _ in read_frames(
                stream, columns, counter_issues.append
            ):
                frame = {
                    "at_utc": at,
                    "available_bytes": sample.available_bytes,
                    "available_gib": sample.available_gib,
                    "committed_bytes": sample.committed_bytes,
                    "commit_limit_bytes": sample.commit_limit_bytes,
                    "pages_out_s": sample.pages_out_s,
                }
                validate_frame_time(at, tick, monotonic(), datetime.now(UTC))
                guard.observe(tick, sample, preflight=not fresh.is_set())
                resources.append(sample.available_gib)
                fresh.set()
                frame = None
        except Exception as error:
            faults.append(
                {
                    "code": "pdh_guard_rejected"
                    if frame is not None
                    else "pdh_collection_failed",
                    "message": str(error)
                    if isinstance(error, GuardStop)
                    else type(error).__name__,
                    "sample": frame,
                }
            )
            fresh.set()

    env = {
        key: value
        for key, value in os.environ.items()
        if key not in {"GROQ_API_KEY", "HF_TOKEN"}
    }
    env.update(
        HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1"
    )
    worker = process = gpu = reader = collector = worker_start = None
    acknowledged = []
    tree_samples = []
    fast_bytes = None
    worker_samples = []
    termination = {"mode": mode, "reason": "runner_failed"}
    progress = output / "worker-progress.jsonl"
    stage = "preflight"
    try:
        screen = preflight([volume])
        (output / "preflight.json").write_text(json.dumps(screen), encoding="utf-8")
        if screen["status"] != "passed":
            raise TrialStop("preflight_rejected", screen["reason"])
        stage = "collector_startup"
        collector = subprocess.Popen(
            collector_command(columns),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
        )
        reader = Thread(target=sampling, args=(collector.stdout,), daemon=True)
        reader.start()
        if not fresh.wait(8) or not resources or faults:
            if faults:
                fault = faults[0]
                raise TrialStop(fault["code"], fault["message"], collector_fault=fault)
            raise TrialStop("collector_not_ready", "required collector not ready")
        stage = "worker_launch"
        with (
            (output / "worker-out.json").open("xb") as stdout,
            (output / "worker.err").open("xb") as stderr,
            (output / "gpu.csv").open("xb") as gpu_log,
        ):
            gpu = subprocess.Popen(
                [
                    "nvidia-smi",
                    "--query-gpu=memory.used",
                    "--format=csv,noheader,nounits",
                    "-lms",
                    "250",
                ],
                stdin=subprocess.DEVNULL,
                stdout=gpu_log,
                stderr=subprocess.DEVNULL,
            )
            worker_start = monotonic()
            worker = WindowsWorker(
                [
                    str(python),
                    "-B",
                    str(Path(__file__).resolve()),
                    "--worker",
                    mode,
                    str(progress),
                    str(python),
                ],
                cwd=workspace,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=stdout,
                stderr=stderr,
            )
            process = worker.process
            stage = "worker_monitoring"
            deadline = worker_start + WORKER_SECONDS
            while process.poll() is None:
                fast_bytes = fast_available_ram()
                sample = {
                    "monotonic_s": monotonic(),
                    "fast_available_bytes": fast_bytes,
                }
                worker_samples.append(sample)
                check_worker_guards(
                    guard,
                    faults[0] if faults else None,
                    fast_bytes,
                    monotonic(),
                    deadline,
                )
                event = progress_summary(progress).get("last_worker_event", {})
                checkpoint = event.get("event")
                if checkpoint == "worker_started" and worker.identity is None:
                    worker.attribute(event["identity"])
                memory = worker.sample(
                    lambda: progress_summary(progress).get(
                        "platform_helper_observed", False
                    )
                )
                if memory is not None:
                    sample.update(memory)
                    tree_samples.append(sample)
                    if checkpoint in CHECKPOINTS and checkpoint not in acknowledged:
                        if checkpoint != CHECKPOINTS[len(acknowledged)]:
                            raise AttributionError(
                                "worker memory checkpoints arrived out of order"
                            )
                        progress.with_name(f"{checkpoint}.ack").touch(exist_ok=False)
                        acknowledged.append(checkpoint)
                try:
                    process.wait(timeout=0.2)
                except subprocess.TimeoutExpired:
                    pass
        if faults:
            fault = faults[0]
            raise TrialStop(fault["code"], fault["message"], collector_fault=fault)
        if process.wait(timeout=5) != 0:
            raise TrialStop(
                "worker_nonzero_exit", "retrieval worker exited unsuccessfully"
            )
        stage = "result_validation"
        result = json.loads((output / "worker-out.json").read_bytes())
        total_processes = worker.accounting()["TotalProcesses"]
        helper_count = int(
            progress_summary(progress).get("platform_helper_observed", False)
        )
        if (
            tuple(acknowledged) != CHECKPOINTS
            or total_processes != 2 + helper_count
            or result["interpreter_identity"] != worker.identity
        ):
            raise AttributionError(
                "the job did not account for the launcher and interpreter across the trial"
            )
        peak = result["peak_interpreter_working_set_bytes"]
        if (
            len(result["requests"]) != 1
            or result["device"] != mode
            or peak < max(row["interpreter_working_set_bytes"] for row in tree_samples)
            or peak <= 0
        ):
            raise TrialStop(
                "incomplete_measurement", "missing or inconsistent worker measurements"
            )
        stage = "board_measurement"
        stop_monitor(gpu)
        gpu = None
        board = [
            int(value)
            for value in (output / "gpu.csv").read_text().splitlines()
            if value.strip()
        ]
        if not board:
            raise TrialStop("incomplete_measurement", "missing board measurements")
        result.update(
            trial="memory_only",
            launcher_pid=process.pid,
            total_owned_processes=total_processes,
            audited_platform_helpers=helper_count,
            platform_helper_sample_count=sum(
                row["owned_member_count"] == 3 for row in tree_samples
            ),
            memory_checkpoints=acknowledged,
            tree_sample_count=len(tree_samples),
            max_tree_sample_gap_s=max(
                current["monotonic_s"] - previous["monotonic_s"]
                for previous, current in zip(tree_samples, tree_samples[1:])
            ),
            minimum_available_gib=min(resources),
            peak_interpreter_working_set_mib=peak / 2**20,
            peak_sampled_tree_working_set_mib=max(
                row["tree_working_set_bytes"] for row in tree_samples
            )
            / 2**20,
            peak_sampled_tree_private_commit_mib=max(
                row["tree_private_commit_bytes"] for row in tree_samples
            )
            / 2**20,
            peak_board_vram_mib=max(board),
            board_first_sample_mib=board[0],
        )
        termination["reason"] = "completed"
    except TrialStop as error:
        termination.update(reason=error.code, message=str(error), **error.details)
        raise
    except AttributionError as error:
        termination.update(reason="process_attribution_failed", message=str(error))
        raise
    except BaseException as error:
        termination.update(error_type=type(error).__name__)
        raise
    finally:
        stopped = monotonic()
        termination.update(
            at_utc=utc_now(),
            stage=stage,
            worker_elapsed_s=None if worker_start is None else stopped - worker_start,
            last_fast_ram_bytes=fast_bytes,
            last_pdh_available_gib=resources[-1] if resources else None,
            memory_checkpoints=acknowledged,
            tree_sample_count=len(tree_samples),
        )
        cleanup_errors = []
        for name, handle, cleanup in (
            ("worker_tree", worker, WindowsWorker.close),
            ("pdh", collector, stop_monitor),
            ("gpu", gpu, stop_monitor),
        ):
            if handle is not None:
                try:
                    cleanup(handle)
                except Exception as error:
                    cleanup_errors.append(
                        {"component": name, "error_type": type(error).__name__}
                    )
        if reader is not None and reader.ident is not None:
            reader.join(5)
            if reader.is_alive():
                cleanup_errors.append(
                    {"component": "pdh_reader", "error_type": "join_timeout"}
                )
        exit_code = process.poll() if process is not None else None
        termination.update(
            worker_pid=None if process is None else process.pid,
            worker_exit_code=exit_code,
            worker_exit_hex=None
            if exit_code is None
            else f"0x{exit_code & 0xFFFFFFFF:08X}",
            cleanup_errors=cleanup_errors,
            worker_tree_cleanup_confirmed=worker.cleanup_confirmed
            if worker is not None
            else None,
        )
        try:
            termination.update(progress_summary(progress))
        except (OSError, ValueError, KeyError) as error:
            termination["progress_error_type"] = type(error).__name__
        if cleanup_errors and termination["reason"] == "completed":
            termination["reason"] = "cleanup_unconfirmed"
        (output / "termination.json").write_text(
            json.dumps(termination, indent=2), encoding="utf-8"
        )
        (output / "guard.json").write_text(
            json.dumps(
                {
                    "available_gib": resources,
                    "faults": [fault["message"] for fault in faults],
                    "collector_faults": faults,
                    "counter_issues": counter_issues,
                    "worker_samples": worker_samples,
                }
            ),
            encoding="utf-8",
        )
    if cleanup_errors:
        raise TrialStop(
            "cleanup_unconfirmed", "trial process or collector cleanup unconfirmed"
        )
    result["worker_tree_cleanup_confirmed"] = worker.cleanup_confirmed
    (output / "receipt.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


if __name__ == "__main__":
    if len(sys.argv) == 5 and sys.argv[1] == "--worker":
        child(sys.argv[2], Path(sys.argv[3]), Path(sys.argv[4]))
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("workspace", type=Path)
        parser.add_argument("output", type=Path)
        parser.add_argument("python", type=Path)
        parser.add_argument("mode", choices=("cpu", "cuda"))
        parser.add_argument("--memory-only", action="store_true", required=True)
        args = parser.parse_args()
        if sys.platform != "win32":
            parser.error("the memory trial requires Windows Job Objects")
        report = guarded(
            args.workspace.resolve(),
            args.output.resolve(),
            args.python.resolve(),
            args.mode,
        )
        print(
            json.dumps(
                {
                    key: report[key]
                    for key in (
                        "device",
                        "startup_s",
                        "minimum_available_gib",
                        "peak_interpreter_working_set_mib",
                        "peak_sampled_tree_working_set_mib",
                        "peak_sampled_tree_private_commit_mib",
                        "peak_board_vram_mib",
                        "worker_tree_cleanup_confirmed",
                    )
                }
            )
        )
