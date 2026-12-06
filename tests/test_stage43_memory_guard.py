"""Synthetic tests for the Phase 4 guard, without Windows counters or services."""

import json
import runpy
from datetime import UTC, datetime, timedelta, timezone
from io import StringIO
from pathlib import Path

import pytest

guard_module = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "scripts/stage43_memory_guard.py")
)
GIB = guard_module["GIB"]
GuardStop = guard_module["GuardStop"]
MemoryGuard = guard_module["MemoryGuard"]
MemorySample = guard_module["MemorySample"]


def sample(available=5, *, committed=10, limit=20, page_in=5000, page_out=0):
    return MemorySample(
        available * GIB, committed * GIB, limit * GIB, page_in, page_out
    )


def test_physical_memory_boundaries_and_reads():
    guard = MemoryGuard()
    for second in range(5):
        guard.observe(second, sample(4.7), preflight=True)
    guard.observe(5, sample(2))
    with pytest.raises(GuardStop, match="runtime floor"):
        guard.observe(6, sample(1.999))
    with pytest.raises(GuardStop, match="preflight threshold"):
        MemoryGuard().observe(0, sample(4.699), preflight=True)


def test_commit_ratio_and_absolute_boundaries():
    MemoryGuard().observe(0, sample(committed=8, limit=10))
    with pytest.raises(GuardStop, match=r"90.00% used"):
        MemoryGuard().observe(0, sample(committed=27, limit=30))
    with pytest.raises(GuardStop, match=r"1.900 GiB headroom"):
        MemoryGuard().observe(0, sample(committed=8.1, limit=10))


@pytest.mark.parametrize(
    ("available", "output", "message"),
    [
        (5, 100, "at least 100 page-outs"),
        (2.499, 0.5, "less than 2.5 GiB"),
    ],
)
def test_pageouts_require_five_distinct_consecutive_intervals(
    available, output, message
):
    guard = MemoryGuard()
    for second in range(4):
        guard.observe(second, sample(available, page_out=output))
    guard.observe(4, sample(available))
    for second in range(5, 9):
        guard.observe(second, sample(available, page_out=output))
    with pytest.raises(GuardStop, match=message):
        guard.observe(9, sample(available, page_out=output))


def test_short_writes_and_reads_with_headroom_do_not_trip():
    guard = MemoryGuard()
    for second in range(6):
        guard.observe(second, sample(2.5, page_out=99))
    assert guard.strong_output == guard.low_ram_output == 0


def test_monitor_fails_closed_on_missing_stale_repeated_or_invalid_data():
    guard = MemoryGuard()
    with pytest.raises(GuardStop, match="missing or stale"):
        guard.check_freshness(0)
    guard.observe(0, sample())
    guard.check_freshness(4)
    with pytest.raises(GuardStop, match="missing or stale"):
        guard.observe(4.001, sample())
    with pytest.raises(GuardStop, match="repeated"):
        guard.observe(0, sample())
    with pytest.raises(GuardStop, match="invalid"):
        MemoryGuard().observe(0, sample(page_out=float("nan")))
    with pytest.raises(GuardStop, match="invalid"):
        MemoryGuard().observe(0, sample(limit=0))


def frame(second=1, **changes):
    columns = guard_module["counters"](["C:"])
    records = dict(
        zip(
            columns,
            (5 * GIB, 10 * GIB, 20 * GIB, 500, 0, 25, 0.03, 0.02, 200, 5),
            strict=True,
        )
    )
    return {
        "timestamp": f"2026-12-05T20:00:{second:02d}+00:00",
        "monotonic_seconds": 100 + second,
        "query_status": "0x00000000",
        "counters": {
            path: {
                "add_status": "0x00000000",
                "cooked_value": str(value),
                "raw_value": 123,
                "raw_status": "0x00000001",
                "counter_status": "0x00000000",
                "raw_result": "0x00000000",
                "format_result": "0x00000000",
            }
            for path, value in records.items()
        },
        **changes,
    }


def reader(*frames, issues=None):
    columns = guard_module["counters"](["C:"])
    stream = StringIO("\n".join(json.dumps(f) for f in frames))
    return guard_module["read_frames"](
        stream, columns, (issues if issues is not None else []).append
    )


def test_pdh_frames_are_synchronized_and_duplicate_timestamps_rejected():
    rows = reader(frame(), frame())
    _, _, observed, extra = next(rows)
    assert observed.pages_in_s == 500 and observed.pages_out_s == 0
    assert extra[r"\LogicalDisk(C:)\Avg. Disk sec/Read"] == 0.03
    with pytest.raises(GuardStop, match="repeated"):
        next(rows)


@pytest.mark.parametrize(
    ("path", "field", "value"),
    [
        (r"\Memory\Available Bytes", "cooked_value", "-1"),
        (r"\Memory\Committed Bytes", "cooked_value", "inf"),
        (r"\Memory\Commit Limit", "cooked_value", "0"),
        (r"\Memory\Pages Output/sec", "counter_status", "0xC0000BBA"),
        (r"\Memory\Pages Output/sec", "format_result", "0x800007D6"),
        (r"\Memory\Pages Output/sec", "raw_status", "0x800007D5"),
    ],
)
def test_bad_required_counter_stops_and_keeps_exact_receipt(path, field, value):
    current = frame()
    current["counters"][path][field] = value
    issues = []
    with pytest.raises(GuardStop, match="required counter rejected"):
        list(reader(current, issues=issues))
    assert issues == [
        {
            "timestamp": current["timestamp"],
            "counter": path,
            "required": True,
            "initializing": False,
            "reason": "formatted counter value outside valid range"
            if field == "cooked_value"
            else "PDH returned unavailable or invalid counter data",
            **current["counters"][path],
        }
    ]


def test_invalid_diagnostic_counters_do_not_count_as_memory_faults():
    current = frame()
    disk = r"\LogicalDisk(C:)\Avg. Disk sec/Write"
    page_in = r"\Memory\Pages Input/sec"
    cpu = r"\Processor(_Total)\% Processor Time"
    current["counters"][disk]["cooked_value"] = "nan"
    current["counters"][page_in]["cooked_value"] = "-0.5"
    del current["counters"][cpu]
    issues = []
    _, _, sample, extra = next(reader(current, issues=issues))
    assert sample.pages_in_s is None and extra[disk] is None and extra[cpu] is None
    assert {entry["counter"] for entry in issues} == {page_in, cpu, disk}
    assert all(not entry["required"] for entry in issues)
    MemoryGuard().observe(1, sample, preflight=True)


def test_initial_sample_is_diagnostic_and_cannot_count_toward_readiness():
    prime = frame(0, initializing=True)
    prime["counters"][r"\Memory\Pages Output/sec"]["format_result"] = "0xC0000BBA"
    issues = []
    readings = list(reader(prime, frame(1), issues=issues))
    assert len(readings) == 1 and issues[0]["initializing"]
    assert issues[0]["format_result"] == "0xC0000BBA"
    missing = frame(0, initializing=True)
    missing["counters"][r"\Memory\Pages Output/sec"] = {"add_status": "0xC0000BB8"}
    with pytest.raises(GuardStop, match="required counter rejected"):
        list(reader(missing, frame(1)))


def test_query_failure_records_source_status_and_never_yields():
    issues = []
    current = frame(query_status="0x800007D5", operation="PdhCollectQueryDataWithTime")
    with pytest.raises(GuardStop, match="PDH query failed"):
        list(reader(current, issues=issues))
    assert issues[0]["status"] == current["query_status"]
    assert issues[0]["operation"] == current["operation"]


@pytest.mark.parametrize("offset_hours", [0, 3])
def test_pdh_local_filetime_is_converted_to_utc(offset_hours):
    path = Path(__file__).resolve().parents[1] / "scripts/stage43_pdh.py"
    native = runpy.run_path(str(path))
    wall = datetime(2026, 12, 6, 20, 15, 30, 100)
    delta = wall - native["FILETIME_EPOCH"]
    filetime = (
        delta.days * 86400 + delta.seconds
    ) * 10_000_000 + delta.microseconds * 10
    actual = native["local_filetime_to_utc"](
        filetime, timezone(timedelta(hours=offset_hours))
    )
    assert actual == wall.replace(tzinfo=UTC) - timedelta(hours=offset_hours)
    assert actual.utcoffset() == timedelta(0)


def test_frame_clock_rejects_duplicate_monotonic_or_normalized_time_and_missing_clock():
    assert next(reader(frame(timestamp="2026-12-05T23:00:01+03:00")))[0] == (
        "2026-12-05T20:00:01+00:00"
    )
    with pytest.raises(GuardStop, match="repeated"):
        list(reader(frame(), frame(2, timestamp="2026-12-05T23:00:01+03:00")))
    with pytest.raises(GuardStop, match="repeated"):
        list(reader(frame(), frame(2, monotonic_seconds=101)))
    missing = frame()
    del missing["monotonic_seconds"]
    with pytest.raises(GuardStop, match="malformed"):
        list(reader(missing))


def test_frame_freshness_uses_monotonic_age_and_checks_future_wall_time():
    validate = guard_module["validate_frame_time"]
    now = datetime(2026, 12, 6, 17, tzinfo=UTC)
    stamp = "2026-12-06T19:59:56+03:00"
    validate(stamp, 100, 104, now)
    with pytest.raises(GuardStop, match="stale"):
        validate(stamp, 100, 104.001, now)
    with pytest.raises(GuardStop, match="future-dated"):
        validate(now.isoformat(), 100.001, 100, now)
    validate((now + timedelta(seconds=1)).isoformat(), 100, 100, now)
    with pytest.raises(GuardStop, match="future-dated"):
        validate((now + timedelta(seconds=1.001)).isoformat(), 100, 100, now)
    with pytest.raises(GuardStop, match="out of time"):
        validate((now - timedelta(seconds=4.001)).isoformat(), 100, 100, now)
