"""Measure telemetry overhead on fixed CPU HTTP fixtures without opening sockets."""

import argparse
import ctypes
import json
from contextlib import contextmanager, nullcontext
from math import ceil
from pathlib import Path
from time import perf_counter
from types import SimpleNamespace

from fastapi.testclient import TestClient

from supportiq.evidence_api import FEEDBACK, SEARCH, create_app
from supportiq.evidence_contracts import EvidenceItem, EvidenceResult
from supportiq.schemas.corpus import SourceFile, SourceSpan
from supportiq.telemetry import local_telemetry

RELEASE = "cf-" + "a" * 64
ITEMS = tuple(
    EvidenceItem(
        evidence_id=f"E{rank}",
        rank=rank,
        chunk_id=f"chunk-{rank}",
        document_id="synthetic",
        title="DNS record checks",
        headings=("DNS",),
        excerpt="Compare the DNS record type, hostname, and response. " * 28,
        canonical_url="https://developers.cloudflare.com/dns/",
        source_spans=(
            SourceSpan(
                source=SourceFile(path="dns.mdx", commit="a" * 40, sha256="b" * 64),
                start_line=1,
                end_line=10,
            ),
        ),
        attribution="Synthetic fixture",
        license="MIT",
    )
    for rank in range(1, 8)
)


@contextmanager
def loader():
    def search(query, request_id):
        return EvidenceResult(
            status="no_eligible_evidence"
            if query == "Synthetic empty"
            else "evidence_found",
            request_id=request_id,
            release_id=RELEASE,
            retrieval_ms=1,
            evidence=() if query == "Synthetic empty" else ITEMS,
        )

    yield SimpleNamespace(
        search=search,
        profile_sha256="b" * 64,
        selected=SimpleNamespace(release_id=RELEASE),
    )


class Repository:
    def issue_feedback_observation(self, _scope, _record, _digest, _expiry):
        pass

    def submit_capability_feedback(self, _digest, _code, _citation):
        pass


def working_set() -> int:
    # Windows PROCESS_MEMORY_COUNTERS begins with two DWORDs then SIZE_T fields.
    class Counters(ctypes.Structure):
        _fields_ = [
            ("size", ctypes.c_ulong),
            ("faults", ctypes.c_ulong),
            ("peak", ctypes.c_size_t),
            ("working", ctypes.c_size_t),
            ("rest", ctypes.c_size_t * 6),
        ]

    info = Counters()
    info.size = ctypes.sizeof(info)
    get_memory = ctypes.windll.psapi.GetProcessMemoryInfo
    get_memory.argtypes = [ctypes.c_void_p, ctypes.POINTER(Counters), ctypes.c_ulong]
    ctypes.windll.kernel32.GetCurrentProcess.restype = ctypes.c_void_p
    if not get_memory(
        ctypes.windll.kernel32.GetCurrentProcess(), ctypes.byref(info), info.size
    ):
        raise OSError("working-set sample failed")
    return info.working


def cycle(client, samples):
    def measured(name, send):
        start = perf_counter()
        result = send()
        samples.setdefault(name, []).append((perf_counter() - start) * 1000)
        return result

    ready = measured("ready", lambda: client.get("/health/ready"))
    found = measured(
        "found", lambda: client.post(SEARCH, json={"query": "شو DNS record؟"})
    )
    capability = found.json()["feedback"]["capability"]
    feedback = measured(
        "feedback",
        lambda: client.post(
            FEEDBACK,
            json={"capability": capability, "code": "useful", "citation": "chunk-1"},
        ),
    )
    empty = measured(
        "empty", lambda: client.post(SEARCH, json={"query": "Synthetic empty"})
    )
    invalid = measured("invalid", lambda: client.post(SEARCH, json={"query": ""}))
    assert [
        ready.status_code,
        found.status_code,
        feedback.status_code,
        empty.status_code,
        invalid.status_code,
    ] == [200, 200, 200, 200, 422]
    assert len(found.json()["evidence"]) == len(ITEMS)
    assert empty.json()["evidence"] == [] and "feedback" in empty.json()
    assert feedback.json() == {"status": "saved"}


def main():
    import os

    from supportiq import telemetry

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="new ignored output directory")
    args = parser.parse_args()
    args.directory.mkdir(parents=True)
    os.environ["SUPPORTIQ_TELEMETRY_DIR"] = str(args.directory)
    samples = {"disabled": {}, "enabled": {}}
    memory = {"disabled": [], "enabled": []}
    drops = 0

    def block(arm, cycles, sink_samples, measure):
        nonlocal drops
        context = local_telemetry("evidence") if arm == "enabled" else nullcontext()
        with context:
            sink = telemetry._active
            with TestClient(
                create_app(loader, feedback_repository=Repository()),
                base_url="http://127.0.0.1",
            ) as client:
                for _ in range(cycles):
                    cycle(client, sink_samples)
                    if measure:
                        memory[arm].append(working_set())
        if sink is not None:
            drops += sink.dropped

    for arm in samples:
        block(arm, 20, {}, False)
    for pair in range(6):
        arms = ("disabled", "enabled") if pair % 2 == 0 else ("enabled", "disabled")
        for arm in arms:
            block(arm, 10, samples[arm], True)
    p95 = {
        arm: {
            name: round(sorted(values)[ceil(0.95 * len(values)) - 1], 3)
            for name, values in routes.items()
        }
        for arm, routes in samples.items()
    }
    delta = max(
        round(p95["enabled"][name] - value, 3)
        for name, value in p95["disabled"].items()
    )
    memory_peak = {arm: round(max(values) / 2**20, 3) for arm, values in memory.items()}
    memory_delta = round(memory_peak["enabled"] - memory_peak["disabled"], 3)
    report = {
        "method": "serial_in_process_frozen_cpu",
        "cycles_per_arm": 60,
        "requests_per_arm": 300,
        "p95_ms": p95,
        "largest_p95_delta_ms": delta,
        "peak_sampled_working_set_mib": memory_peak,
        "incremental_sampled_working_set_mib": memory_delta,
        "dropped_events": drops,
        "response_assertion_parity": True,
        "passes": delta <= 5 and memory_delta <= 16 and drops == 0,
    }
    serialized = json.dumps(report, indent=2) + "\n"
    (args.directory / "summary.json").write_text(serialized, encoding="utf-8")
    print(serialized, end="")
    if not report["passes"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
