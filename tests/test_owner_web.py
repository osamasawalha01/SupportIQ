import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from hashlib import sha256
from pathlib import Path
from threading import Event
from unittest.mock import Mock

import pytest
import uvicorn
from fastapi.testclient import TestClient

from supportiq.dashboard_api import create_dashboard_app
from supportiq.dashboard_auth import OwnerSessions
from supportiq.dashboard_client import DashboardRejected
from supportiq.owner_web import COOKIE, PREFIX, create_owner_app, main
from supportiq.schemas.dashboard import (
    DashboardStatus,
    OperationalCohort,
    OperationalMeasurement,
    SessionGrant,
)

ORIGIN = "https://localhost:8443"
GET = {"X-SupportIQ": "dashboard", "Sec-Fetch-Site": "same-origin"}
POST = {**GET, "Origin": ORIGIN}
SECRET = "siq-owner." + "s" * 43
BEARER = "siq-dashboard." + "b" * 43


@pytest.fixture
def owner(tmp_path: Path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<main>Fixture</main>", encoding="utf8")
    clock = Mock(return_value=0.0)
    upstream = Mock()
    upstream.sign_in.return_value = SessionGrant(schema_version=1, token=BEARER)
    upstream.status.return_value = DashboardStatus(
        schema_version=1, persistence="disabled"
    )
    upstream.evaluation.return_value = upstream.status.return_value
    upstream.operations.return_value = OperationalMeasurement(
        schema_version=1,
        state="suppressed",
        cohort=OperationalCohort(schema_version=1, week_start_utc=date(2026, 12, 7)),
        metric="no_eligible_evidence_rate",
    )
    with TestClient(
        create_owner_app(tmp_path, 8443, client=upstream, clock=clock), base_url=ORIGIN
    ) as client:
        yield client, upstream, clock


def login(client):
    return client.post(f"{PREFIX}/login", json={"secret": SECRET}, headers=POST)


def test_administration_boundary(owner):
    from supportiq.administration import Conversations, ProviderState

    client, upstream, _ = owner
    upstream.conversations.return_value = Conversations(enabled=True, rows=[])
    upstream.providers.return_value = ProviderState(
        selected="disabled", models={"disabled": "-"}, configured={}
    )
    reply = client.post(
        f"{PREFIX}/login", json=dict(secret=SECRET, username="owner"), headers=POST
    )
    upstream.sign_in.assert_called_once_with(SECRET, "owner")
    headers = POST | {"X-CSRF-Token": reply.json()["csrf"]}
    for op in ["conversations", "providers", "preference"]:
        route = f"{PREFIX}/{op}"
        assert client.post(route, headers=POST).status_code == 403
        assert (
            client.post(
                route, headers=headers | {"Origin": "https://other.invalid"}
            ).status_code
            == 403
        )
        if op == "preference":
            assert (
                client.post(route, headers=headers, json={"active": True}).status_code
                == 400
            )
            assert (
                client.post(
                    route, headers=headers, json={"selected": "disabled"}
                ).status_code
                == 200
            )
        else:
            assert client.post(route, headers=headers).status_code == 200


def test_cookie_authentication_and_no_credential_disclosure(owner, caplog):
    client, upstream, _ = owner
    assert client.get("/ar/dashboard").status_code == 200
    assert client.get(f"{PREFIX}/session", headers=GET).status_code == 401
    assert (
        client.get(
            f"{PREFIX}/session", headers={**GET, "Authorization": f"Bearer {BEARER}"}
        ).status_code
        == 401
    )
    reply = login(client)
    assert reply.status_code == 200
    handle = client.cookies[COOKIE]
    assert len(handle) == 43
    assert "Path=/; SameSite=strict; Secure" in reply.headers["set-cookie"]
    assert "HttpOnly" in reply.headers["set-cookie"]
    assert "Domain=" not in reply.headers["set-cookie"]
    assert reply.headers["cache-control"] == "no-store"
    assert "frame-ancestors 'none'" in reply.headers["content-security-policy"]
    assert not {handle, BEARER, SECRET}.intersection(reply.json().values())
    assert all(value not in caplog.text for value in (handle, BEARER, SECRET))
    upstream.sign_in.assert_called_once_with(SECRET)
    previous = handle
    assert login(client).status_code == 200
    assert client.cookies[COOKIE] != previous
    with TestClient(client.app, base_url=ORIGIN, cookies={COOKIE: previous}) as other:
        assert other.get(f"{PREFIX}/session", headers=GET).status_code == 401


def test_origin_and_csrf_checked_for_all_browser_actions(owner):
    client, upstream, _ = owner
    for headers in (
        GET,
        {**POST, "Origin": "https://localhost:9999"},
        {**POST, "Sec-Fetch-Site": "same-site"},
        {**POST, "Origin": "null"},
    ):
        assert (
            client.post(
                f"{PREFIX}/login", json={"secret": SECRET}, headers=headers
            ).status_code
            == 403
        )
    assert (
        client.post(
            f"{PREFIX}/login",
            json={"secret": SECRET},
            headers=POST,
            params={"target": "status"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"http://localhost:8443{PREFIX}/login",
            json={"secret": SECRET},
            headers=POST,
        ).status_code
        == 403
    )
    upstream.sign_in.assert_not_called()
    csrf = login(client).json()["csrf"]
    denied = client.get(
        f"{PREFIX}/evaluation", headers={**GET, "Sec-Fetch-Site": "cross-site"}
    )
    assert denied.status_code == 403
    assert denied.headers["cache-control"] == "no-store"
    upstream.evaluation.assert_not_called()
    assert client.get(f"{PREFIX}/operations", headers=GET).status_code == 405
    for action in ("operations", "logout"):
        assert client.post(f"{PREFIX}/{action}", headers=POST).status_code == 403
        assert (
            client.post(
                f"{PREFIX}/{action}", headers={**POST, "X-CSRF-Token": "x" * 43}
            ).status_code
            == 403
        )
    upstream.operations.assert_not_called()
    upstream.sign_out.assert_not_called()
    accepted = client.post(
        f"{PREFIX}/operations", headers={**POST, "X-CSRF-Token": csrf}
    )
    assert accepted.status_code == 200 and accepted.json()["state"] == "suppressed"
    assert "value" not in accepted.json()


def test_bounded_login_and_sanitized_upstream_errors(owner):
    client, upstream, _ = owner
    for body, headers in (
        (b"x", POST),
        (b"x" * 257, {**POST, "Content-Type": "application/json"}),
        (b"{}", {**POST, "Content-Type": "application/json"}),
    ):
        assert (
            client.post(f"{PREFIX}/login", headers=headers, content=body).status_code
            == 400
        )
    for status in (400, 401, 429, 500):
        upstream.sign_in.side_effect = DashboardRejected(status)
        reply = login(client)
        assert reply.status_code == (503 if status == 500 else status)
        assert SECRET not in reply.text and BEARER not in reply.text
    upstream.sign_in.side_effect = None
    assert login(client).status_code == 200
    upstream.evaluation.side_effect = DashboardRejected(503)
    assert client.get(f"{PREFIX}/evaluation", headers=GET).status_code == 503
    upstream.status.side_effect = DashboardRejected(401)
    assert client.get(f"{PREFIX}/session", headers=GET).status_code == 401
    assert client.get(f"{PREFIX}/evaluation", headers=GET).status_code == 401


def test_background_reads_do_not_extend_idle_and_activity_respects_absolute_expiry(
    owner,
):
    client, _, clock = owner
    headers = {**POST, "X-CSRF-Token": login(client).json()["csrf"]}
    clock.return_value = 299.0
    assert client.get(f"{PREFIX}/session", headers=GET).json()["remaining_ms"] == 1000
    assert client.get(f"{PREFIX}/evaluation", headers=GET).status_code == 200
    clock.return_value = 300
    assert client.get(f"{PREFIX}/session", headers=GET).status_code == 401
    assert client.post(f"{PREFIX}/operations", headers=headers).status_code == 401
    clock.return_value = 0
    headers = {**POST, "X-CSRF-Token": login(client).json()["csrf"]}
    for second in (290, 580, 870):
        clock.return_value = second
        assert client.post(f"{PREFIX}/operations", headers=headers).status_code == 200
    clock.return_value = 900
    assert client.get(f"{PREFIX}/session", headers=GET).status_code == 401


def test_passive_upstream_status_does_not_extend_bearer_expiry():
    clock = Mock(return_value=0.0)
    sessions = OwnerSessions(sha256(SECRET.encode()).digest(), clock=clock)
    with TestClient(
        create_dashboard_app(Path.cwd(), sessions), base_url="http://localhost"
    ) as client:
        token = sessions.login(SECRET)
        clock.return_value = 299.0
        headers = {
            "Authorization": f"Bearer {token}",
            "X-SupportIQ-Session-Check": "passive",
        }
        assert client.get("/v1/dashboard/status", headers=headers).status_code == 200
        clock.return_value = 300.0
        assert client.get("/v1/dashboard/status", headers=headers).status_code == 401


def test_owner_cli_uses_bounded_shutdown_and_tls(monkeypatch, tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").touch()
    cert, key = tmp_path / "localhost.pem", tmp_path / "localhost.key"
    runner = Mock()
    monkeypatch.setattr(uvicorn, "run", runner)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "owner_web",
            "--frontend",
            str(tmp_path),
            "--cert",
            str(cert),
            "--key",
            str(key),
        ],
    )
    main()
    runner.assert_called_once()
    assert runner.call_args.kwargs == {
        "host": "127.0.0.1",
        "port": 8443,
        "ssl_certfile": cert,
        "ssl_keyfile": key,
        "proxy_headers": False,
        "access_log": False,
        "timeout_keep_alive": 2,
        "timeout_graceful_shutdown": 5,
    }


def test_logout_during_delayed_read_revokes_before_the_result_returns(owner):
    client, upstream, _ = owner
    headers = {**POST, "X-CSRF-Token": login(client).json()["csrf"]}
    entered, release = Event(), Event()

    def slow(_token):
        entered.set()
        assert release.wait(3)
        return upstream.status.return_value

    upstream.evaluation.side_effect = slow
    with ThreadPoolExecutor(max_workers=1) as executor:
        pending = executor.submit(client.get, f"{PREFIX}/evaluation", headers=GET)
        try:
            assert entered.wait(3)
            assert client.get(f"{PREFIX}/session", headers=GET).status_code == 503
            revoked = client.post(f"{PREFIX}/logout", headers=headers)
            assert (
                revoked.status_code == 204
                and "Max-Age=0" in revoked.headers["set-cookie"]
            )
        finally:
            release.set()
        assert pending.result().status_code == 401
    assert client.get(f"{PREFIX}/session", headers=GET).status_code == 401


def test_normal_logout_revokes_upstream_and_restart_invalidates_old_handle(
    owner, tmp_path
):
    client, upstream, clock = owner
    headers = {**POST, "X-CSRF-Token": login(client).json()["csrf"]}
    assert client.post(f"{PREFIX}/logout", headers=headers).status_code == 204
    upstream.sign_out.assert_called_once_with(BEARER)
    assert login(client).status_code == 200
    original = client.cookies[COOKIE]
    with TestClient(
        create_owner_app(tmp_path, 8443, client=upstream, clock=clock),
        base_url=ORIGIN,
        cookies={COOKIE: original},
    ) as restarted:
        assert restarted.get(f"{PREFIX}/session", headers=GET).status_code == 401
    for _ in range(4):
        with TestClient(client.app, base_url=ORIGIN) as new_client:
            assert login(new_client).status_code == 200
    assert client.get(f"{PREFIX}/session", headers=GET).status_code == 401
