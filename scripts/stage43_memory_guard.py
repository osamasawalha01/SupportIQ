"""Measure synchronized Windows resources and enforce the Stage 4.3 memory guard."""

import argparse
import json
import math
import subprocess
import sys
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from io import StringIO
from pathlib import Path
from typing import TextIO

GIB = 2**30
PREFLIGHT_SAMPLES = 5
STALE_SECONDS = 4
FUTURE_TOLERANCE_SECONDS = 1
MEMORY_COUNTERS = (
    r"\Memory\Available Bytes",
    r"\Memory\Committed Bytes",
    r"\Memory\Commit Limit",
    r"\Memory\Pages Input/sec",
    r"\Memory\Pages Output/sec",
)
REQUIRED_COUNTERS = frozenset((*MEMORY_COUNTERS[:3], MEMORY_COUNTERS[4]))
SUCCESS = frozenset(("0x00000000", "0x00000001"))
PDH_COLLECTOR = Path(__file__).with_name("stage43_pdh.py")


class GuardStop(RuntimeError):
    """Continuing the trial would breach an approved resource gate."""


@dataclass(frozen=True)
class MemorySample:
    available_bytes: float
    committed_bytes: float
    commit_limit_bytes: float
    pages_in_s: float | None
    pages_out_s: float

    @property
    def available_gib(self) -> float:
        return self.available_bytes / GIB

    @property
    def commit_fraction(self) -> float:
        return self.committed_bytes / self.commit_limit_bytes

    @property
    def commit_headroom_gib(self) -> float:
        return (self.commit_limit_bytes - self.committed_bytes) / GIB


class MemoryGuard:
    def __init__(self) -> None:
        self.strong_output = 0
        self.low_ram_output = 0
        self.last_sample_at: float | None = None

    def check_freshness(self, now: float) -> None:
        if self.last_sample_at is None or now - self.last_sample_at > STALE_SECONDS:
            raise GuardStop("required memory telemetry missing or stale")

    def observe(
        self, at: float, sample: MemorySample, *, preflight: bool = False
    ) -> None:
        if self.last_sample_at is not None:
            self.check_freshness(at)
            if at <= self.last_sample_at:
                raise GuardStop("memory telemetry interval repeated or out of order")
        self.last_sample_at = at
        required = (
            sample.available_bytes,
            sample.committed_bytes,
            sample.commit_limit_bytes,
            sample.pages_out_s,
        )
        if (
            not all(math.isfinite(v) and v >= 0 for v in required)
            or sample.commit_limit_bytes <= 0
        ):
            raise GuardStop("required memory telemetry invalid")
        floor = 4.7 if preflight else 2
        if sample.available_gib < floor:
            raise GuardStop(
                f"available RAM {sample.available_gib:.3f} GiB below {floor:g} GiB "
                f"{'preflight threshold' if preflight else 'runtime floor'}"
            )
        if sample.commit_fraction >= 0.90 or sample.commit_headroom_gib < 2:
            raise GuardStop(
                f"commit {sample.commit_fraction:.2%} used, "
                f"{sample.commit_headroom_gib:.3f} GiB headroom "
                "(require below 90% and at least 2 GiB)"
            )
        self.strong_output = self.strong_output + 1 if sample.pages_out_s >= 100 else 0
        self.low_ram_output = (
            self.low_ram_output + 1
            if sample.pages_out_s > 0 and sample.available_gib < 2.5
            else 0
        )
        if self.strong_output >= 5:
            raise GuardStop("five intervals with at least 100 page-outs/s")
        if self.low_ram_output >= 5:
            raise GuardStop(
                "five intervals with page-outs and less than 2.5 GiB available RAM"
            )


def counters(volumes: Iterable[str]) -> tuple[str, ...]:
    storage = (
        f"\\LogicalDisk({volume})\\{metric}"
        for volume in volumes
        for metric in (
            "Avg. Disk sec/Read",
            "Avg. Disk sec/Write",
            "Disk Reads/sec",
            "Disk Writes/sec",
        )
    )
    return (*MEMORY_COUNTERS, r"\Processor(_Total)\% Processor Time", *storage)


def collector_command(columns: tuple[str, ...], count: int = 0) -> list[str]:
    return [
        sys.executable,
        "-B",
        str(PDH_COLLECTOR),
        "--count",
        str(count),
        "--",
        *columns,
    ]


def _read_value(
    entry: dict, *, positive: bool = False
) -> tuple[float | None, str | None]:
    if entry.get("add_status") != "0x00000000":
        return None, "counter registration failed or missing"
    if (
        entry.get("raw_result") != "0x00000000"
        or entry.get("format_result") != "0x00000000"
        or entry.get("raw_status") not in SUCCESS
        or entry.get("counter_status") not in SUCCESS
    ):
        return None, "PDH returned unavailable or invalid counter data"
    try:
        value = float(entry["cooked_value"])
    except (KeyError, TypeError, ValueError):
        return None, "formatted counter value unavailable"
    if not math.isfinite(value) or value < 0 or (positive and value == 0):
        return None, "formatted counter value outside valid range"
    return value, None


def validate_frame_time(
    timestamp: str, collected_at: float, received_at: float, wall_at_receipt: datetime
) -> None:
    """Use the shared monotonic clock for age and UTC for wall timestamp sanity."""
    elapsed = received_at - collected_at
    if not 0 <= elapsed <= STALE_SECONDS:
        raise GuardStop(f"required memory sample stale or future-dated at {timestamp}")
    wall_offset = (
        datetime.fromisoformat(timestamp) - wall_at_receipt
    ).total_seconds() + elapsed
    if wall_offset > FUTURE_TOLERANCE_SECONDS:
        raise GuardStop(f"required memory sample future-dated at {timestamp}")
    if wall_offset < -STALE_SECONDS:
        raise GuardStop(
            f"required memory sample UTC timestamp out of time at {timestamp}"
        )


def read_frames(
    stream: TextIO, columns: tuple[str, ...], on_issue: Callable[[dict], None]
):
    """Validate native statuses and preserve a receipt for each rejected reading."""
    previous = None
    for line in stream:
        try:
            frame = json.loads(line)
            timestamp = frame["timestamp"]
            at = datetime.fromisoformat(timestamp)
            collected_at = float(frame["monotonic_seconds"])
            entries = frame["counters"]
            initializing = frame.get("initializing") is True
        except (KeyError, TypeError, ValueError):
            raise GuardStop("malformed PDH telemetry frame") from None
        if (
            at.utcoffset() is None
            or not math.isfinite(collected_at)
            or (
                previous is not None
                and (at <= previous[0] or collected_at <= previous[1])
            )
        ):
            raise GuardStop(
                "counter interval repeated, out of order or missing a timezone"
            )
        timestamp = at.astimezone(UTC).isoformat()
        previous = (at, collected_at)
        if frame.get("query_status") != "0x00000000":
            on_issue(
                {
                    "timestamp": timestamp,
                    "status": frame.get("query_status"),
                    "operation": frame.get("operation"),
                    "initializing": initializing,
                    "required": True,
                    "reason": "PDH query failed",
                }
            )
            raise GuardStop(
                f"PDH query failed at {timestamp} ({frame.get('query_status')})"
            )
        values = {}
        rejected = []
        for path in columns:
            entry = entries.get(path, {})
            value, reason = _read_value(entry, positive=path == MEMORY_COUNTERS[2])
            values[path] = value
            if reason is not None:
                required = path in REQUIRED_COUNTERS
                on_issue(
                    {
                        "timestamp": timestamp,
                        "counter": path,
                        "required": required,
                        "initializing": initializing,
                        "reason": reason,
                        **entry,
                    }
                )
                if required and (
                    not initializing or entry.get("add_status") != "0x00000000"
                ):
                    rejected.append(path)
        if rejected:
            raise GuardStop(
                f"required counter rejected at {timestamp}: {', '.join(rejected)}"
            )
        if initializing:
            continue
        yield (
            timestamp,
            collected_at,
            MemorySample(*(values[path] for path in MEMORY_COUNTERS)),
            {path: values[path] for path in columns[len(MEMORY_COUNTERS) :]},
        )


def preflight(volumes: list[str]) -> dict:
    columns = counters(volumes)
    try:
        result = subprocess.run(
            collector_command(columns, PREFLIGHT_SAMPLES),
            capture_output=True,
            text=True,
            timeout=PREFLIGHT_SAMPLES + STALE_SECONDS,
            check=True,
        )
    except (subprocess.SubprocessError, OSError):
        return {
            "status": "blocked",
            "reason": "required counter collection failed or timed out",
        }
    rows = []
    issues = []
    failure = None
    try:
        guard = MemoryGuard()
        for timestamp, collected_at, sample, supplemental in read_frames(
            StringIO(result.stdout), columns, issues.append
        ):
            rows.append(
                {
                    "timestamp": timestamp,
                    "monotonic_seconds": collected_at,
                    **vars(sample),
                    **supplemental,
                    "available_gib": sample.available_gib,
                    "commit_headroom_gib": sample.commit_headroom_gib
                    if sample.commit_limit_bytes
                    else None,
                }
            )
            try:
                guard.observe(collected_at, sample, preflight=True)
            except GuardStop as exc:
                failure = failure or str(exc)
        if len(rows) != PREFLIGHT_SAMPLES:
            failure = failure or "required counter collection incomplete"
        else:
            validate_frame_time(
                timestamp, collected_at, time.monotonic(), datetime.now(UTC)
            )
    except (GuardStop, ValueError) as exc:
        failure = failure or str(exc)
    return {
        "status": "blocked" if failure else "passed",
        "reason": failure,
        "samples": rows,
        "counter_issues": issues,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--volume", action="append", required=True, help="logical volume, e.g. C:"
    )
    args = parser.parse_args()
    result = preflight(args.volume)
    print(json.dumps(result))
    if result["status"] != "passed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
