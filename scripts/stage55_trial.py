"""Guarded, disconnected Windows evidence release acceptance trial."""

import argparse
import ctypes
import json
import os
import subprocess
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from http.client import HTTPConnection
from ipaddress import ip_address
from math import ceil
from pathlib import Path
from socket import socket
from tempfile import TemporaryDirectory
from threading import Barrier, Event, Thread
from time import monotonic, sleep

from stage43_memory_guard import (
    GuardStop,
    MemoryGuard,
    collector_command,
    counters,
    preflight,
    read_frames,
    validate_frame_time,
)

from supportiq.data.release_store import read_active, read_release
from supportiq.evidence_contracts import EvidenceResult

PORT = 8000
READINESS_SECONDS = 170
QUERIES = (
    "What does Cloudflare Error 522 mean?",
    "ماذا يعني خطأ Cloudflare 524؟",
    "شو يعني Error 521؟",
    "كيف أتحقق من DNS proxy status؟",
)
EGRESS_MARKER = "supportiq_non_loopback_socket_attempt"


def offline_socket_event(event, args) -> None:
    if event in {"socket.bind", "socket.connect", "socket.sendto"}:
        target = args[1]
        host = target[0] if isinstance(target, tuple) else None
    elif event in {
        "socket.getaddrinfo",
        "socket.gethostbyname",
        "socket.gethostbyaddr",
    }:
        host = args[0]
    else:
        return
    if isinstance(host, str):
        if host.casefold() == "localhost":
            return
        try:
            if ip_address(host).is_loopback:
                return
        except ValueError:
            pass
    print(EGRESS_MARKER, flush=True)
    raise PermissionError("non-loopback network access denied during acceptance")


def require_disconnected() -> None:
    result = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            "$ErrorActionPreference='Stop'; "
            "@(Get-NetAdapter | Where-Object Status -eq Up).Count",
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=10,
    )
    if int(result.stdout.strip()) != 0:
        raise GuardStop("disconnected trial requires no active network adapters")


def serve(stop_file: Path) -> None:
    sys.addaudithook(offline_socket_event)
    import uvicorn

    from supportiq.evidence_api import create_app

    server = uvicorn.Server(
        uvicorn.Config(
            create_app(frontend_directory=Path("frontend/dist")),
            host="127.0.0.1",
            port=PORT,
            access_log=False,
            proxy_headers=False,
            workers=1,
            timeout_graceful_shutdown=10,
        )
    )
    done = Event()

    def watch_stop():
        while not done.wait(0.1):
            if stop_file.exists():
                server.should_exit = True
                return

    watcher = Thread(target=watch_stop, daemon=True)
    watcher.start()
    try:
        server.run()
    finally:
        done.set()
        watcher.join(1)


def request(path: str, query: str | None = None, *, timeout: float = 7):
    started = monotonic()
    client = HTTPConnection("127.0.0.1", PORT, timeout=timeout)
    try:
        body = None if query is None else json.dumps({"query": query}).encode()
        client.request(
            "GET" if query is None else "POST",
            path,
            body,
            {"Content-Type": "application/json"},
        )
        response = client.getresponse()
        raw = response.read(256 * 1024 + 1)
        if len(raw) > 256 * 1024:
            raise ValueError("response exceeds acceptance read limit")
        return response.status, raw, (monotonic() - started) * 1000
    finally:
        client.close()


def classify(status: int, raw: bytes, release: str, chunks: dict) -> str:
    if status == 503 and json.loads(raw).get("code") == "busy":
        return "busy"
    if status != 200:
        return "unexpected"
    result = EvidenceResult.model_validate_json(raw)
    if result.release_id != release or result.feedback is not None:
        return "unexpected"
    for item in result.evidence:
        chunk = chunks.get(item.chunk_id)
        if (
            chunk is None
            or chunk.evidence.requires_additional_evidence
            or item.excerpt != chunk.text
            or item.canonical_url != chunk.canonical_url
            or item.source_spans
            != tuple(dict.fromkeys(row.source for row in chunk.source_map))
            or item.attribution != chunk.attribution
            or item.license != chunk.license
        ):
            return "unexpected"
    return "success"


def summarize(rows: list[tuple[str, float]], duration: float) -> dict:
    counts = Counter(outcome for outcome, _ in rows)
    latency = {}
    for outcome in ("success", "busy", "unexpected"):
        values = sorted(ms for label, ms in rows if label == outcome)
        minimum = 30 if outcome == "success" else 1
        latency[outcome] = (
            values[ceil(len(values) * 0.95) - 1] if len(values) >= minimum else None
        )
    return {
        "attempts": len(rows),
        "success": counts["success"],
        "busy": counts["busy"],
        "unexpected": counts["unexpected"],
        "p95_ms": latency,
        "completion_fraction": counts["success"] / len(rows),
        "success_per_second": counts["success"] / duration,
        "attempts_per_second": len(rows) / duration,
        "passes": counts["success"] >= 30
        and counts["success"] >= len(rows) / 2
        and not counts["unexpected"]
        and latency["success"] <= 1000,
    }


def trial(package: Path, digest: str, workspace: Path, output: Path) -> None:
    # The service child runs from the packaged commit, which needs no staging tools.
    from stage55_runtime import REGISTRY, verify_workspace

    output.mkdir()
    report = {"status": "blocked"}
    try:
        verify_workspace(package, digest, workspace)
        require_disconnected()
        volume = workspace.absolute().drive
        screen = preflight([volume])
        (output / "preflight.json").write_text(json.dumps(screen), encoding="utf-8")
        if screen["status"] != "passed":
            raise GuardStop(screen["reason"])
        with socket() as listener:
            listener.bind(("127.0.0.1", PORT))
        release = read_active(workspace / REGISTRY).active
        bundle = read_release(workspace / REGISTRY, release)
        chunks = {
            chunk.chunk_id: chunk for rows in bundle.chunks.values() for chunk in rows
        }
        run(workspace, output, volume, release, chunks, report)
        report["status"] = "passed"
    except (GuardStop, OSError, ValueError, subprocess.SubprocessError) as error:
        report["reason"] = (
            str(error) if isinstance(error, GuardStop) else type(error).__name__
        )
        raise
    finally:
        (output / "acceptance.json").write_text(
            json.dumps(report, indent=2), encoding="utf-8"
        )


def wait_for_readiness(child, release, started, check) -> float:
    while True:
        check()
        exit_code = child.poll()
        if exit_code is not None:
            raise GuardStop(
                f"evidence API exited before readiness (exit code {exit_code})"
            )
        elapsed = monotonic() - started
        if elapsed >= READINESS_SECONDS:
            raise GuardStop("evidence API failed readiness within 170 seconds")
        try:
            status, raw, _ = request(
                "/health/ready", timeout=min(7, READINESS_SECONDS - elapsed)
            )
            if status == 200 and json.loads(raw)["release_id"] == release:
                check()
                elapsed = monotonic() - started
                if elapsed > READINESS_SECONDS:
                    raise GuardStop("evidence readiness exceeded 170 seconds")
                return elapsed
        except OSError:
            pass
        sleep(0.25)


def stop_service(child, stop_file, report):
    stop_file.touch()
    try:
        report["exit_code"] = child.wait(timeout=15)
    except subprocess.TimeoutExpired:
        child.kill()
        report["exit_code"] = child.wait()
        raise GuardStop("service did not shut down gracefully") from None
    if report["exit_code"] != 0:
        raise GuardStop("service exited unsuccessfully")


def stop_monitor(process):
    if process.poll() is None:
        process.terminate()
    process.wait(timeout=5)


def run(workspace, output, volume, release, chunks, report):
    with TemporaryDirectory(dir=output) as directory:
        stop_file = Path(directory).absolute() / "stop"
        stopped = Event()
        fresh = Event()
        guard = MemoryGuard()
        faults = []
        columns = counters([volume])

        def observe(stream, sink):
            try:

                def record(issue):
                    sink.write(json.dumps({"counter_issue": issue}) + "\n")
                    sink.flush()

                for timestamp, tick, sample, extra in read_frames(
                    stream, columns, record
                ):
                    validate_frame_time(timestamp, tick, monotonic(), datetime.now(UTC))
                    guard.observe(tick, sample, preflight=not fresh.is_set())
                    sink.write(
                        json.dumps({"at": timestamp, **vars(sample), **extra}) + "\n"
                    )
                    sink.flush()
                    fresh.set()
            except (GuardStop, ValueError, OSError) as error:
                faults.append(str(error))

        def watchdog():
            while not stopped.wait(0.1):
                if fresh.is_set():
                    try:
                        guard.check_freshness(monotonic())
                        if fast_available_ram() < 2 * 2**30:
                            raise GuardStop("fast physical RAM sample fell below 2 GiB")
                    except GuardStop as error:
                        faults.append(str(error))
                if faults:
                    stop_file.touch()
                    return

        def check():
            if faults:
                raise GuardStop(faults[0])

        env = {
            key: value
            for key, value in os.environ.items()
            if key not in {"GROQ_API_KEY", "PYTHONPATH", "SUPPORTIQ_TELEMETRY_DIR"}
            and not key.upper().endswith("_PROXY")
        }
        env.update(
            PYTHONPATH=str(workspace.absolute() / "src"),
            HF_HUB_OFFLINE="1",
            HF_HUB_DISABLE_TELEMETRY="1",
            TRANSFORMERS_OFFLINE="1",
            LANGSMITH_TRACING="false",
            LANGCHAIN_TRACING_V2="false",
            OLLAMA_NO_CLOUD="1",
            STREAMLIT_BROWSER_GATHER_USAGE_STATS="false",
        )
        with (
            (output / "resources.jsonl").open("x", encoding="utf-8") as resource_log,
            (output / "service.log").open("xb") as service_log,
        ):
            collector = subprocess.Popen(
                collector_command(columns),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
            )
            reader = Thread(
                target=observe, args=(collector.stdout, resource_log), daemon=True
            )
            monitor = Thread(target=watchdog, daemon=True)
            reader.start()
            monitor.start()
            child = None
            gpu = None
            failed = False
            try:
                if not fresh.wait(8):
                    check()
                    raise GuardStop("required synchronized collector did not start")
                check()
                with (output / "gpu.csv").open("xb") as gpu_log:
                    gpu = subprocess.Popen(
                        [
                            "nvidia-smi",
                            "--query-gpu=memory.used,memory.total",
                            "--format=csv,noheader,nounits",
                            "-lms",
                            "500",
                        ],
                        stdin=subprocess.DEVNULL,
                        stdout=gpu_log,
                        stderr=subprocess.DEVNULL,
                    )
                started = monotonic()
                child = subprocess.Popen(
                    [
                        sys.executable,
                        "-B",
                        str(Path(__file__).resolve()),
                        "--serve",
                        str(stop_file),
                    ],
                    cwd=workspace,
                    env=env,
                    stdin=subprocess.DEVNULL,
                    stdout=service_log,
                    stderr=subprocess.STDOUT,
                )
                report["startup_s"] = wait_for_readiness(child, release, started, check)
                require_disconnected()
                found_evidence = False
                for query in QUERIES:
                    check()
                    status, raw, _ = request("/v1/evidence/search", query)
                    if classify(status, raw, release, chunks) != "success":
                        raise GuardStop("offline bilingual evidence smoke failed")
                    found_evidence |= bool(json.loads(raw)["evidence"])
                if not found_evidence:
                    raise GuardStop(
                        "offline smoke returned no eligible evidence for any query"
                    )
                report["disconnected_bilingual_smoke"] = "passed"
                report["two_clients"] = two_clients(release, chunks, check)
                require_disconnected()
                if not report["two_clients"]["passes"]:
                    raise GuardStop("two-client capacity gate failed")
                status, raw, _ = request("/v1/evidence/search", QUERIES[0])
                if classify(status, raw, release, chunks) != "success":
                    raise GuardStop("single-request recovery failed")
                report["recovery"] = "passed"
                check()
            except BaseException:
                failed = True
                raise
            finally:
                cleanup_errors = []

                def cleanup(label, operation, *args):
                    try:
                        operation(*args)
                    except Exception as error:
                        detail = (
                            str(error)
                            if isinstance(error, GuardStop)
                            else type(error).__name__
                        )
                        cleanup_errors.append(f"{label}: {detail}")

                if child is not None:
                    cleanup("API shutdown", stop_service, child, stop_file, report)
                stopped.set()
                if gpu is not None:
                    cleanup("GPU collector shutdown", stop_monitor, gpu)
                cleanup("PDH collector shutdown", stop_monitor, collector)
                cleanup("PDH reader join", reader.join, 5)
                cleanup("watchdog join", monitor.join, 1)
                if cleanup_errors:
                    report["cleanup_errors"] = cleanup_errors
                    if not failed:
                        raise GuardStop(cleanup_errors[0])
    check()
    with socket() as listener:
        listener.bind(("127.0.0.1", PORT))
    gpu_rows = [
        line.split(",")
        for line in (output / "gpu.csv").read_text().splitlines()
        if line.strip()
    ]
    if not gpu_rows:
        raise GuardStop("board VRAM profile is missing")
    report["peak_board_vram_mib"] = max(int(used) for used, _ in gpu_rows)
    if EGRESS_MARKER in (output / "service.log").read_text(
        encoding="utf-8", errors="replace"
    ):
        raise GuardStop("the evidence API attempted a non-loopback network operation")
    report["non_loopback_python_socket_attempts"] = 0


def fast_available_ram() -> int:
    class Status(ctypes.Structure):
        _fields_ = [
            ("size", ctypes.c_uint32),
            ("load", ctypes.c_uint32),
            ("total", ctypes.c_uint64),
            ("available", ctypes.c_uint64),
            ("rest", ctypes.c_uint64 * 5),
        ]

    status = Status()
    status.size = ctypes.sizeof(Status)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        raise GuardStop("fast physical RAM telemetry unavailable")
    return status.available


def two_clients(release, chunks, check) -> dict:
    def attempt(position, start):
        start.wait(timeout=3)
        try:
            status, raw, ms = request(
                "/v1/evidence/search", QUERIES[position % len(QUERIES)]
            )
            return classify(status, raw, release, chunks), ms
        except (OSError, ValueError):
            return "unexpected", 0

    rows = []
    started = monotonic()
    with ThreadPoolExecutor(max_workers=2) as executor:
        for wave in range(30):
            check()
            barrier = Barrier(2)
            pair = [
                executor.submit(attempt, wave * 2 + offset, barrier)
                for offset in range(2)
            ]
            rows.extend(job.result() for job in pair)
            if wave < 29:
                sleep(0.1)
    return summarize(rows, monotonic() - started)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serve", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("package", type=Path, nargs="?")
    parser.add_argument("expected_manifest_sha256", nargs="?")
    parser.add_argument("workspace", type=Path, nargs="?")
    parser.add_argument("output", type=Path, nargs="?")
    args = parser.parse_args()
    if args.serve:
        serve(args.serve)
    elif not all(
        (args.package, args.expected_manifest_sha256, args.workspace, args.output)
    ):
        parser.error(
            "package, trusted manifest digest, workspace, and output are required"
        )
    else:
        trial(args.package, args.expected_manifest_sha256, args.workspace, args.output)
