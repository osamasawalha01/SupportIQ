import json
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest

import start


def test_start_modes(tmp_path, monkeypatch):
    options = SimpleNamespace(admin=False, monitor=False, device="cpu")
    [customer] = start.commands(options, tmp_path)
    assert customer == [
        "supportiq.evidence_api",
        "--frontend",
        "frontend/dist",
        "--compute-device",
        "cpu",
    ]
    options.monitor = True
    with pytest.raises(ValueError, match="requires --admin"):
        start.commands(options, tmp_path)
    options.admin = True
    with pytest.raises(ValueError, match="create-owner"):
        start.commands(options, tmp_path)
    (tmp_path / "owner.json").touch()
    with pytest.raises(ValueError, match="localhost"):
        start.commands(options, tmp_path)
    for name in ("localhost.pem", "localhost.key", "guard", "witness"):
        (tmp_path / name).touch()
    context = Mock()
    monkeypatch.setattr(start.ssl, "SSLContext", context)
    config = tmp_path / "monitor.json"
    with pytest.raises(ValueError, match="monitor.json"):
        start.commands(options, tmp_path)
    config.write_text('{"password":"unexpected"}')
    monkeypatch.delenv("SUPPORTIQ_DASHBOARD_GUARD_KEY", raising=False)
    with pytest.raises(ValueError, match="guard key"):
        start.commands(options, tmp_path)
    monkeypatch.setenv("SUPPORTIQ_DASHBOARD_GUARD_KEY", "ab" * 32)
    with pytest.raises(ValueError, match="fields"):
        start.commands(options, tmp_path)
    config.write_text(
        json.dumps(
            dict(
                database="supportiq",
                port=5433,
                domain_id=str(uuid4()),
                owner_id=str(uuid4()),
                guard_db=str(tmp_path / "guard"),
                guard_witness=str(tmp_path / "witness"),
            )
        )
    )
    admin, evidence = start.commands(options, tmp_path)
    assert "--local-account" in admin and "--review-monitor" in admin
    assert "--owner-key" in evidence and "--owner-cert" in evidence
    assert "5433" in evidence and "5433" in admin
    options.monitor = False
    admin, evidence = start.commands(options, tmp_path)
    assert "--review-monitor" not in admin and "--feedback-database" not in evidence


def test_failed_admin_never_launches_customer(monkeypatch):
    from unittest.mock import MagicMock

    monkeypatch.setattr(start.socket, "socket", MagicMock())
    process = Mock()
    process.poll.return_value = 1
    launch = Mock(return_value=process)
    monkeypatch.setattr(start.subprocess, "Popen", launch)
    with pytest.raises(SystemExit, match="failed to start"):
        start.supervise(
            "python", [["supportiq.dashboard_api"], ["supportiq.evidence_api"]]
        )
    assert launch.call_count == 1
    process.wait.assert_called_once()


def test_readiness_and_tls(monkeypatch):
    secure = Mock()
    monkeypatch.setattr(start.http.client, "HTTPSConnection", secure)
    connection = secure.return_value
    connection.request.side_effect = [
        ConnectionRefusedError(),
        start.ssl.SSLCertVerificationError(),
        start.ssl.SSLError(),
        None,
        None,
    ]
    assert not start.ready(True)
    with pytest.raises(SystemExit, match="trusted localhost certificate"):
        start.ready(True)
    with pytest.raises(SystemExit, match="certificate"):
        start.ready(True)
    reply = connection.getresponse.return_value
    reply.status = 503
    with pytest.raises(SystemExit, match="unavailable"):
        start.ready(True)
    reply.status = 200
    reply.read.return_value = b'{"status":"ready"}'
    assert start.ready(True)
    assert connection.close.call_count == 5


def test_supervisor_announces_only_after_ready_and_stops(monkeypatch, capsys):
    from unittest.mock import MagicMock

    monkeypatch.setattr(start.socket, "socket", MagicMock())
    process = Mock()
    process.poll.return_value = None
    monkeypatch.setattr(start.subprocess, "Popen", Mock(return_value=process))
    monkeypatch.setattr(start, "ready", Mock(side_effect=[False, True]))

    def pause(seconds):
        line = capsys.readouterr().out
        if start.ready.call_count == 1:
            assert "http://" not in line
        else:
            assert "http://127.0.0.1:8000/ar" in line
            raise KeyboardInterrupt

    monkeypatch.setattr(start.time, "sleep", pause)
    start.supervise("python", [["supportiq.evidence_api"]])
    if start.os.name == "nt":
        process.send_signal.assert_called_once_with(start.signal.CTRL_BREAK_EVENT)
    else:
        process.terminate.assert_called_once()


def test_missing_runtime_exits_before_start(monkeypatch):
    probe = Mock(return_value=1)
    monkeypatch.setattr(start.subprocess, "call", probe)
    with pytest.raises(SystemExit, match="--python"):
        start.check_runtime("python", True)
    assert "psycopg" in probe.call_args.args[0]


def test_shutdown_waits_for_both_services_even_on_timeout():
    dashboard, evidence = Mock(), Mock()
    dashboard.poll.return_value = evidence.poll.return_value = None
    evidence.wait.side_effect = [start.subprocess.TimeoutExpired("evidence", 15), 1]
    with pytest.raises(SystemExit, match="shutdown timed out"):
        start.shutdown([dashboard, evidence])
    evidence.kill.assert_called_once()
    dashboard.wait.assert_called_once_with(timeout=15)
    dashboard.kill.assert_not_called()
