import json
from pathlib import Path
from threading import Event
from time import time
from unittest.mock import Mock

import pytest

from supportiq import telemetry


def test_rotation_startup_retention_and_fixed_label_summary(tmp_path, monkeypatch):
    sink = telemetry.LocalTelemetry(tmp_path, "evidence")
    monkeypatch.setattr(telemetry, "FILE_LIMIT", 250)
    for _ in range(30):
        sink._write(
            {"at": time(), "event": "request", "outcome": "completed", "http": 200}
        )
    assert all(path.is_file() and path.stat().st_size <= 250 for path in sink.files)
    assert 0 < sum(telemetry.summarize(tmp_path).values()) < 30
    sink.files[1].write_text(json.dumps({"at": time() - telemetry.RETENTION - 1}))
    sink.files[2].write_text("malformed")
    sink.files[3].write_text(json.dumps({"at": float("inf")}))
    sink.files[0].write_bytes(b"x" * 251)
    sink._maintain(time())
    assert not any(path.exists() for path in sink.files)


def test_idle_writer_expires_existing_segment_without_another_request(
    tmp_path, monkeypatch
):
    sink = telemetry.LocalTelemetry(tmp_path, "evidence")
    victim = sink.files[-1]
    victim.write_text(json.dumps({"at": 1.0}))
    wall_clock = Mock(return_value=2.0)
    monkeypatch.setattr(telemetry, "time", wall_clock)
    monkeypatch.setattr(telemetry, "RETENTION", 3)
    maintenance = Event()
    original = sink._maintain

    def maintained(now):
        original(now)
        maintenance.set()

    monkeypatch.setattr(sink, "_maintain", maintained)
    sink.writer.start()
    try:
        assert maintenance.wait(3) and victim.exists()
        maintenance.clear()
        wall_clock.return_value = 4.0
        assert maintenance.wait(3) and not victim.exists()
    finally:
        sink.stop.set()
        sink.writer.join(2)


def test_restart_retains_young_segments_and_expires_at_seven_days(
    tmp_path, monkeypatch
):
    now = 2_000_000_000.0
    monkeypatch.setattr(telemetry, "time", lambda: now)
    monkeypatch.setenv("SUPPORTIQ_TELEMETRY_DIR", str(tmp_path))
    with telemetry.local_telemetry("evidence"):
        telemetry.emit("request", "completed", route="search")

    active, young, expired, _ = telemetry.LocalTelemetry(tmp_path, "evidence").files
    assert active.is_file()
    young.write_text(json.dumps({"at": now - 7 * 86400 + 1}), encoding="ascii")
    expired.write_text(json.dumps({"at": now - 7 * 86400}), encoding="ascii")

    with telemetry.local_telemetry("evidence"):
        telemetry.emit("readiness", "ready")
    assert young.is_file()
    assert not expired.exists()
    records = [json.loads(line) for line in active.read_text().splitlines()]
    assert {"request", "readiness"} <= {record["event"] for record in records}


def test_record_boundary_and_aggregate_disk_budget(tmp_path):
    for service in ("evidence", "dashboard", "owner"):
        sink = telemetry.LocalTelemetry(tmp_path, service)
        exact = {"data": "x" * 1012}
        with pytest.raises(ValueError, match="record exceeds"):
            sink._write({"data": "x" * 1013})
        sink._write(exact)
        with sink.files[0].open("rb") as stream:
            assert len(stream.readline()) == 1024
        # Fill all segments without creating a high-volume request workload.
        for path in sink.files:
            with path.open("wb") as stream:
                stream.truncate(2 * 1024 * 1024)
        sink._write(exact)
        assert sink.files[0].stat().st_size == 1024
    paths = list(tmp_path.iterdir())
    assert len(paths) == 12
    assert sum(path.stat().st_size for path in paths) <= 24 * 1024 * 1024


def test_linked_telemetry_segment_is_neither_read_nor_written(tmp_path, monkeypatch):
    sink = telemetry.LocalTelemetry(tmp_path, "evidence")
    active = sink.files[0]
    private_content = json.dumps(
        {"at": time(), "event": "request", "outcome": "completed"}
    )
    active.write_text(private_content, encoding="ascii")
    # Stub the filesystem metadata check without requiring symlink privileges.
    monkeypatch.setattr(Path, "is_symlink", lambda path: path == active)

    with pytest.raises(OSError, match="linked telemetry file"):
        sink._maintain(time())
    with pytest.raises(OSError, match="linked telemetry file"):
        sink._write({"at": time(), "event": "request", "outcome": "completed"})
    assert telemetry.summarize(tmp_path) == {}
    assert active.read_text(encoding="ascii") == private_content


def test_queue_saturation_and_sink_exceptions_never_reach_request(
    tmp_path, monkeypatch
):
    sink = telemetry.LocalTelemetry(tmp_path, "evidence")
    monkeypatch.setattr(telemetry, "_active", sink)
    for _ in range(257):
        telemetry.emit("request", "completed", route="search")
    assert sink.queue.qsize() == 256 and sink.dropped == 1
    monkeypatch.setattr(sink, "offer", Mock(side_effect=OSError("private")))
    telemetry.emit("request", "completed", route="search")
    telemetry.emit("anything", "private")
    telemetry.emit("request", "private")
    telemetry.emit("request", "completed", route="private")
    assert sink.offer.call_count == 1
    with pytest.raises(ValueError):
        telemetry.LocalTelemetry(tmp_path, "../invalid")


def test_disk_failure_is_counted_and_malformed_rows_do_not_leak(tmp_path, monkeypatch):
    file = tmp_path / "not-a-directory"
    file.touch()
    monkeypatch.setenv("SUPPORTIQ_TELEMETRY_DIR", str(file))
    with telemetry.local_telemetry("evidence"):
        sink = telemetry._active
        telemetry.emit("request", "completed")
    assert sink.dropped == 1
    path = tmp_path / "evidence.jsonl"
    path.write_text('{"event":"request","outcome":"PRIVATE"}\n[]\n{}\n')
    assert telemetry.summarize(tmp_path) == {}
    sink = telemetry.LocalTelemetry(tmp_path, "evidence")
    path.unlink()
    path.mkdir()
    with pytest.raises(OSError, match="regular file"):
        sink._maintain(time())
    with pytest.raises(ValueError, match="record exceeds"):
        sink._write({"oversized": "x" * 1024})


def test_optional_sink_start_failure(tmp_path, monkeypatch):
    monkeypatch.delenv("SUPPORTIQ_TELEMETRY_DIR", raising=False)
    with telemetry.local_telemetry("owner"):
        assert telemetry._active is None
    monkeypatch.setenv("SUPPORTIQ_TELEMETRY_DIR", str(tmp_path))
    monkeypatch.setattr(telemetry.Thread, "start", Mock(side_effect=RuntimeError))
    with telemetry.local_telemetry("owner"):
        assert telemetry._active is None


def test_aggregate_cli_never_includes_ids(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("SUPPORTIQ_TELEMETRY_DIR", str(tmp_path))
    with telemetry.local_telemetry("evidence"):
        telemetry.emit("grant_response", "issued", route="search", request_id="a" * 32)
    monkeypatch.setattr("sys.argv", ["telemetry", str(tmp_path)])
    telemetry.main()
    assert json.loads(capsys.readouterr().out) == [
        {
            "service": "evidence",
            "event": "grant_response",
            "route": "search",
            "worker": "-",
            "outcome": "issued",
            "http": "-",
            "bucket_ms": "-",
            "count": 1,
        }
    ]
    events = [
        json.loads(line)
        for line in Path(tmp_path, "evidence.jsonl").read_text().splitlines()
    ]
    assert any(item.get("browser_receipt") == "unobserved" for item in events)
