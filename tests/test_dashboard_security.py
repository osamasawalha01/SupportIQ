import shutil
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from threading import Event
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from supportiq.dashboard_api import OPERATIONS, SESSION, create_dashboard_app
from supportiq.dashboard_auth import AuthenticationDenied, OwnerSessions
from supportiq.dashboard_release import (
    CohortReleaseGuard,
    CohortSnapshot,
    DashboardAccessDenied,
    DashboardUnavailable,
)

ROOT = Path(__file__).resolve().parents[1]
SECRET = "siq-owner." + "a" * 43
FEEDBACK = "b" * 43
NOW = datetime(2026, 12, 9, 12, tzinfo=UTC)
STATUS = "/v1/dashboard/status"


def owner_sessions(clock=lambda: 0):
    return OwnerSessions(sha256(SECRET.encode()).digest(), clock=clock)


def client_for(**options):
    return TestClient(
        create_dashboard_app(ROOT, owner_sessions(), **options),
        base_url="http://127.0.0.1",
    )


def sign_in(client):
    result = client.post(SESSION, json={"secret": SECRET})
    assert result.status_code == 200
    assert result.headers["cache-control"] == "no-store"
    return {"Authorization": f"Bearer {result.json()['token']}"}


def population(no_evidence=4, with_evidence=4):
    return tuple(
        (uuid4(), uuid4(), index < no_evidence)
        for index in range(no_evidence + with_evidence)
    )


@pytest.fixture
def guard(tmp_path):
    gate = CohortReleaseGuard(
        tmp_path / "release.sqlite", tmp_path / "checkpoint", b"a" * 32, uuid4()
    )
    gate.initialize(NOW - timedelta(days=14))
    return gate


def reopen(gate):
    return CohortReleaseGuard(gate.database, gate.witness, gate.key, gate.domain)


def test_owner_endpoints_reject_feedback_capabilities_and_arbitrary_windows(caplog):
    with client_for(now=lambda: NOW) as client:
        for path in (
            STATUS,
            OPERATIONS,
            "/v1/dashboard/corpus",
            "/v1/dashboard/evaluation",
        ):
            assert client.get(path).status_code == 401
            assert (
                client.get(
                    path, headers={"Authorization": f"Bearer {FEEDBACK}"}
                ).status_code
                == 401
            )
        assert client.post(SESSION, json={"secret": FEEDBACK}).status_code == 401
        headers = sign_in(client)
        assert client.get(STATUS, headers=headers).json()["persistence"] == "disabled"
        assert client.get(OPERATIONS, headers=headers).json()["state"] == "disabled"
        assert (
            client.get(f"{OPERATIONS}?week=2026-11-30", headers=headers).status_code
            == 400
        )
        assert (
            client.get(
                f"{OPERATIONS}?start=2026-11-29&end=2026-12-07", headers=headers
            ).status_code
            == 400
        )
        assert (
            client.get(f"{OPERATIONS}/observation", headers=headers).status_code == 404
        )
        assert (
            client.get("/v1/dashboard/evaluation", headers=headers).json()[
                "runtime_generation"
            ]
            == "disabled"
        )
        assert (
            client.get("/v1/dashboard/corpus", headers=headers).json()["articles"]
            == 152
        )
        assert (
            client.get(
                STATUS, headers={**headers, "Origin": "http://other.invalid"}
            ).status_code
            == 403
        )
        assert (
            client.get(STATUS, headers={**headers, "Host": "other.invalid"}).status_code
            == 400
        )
        assert client.delete(SESSION, headers=headers).status_code == 204
        assert client.get(STATUS, headers=headers).status_code == 401
    for private in (SECRET, FEEDBACK, headers["Authorization"]):
        assert private not in caplog.text


def test_login_body_limits_and_global_rate_limit():
    with client_for() as client:
        assert client.post(SESSION, content=b"secret").status_code == 415
        assert client.post(SESSION, json={"secret": "a" * 300}).status_code == 413
        assert (
            client.post(SESSION, json={"secret": SECRET, "scope": "other"}).status_code
            == 400
        )
        oversized = client.post(
            SESSION,
            content=iter([b" " * 200, b" " * 200]),
            headers={"Content-Type": "application/json"},
        )
        assert oversized.status_code == 413
        for _ in range(5):
            assert client.post(SESSION, json={"secret": FEEDBACK}).status_code == 401
        limited = client.post(SESSION, json={"secret": SECRET})
        assert (limited.status_code, limited.headers["Retry-After"]) == (429, "60")


@pytest.mark.parametrize(
    ("header", "status"),
    [
        ({"Content-Encoding": "gzip"}, 415),
        ({"Content-Length": "-1"}, 400),
    ],
)
def test_dashboard_login_rejects_unsafe_transport_before_authentication(header, status):
    with client_for() as client:
        for _ in range(6):
            response = client.post(SESSION, json={"secret": SECRET}, headers=header)
            assert response.status_code == status
            assert response.json() == {"detail": "invalid_login_request"}
            assert response.headers["cache-control"] == "no-store"
        sign_in(client)


def test_dashboard_refuses_partial_operational_wiring(guard):
    with pytest.raises(ValueError, match="requires both reader and release guard"):
        create_dashboard_app(ROOT, owner_sessions(), guard=guard)
    with pytest.raises(ValueError, match="requires both reader and release guard"):
        create_dashboard_app(ROOT, owner_sessions(), snapshot=lambda _: None)


def test_privacy_guard_cannot_reinitialize_with_an_existing_witness(guard, tmp_path):
    original = guard.witness.read_bytes()
    replacement = tmp_path / "replacement.sqlite"
    new_guard = CohortReleaseGuard(replacement, guard.witness, guard.key, guard.domain)
    with pytest.raises(FileExistsError, match="witness already exists"):
        new_guard.initialize(NOW)
    assert not replacement.exists()
    assert guard.witness.read_bytes() == original


def test_privacy_guard_requires_distinct_files_and_a_full_length_key(tmp_path):
    database = tmp_path / "release.sqlite"
    witness = tmp_path / "witness"
    for candidate, key in ((database, b"a" * 32), (witness, b"a" * 31)):
        with pytest.raises(ValueError, match="invalid dashboard release guard"):
            CohortReleaseGuard(database, candidate, key, uuid4())
    assert list(tmp_path.iterdir()) == []


def test_login_rate_recovers_and_sessions_expire_and_are_bounded():
    moment = 0
    sessions = owner_sessions(clock=lambda: moment)
    issued = [sessions.login(SECRET) for _ in range(5)]
    with pytest.raises(AuthenticationDenied):
        sessions.require(issued[0])
    moment = 60
    token = sessions.login(SECRET)
    for moment in (359, 658, 957):
        sessions.require(token)
    moment = 960
    with pytest.raises(AuthenticationDenied):
        sessions.require(token)
    idle = sessions.login(SECRET)
    moment += 300
    with pytest.raises(AuthenticationDenied):
        sessions.require(idle)
    with pytest.raises(AuthenticationDenied):
        owner_sessions().require(issued[-1])


def test_first_withholding_survives_restart_and_no_fallback_during_grace(guard):
    low = population(2, 6)
    healthy = population()
    assert guard.release(NOW, lambda _: CohortSnapshot(NOW, low)).state == "suppressed"
    assert (
        reopen(guard).release(NOW, lambda _: CohortSnapshot(NOW, healthy)).state
        == "suppressed"
    )
    grace = datetime(2026, 12, 14, 23, 59, tzinfo=UTC)

    def unexpected(_):
        pytest.fail("grace period must not read a cohort")

    assert guard.release(grace, unexpected).state == "suppressed"


def test_deletion_and_expiry_withdraw_without_alternate_numeric_result(guard):
    original = population()
    initial = guard.release(NOW, lambda _: CohortSnapshot(NOW, original))
    assert (initial.value.numerator, initial.value.denominator) == (4, 8)
    assert (
        reopen(guard).release(NOW, lambda _: CohortSnapshot(NOW, original[::-1]))
        == initial
    )
    # Replacing one observation while preserving the exact counts is still a change.
    changed = original[:-1] + ((uuid4(), uuid4(), False),)
    assert guard.release(NOW, lambda _: CohortSnapshot(NOW, changed)).value is None
    assert (
        reopen(guard).release(NOW, lambda _: CohortSnapshot(NOW, original)).value
        is None
    )
    next_week = NOW + timedelta(days=7)
    assert (
        guard.release(next_week, lambda _: CohortSnapshot(next_week, original)).state
        == "visible"
    )
    assert (
        guard.release(
            next_week, lambda _: CohortSnapshot(next_week, original[1:])
        ).state
        == "suppressed"
    )
    assert (
        guard.release(NOW, lambda _: pytest.fail("no past window allowed")).value
        is None
    )


def test_concurrent_first_disclosure_has_at_most_one_numeric_result(guard):
    first, second = population(4, 4), population(3, 4)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(
            pool.map(
                lambda members: reopen(guard).release(
                    NOW, lambda _: CohortSnapshot(NOW, members)
                ),
                (first, second),
            )
        )
    assert sorted(result.state for result in results) == ["suppressed", "visible"]


def test_older_ledger_backup_and_database_restore_cannot_reissue_counts(
    guard, tmp_path
):
    original = population()
    assert (
        guard.release(NOW, lambda _: CohortSnapshot(NOW, original)).state == "visible"
    )
    backup = tmp_path / "old.sqlite"
    shutil.copyfile(guard.database, backup)
    old_witness = guard.witness.read_bytes()
    assert (
        guard.release(NOW, lambda _: CohortSnapshot(NOW, original[:-1])).state
        == "suppressed"
    )
    with sqlite3.connect(guard.database) as db:
        row = db.execute("SELECT state,mark FROM guard").fetchone()
        assert row == ("withheld", "")
    # Restoring source rows alone cannot resurrect a withdrawn cohort.
    assert (
        reopen(guard).release(NOW, lambda _: CohortSnapshot(NOW, original)).state
        == "suppressed"
    )
    current = tmp_path / "current.sqlite"
    shutil.copyfile(guard.database, current)
    shutil.copyfile(backup, guard.database)
    with pytest.raises(DashboardUnavailable):
        reopen(guard).release(NOW, lambda _: CohortSnapshot(NOW, original))
    shutil.copyfile(current, guard.database)
    guard.witness.write_bytes(old_witness)
    with pytest.raises(DashboardUnavailable):
        reopen(guard).release(NOW, lambda _: CohortSnapshot(NOW, original))
    recovery = CohortReleaseGuard(
        tmp_path / "recovered.sqlite",
        tmp_path / "recovered-checkpoint",
        guard.key,
        guard.domain,
    )
    recovery.initialize(NOW)
    next_week = NOW + timedelta(days=7)
    for when in (NOW, next_week):
        assert (
            recovery.release(when, lambda _: pytest.fail("burned recovery week")).value
            is None
        )


@pytest.mark.parametrize("loss", ["database", "witness", "wrong-key", "crash"])
def test_guard_state_loss_and_interrupted_publication_fail_closed(
    guard, loss, monkeypatch
):
    def loader(_):
        return CohortSnapshot(NOW, population())

    if loss == "database":
        guard.database.unlink()
    elif loss == "witness":
        guard.witness.unlink()
    elif loss == "wrong-key":
        guard.key = b"x" * 32
    else:
        publish = guard._update_witness

        def interrupted(row):
            publish(row)
            raise OSError("simulated interruption before SQLite commit")

        monkeypatch.setattr(guard, "_update_witness", interrupted)
        with pytest.raises(DashboardUnavailable):
            guard.release(NOW, loader)
    with pytest.raises(DashboardUnavailable):
        reopen(guard).release(NOW, loader)


def test_database_failures_and_denied_binding_never_expose_counts(guard, caplog):
    population_rows = population()
    mode = "healthy"

    def load(_):
        if mode == "offline":
            raise DashboardUnavailable("synthetic private adapter error")
        if mode == "denied":
            raise DashboardAccessDenied("synthetic private owner identifier")
        return CohortSnapshot(NOW, population_rows)

    with client_for(guard=guard, snapshot=load, now=lambda: NOW) as client:
        headers = sign_in(client)
        assert client.get(OPERATIONS, headers=headers).json()["value"] == {
            "numerator": 4,
            "denominator": 8,
        }
        mode = "offline"
        failed = client.get(OPERATIONS, headers=headers)
        assert failed.json()["state"] == "unavailable"
        assert "value" not in failed.json() and "numerator" not in failed.text
        mode = "healthy"
        assert client.get(OPERATIONS, headers=headers).json()["value"] == {
            "numerator": 4,
            "denominator": 8,
        }
        mode = "denied"
        assert client.get(OPERATIONS, headers=headers).status_code == 403
        mode = "healthy"
        population_rows = population_rows[:-1]
        withdrawn = client.get(OPERATIONS, headers=headers)
        assert withdrawn.json()["state"] == "suppressed"
        assert "value" not in withdrawn.json() and "denominator" not in withdrawn.text
    assert "synthetic private" not in caplog.text


def test_timeout_preserves_single_worker_and_returns_no_counts(guard):
    entered, resume = Event(), Event()
    calls = 0

    def load(_):
        nonlocal calls
        calls += 1
        entered.set()
        resume.wait(3)
        return CohortSnapshot(NOW, population())

    with client_for(
        guard=guard, snapshot=load, now=lambda: NOW, deadline=0.05
    ) as client:
        headers = sign_in(client)
        try:
            failed = client.get(OPERATIONS, headers=headers).json()
            assert failed["state"] == "unavailable" and "value" not in failed
            assert entered.wait(1)
            failed = client.get(OPERATIONS, headers=headers).json()
            assert failed["state"] == "unavailable" and "value" not in failed
            assert calls == 1
        finally:
            resume.set()


def test_logout_during_snapshot_prevents_delivery(guard):
    entered, resume = Event(), Event()
    members = population()

    def load(_):
        entered.set()
        assert resume.wait(2)
        return CohortSnapshot(NOW, members)

    with client_for(guard=guard, snapshot=load, now=lambda: NOW) as client:
        headers = sign_in(client)
        with ThreadPoolExecutor(max_workers=1) as callers:
            pending = callers.submit(client.get, OPERATIONS, headers=headers)
            try:
                assert entered.wait(1)
                assert client.delete(SESSION, headers=headers).status_code == 204
            finally:
                resume.set()
            response = pending.result(timeout=3)
            assert response.status_code == 401
            assert "numerator" not in response.text


def test_stale_duplicate_and_oversized_snapshots_do_not_record_first_decision(guard):
    members = population()
    for snapshot in (
        CohortSnapshot(NOW - timedelta(seconds=6), members),
        CohortSnapshot(NOW, members + (members[0],)),
        CohortSnapshot(NOW, members * 1300),
    ):
        with pytest.raises(DashboardUnavailable):
            guard.release(NOW, lambda _: snapshot)
    assert guard.release(NOW, lambda _: CohortSnapshot(NOW, members)).state == "visible"
