"""Explicitly opt in against a dedicated, empty native test database."""

import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from getpass import getpass
from pathlib import Path
from uuid import uuid4

import pytest

from supportiq.persistence import InvalidCapability, RecordConflict, UnknownEvidence
from supportiq.schemas.persistence import EvaluationRecord, Feedback, Observation

pytestmark = pytest.mark.skipif(
    "SUPPORTIQ_TEST_PG_BIN" not in os.environ,
    reason="requires an isolated native PostgreSQL trial cluster",
)

DB = "supportiq_phase2_test"
SCRIPTS = Path(__file__).resolve().parents[1] / "migrations" / "postgresql"
RELEASE = f"cf-{'a' * 64}"
PROFILE = "b" * 64


@pytest.fixture(scope="module")
def trial():
    from sqlalchemy import text

    from supportiq.postgres import local_engine, migrate

    port = int(os.environ["SUPPORTIQ_TEST_PG_PORT"])
    if port == 5432:
        pytest.fail("test cluster cannot use the default PostgreSQL port")
    passwords = {
        role: os.environ.get(f"SUPPORTIQ_TEST_PASSWORD_{role.upper()}")
        or getpass(f"Synthetic {role} password: ")
        for role in ("postgres", "supportiq_migrate", "supportiq_app")
    }
    engines = {
        role: local_engine(role, password, database=DB, port=port)
        for role, password in passwords.items()
    }
    owner = engines["supportiq_migrate"]
    try:
        with owner.connect() as conn:
            assert conn.scalar(text("SELECT inet_server_addr()::text")) in (
                "127.0.0.1",
                "127.0.0.1/32",
            )
            assert conn.scalar(text("SHOW password_encryption")) == "scram-sha-256"
            assert (
                conn.scalar(text("SELECT to_regclass('supportiq.alembic_version')"))
                is None
            )
        migrate(owner, SCRIPTS)
        yield engines, passwords, port
    finally:
        for engine in engines.values():
            engine.dispose()


def observation(*citations):
    return Observation(
        observation_id=uuid4(),
        release_id=RELEASE,
        profile_sha256=PROFILE,
        language="ar-jo",
        latency_ms=55,
        citations=citations,
        unanswered_reason=None if citations else "no_eligible_evidence",
    )


def feedback(item, citation=None):
    return Feedback(
        feedback_id=uuid4(),
        observation_id=item.observation_id,
        code="missing_detail",
        citation=citation,
    )


def test_upgrade_downgrade_and_reupgrade(trial):
    from sqlalchemy import text

    from supportiq.postgres import migrate

    engines, _, _ = trial
    owner = engines["supportiq_migrate"]
    # Run rollback on an isolated schema transaction before any fixtures are written.
    try:
        migrate(owner, SCRIPTS, downgrade=True)
        with owner.connect() as conn:
            assert (
                conn.scalar(text("SELECT to_regclass('supportiq.observation')")) is None
            )
            assert (
                conn.scalar(text("SELECT count(*) FROM supportiq.alembic_version")) == 0
            )
    finally:
        migrate(owner, SCRIPTS)


def test_concurrent_writes_scope_citations_and_rollback(trial):
    from sqlalchemy import text
    from sqlalchemy.exc import DBAPIError, IntegrityError

    from supportiq.postgres import PostgresOperationalRepository

    engines, _, _ = trial
    app, owner = engines["supportiq_app"], engines["supportiq_migrate"]
    repo = PostgresOperationalRepository(app)
    scope, other = uuid4(), uuid4()
    item = observation("chunk-a", "chunk-b")
    signal = feedback(item, "chunk-a")
    with ThreadPoolExecutor(2) as pool:
        assert (
            list(pool.map(lambda _: repo.record_observation(scope, item), range(8)))
            == [item.observation_id] * 8
        )
        assert (
            list(pool.map(lambda _: repo.record_feedback(scope, signal), range(8)))
            == [signal.feedback_id] * 8
        )
    with pytest.raises(RecordConflict):
        repo.record_observation(scope, item.model_copy(update={"latency_ms": 99}))
    with pytest.raises(RecordConflict):
        repo.record_feedback(
            scope, signal.model_copy(update={"code": "wrong_language"})
        )
    with pytest.raises(UnknownEvidence):
        repo.record_feedback(other, signal)
    with pytest.raises(UnknownEvidence):
        repo.record_feedback(scope, feedback(item, "outside-this-observation"))
    # Inject a record that bypassed domain validation to exercise SQL rollback.
    malformed = observation("once").model_copy(update={"citations": ("once", "once")})
    with pytest.raises(IntegrityError):
        repo.record_observation(scope, malformed)
    with app.connect() as conn:
        assert conn.scalar(text("SELECT count(*) FROM supportiq.observation")) == 0
        conn.execute(
            text("SELECT set_config('supportiq.scope', :scope, true)"),
            {"scope": str(scope)},
        )
        assert conn.scalar(text("SELECT count(*) FROM supportiq.observation")) == 1
        conn.rollback()
        assert conn.scalar(text("SELECT count(*) FROM supportiq.observation")) == 0
    for forbidden in (
        "CREATE TABLE supportiq.nope(i int)",
        "DELETE FROM supportiq.observation",
        "UPDATE supportiq.feedback SET code='useful'",
        "SET ROLE supportiq_migrate",
    ):
        with pytest.raises(DBAPIError) as exc, app.begin() as conn:
            conn.execute(text(forbidden))
        assert exc.value.orig.sqlstate == "42501"
    with owner.connect() as conn:
        assert conn.execute(
            text(
                "SELECT chunk_id FROM supportiq.citation WHERE scope=:scope ORDER BY rank"
            ),
            {"scope": scope},
        ).scalars().all() == ["chunk-a", "chunk-b"]
        assert (
            conn.scalar(
                text("SELECT count(*) FROM supportiq.feedback WHERE scope=:scope"),
                {"scope": scope},
            )
            == 1
        )


def test_retention_boundaries_and_explicit_deletion(trial):
    from sqlalchemy import text

    from supportiq.postgres import (
        PostgresOperationalRepository,
        PostgresRetentionRepository,
    )

    engines, _, _ = trial
    owner = engines["supportiq_migrate"]
    repo = PostgresOperationalRepository(engines["supportiq_app"])
    retention = PostgresRetentionRepository(owner)
    scope = uuid4()
    item, unanswered = observation("delivered-x"), observation()
    tracked, expired = feedback(item, "delivered-x"), feedback(item)
    repo.record_observation(scope, item)
    repo.record_observation(scope, unanswered)
    for row in (tracked, expired):
        repo.record_feedback(scope, row)
    now = datetime.now(UTC)
    with owner.begin() as conn:
        conn.execute(
            text("UPDATE supportiq.observation SET created_at=:ts WHERE scope=:scope"),
            {"ts": now - timedelta(days=30), "scope": scope},
        )
        conn.execute(
            text(
                "UPDATE supportiq.feedback SET created_at=:ts WHERE scope=:scope AND id=:id"
            ),
            {"ts": now - timedelta(days=90), "scope": scope, "id": expired.feedback_id},
        )
    with pytest.raises(UnknownEvidence):
        repo.record_feedback(scope, feedback(item))
    with pytest.raises(ValueError, match="timezone-aware"):
        retention.purge(now.replace(tzinfo=None))
    assert retention.purge(now) == (2, 1)
    assert repo.record_feedback(scope, tracked) == tracked.feedback_id
    with owner.connect() as conn:
        assert conn.execute(
            text(
                "SELECT observation_id,chunk_id FROM supportiq.feedback WHERE scope=:scope"
            ),
            {"scope": scope},
        ).one() == (None, None)
        assert (
            conn.scalar(
                text("SELECT count(*) FROM supportiq.unanswered WHERE scope=:scope"),
                {"scope": scope},
            )
            == 0
        )
    assert retention.delete_feedback(scope, tracked.feedback_id)
    assert not retention.delete_feedback(scope, tracked.feedback_id)

    repo.record_observation(scope, item)
    repo.record_feedback(scope, tracked)
    assert not retention.delete_observation(uuid4(), item.observation_id)
    assert retention.delete_observation(scope, item.observation_id)
    assert not retention.delete_feedback(scope, tracked.feedback_id)
    repo.record_observation(scope, unanswered)
    retention.delete_scope(scope)
    assert not retention.delete_observation(scope, unanswered.observation_id)


def test_evaluation_identity_and_disposable_backup_restore(trial, tmp_path):
    from sqlalchemy import text

    from supportiq.postgres import PostgresOperationalRepository, local_engine

    engines, passwords, port = trial
    repo = PostgresOperationalRepository(engines["supportiq_app"])
    row = EvaluationRecord(
        receipt_sha256="c" * 64,
        benchmark_sha256="d" * 64,
        release_id=RELEASE,
        profile_sha256=PROFILE,
        scorer_sha256="e" * 64,
        mlflow_run_id="a" * 32,
    )
    assert (
        repo.record_evaluation(row) == repo.record_evaluation(row) == row.receipt_sha256
    )
    with pytest.raises(RecordConflict):
        repo.record_evaluation(row.model_copy(update={"receipt_sha256": "f" * 64}))

    scope = uuid4()
    item = observation("restore-chunk")
    grant_hash = "c" * 64
    repo.issue_feedback_observation(
        scope, item, grant_hash, datetime.now(UTC) + timedelta(minutes=10)
    )
    repo.submit_capability_feedback(grant_hash, "useful", "restore-chunk")
    tools = Path(os.environ["SUPPORTIQ_TEST_PG_BIN"])
    binary_suffix = ".exe" if os.name == "nt" else ""
    snapshot = tmp_path / "synthetic.dump"
    restored_db = f"supportiq_restore_{uuid4().hex}"

    def run(tool, *args):
        subprocess.run(
            [
                str(tools / (tool + binary_suffix)),
                "-h",
                "127.0.0.1",
                "-p",
                str(port),
                "-U",
                "postgres",
                "-w",
                *args,
            ],
            env={**os.environ, "PGPASSWORD": passwords["postgres"]},
            check=True,
            capture_output=True,
            timeout=60,
        )

    def snapshot_rows(engine):
        with engine.connect() as conn:
            return {
                table: conn.execute(
                    text(
                        f"SELECT to_jsonb(t)::text FROM supportiq.{table} t ORDER BY 1"
                    )
                )
                .scalars()
                .all()
                for table in (
                    "observation",
                    "citation",
                    "feedback",
                    "feedback_capability",
                    "unanswered",
                    "evaluation",
                    "alembic_version",
                )
            }

    run("pg_dump", "--format=custom", "--schema=supportiq", "--file", str(snapshot), DB)
    run("createdb", restored_db)
    try:
        run(
            "pg_restore",
            "--exit-on-error",
            "--single-transaction",
            "--dbname",
            restored_db,
            str(snapshot),
        )
        restored = local_engine(
            "supportiq_migrate",
            passwords["supportiq_migrate"],
            database=restored_db,
            port=port,
        )
        restored_app = local_engine(
            "supportiq_app", passwords["supportiq_app"], database=restored_db, port=port
        )
        try:
            assert snapshot_rows(restored) == snapshot_rows(
                engines["supportiq_migrate"]
            )
            with restored_app.connect() as conn:
                assert (
                    conn.scalar(text("SELECT count(*) FROM supportiq.observation")) == 0
                )
            assert (
                PostgresOperationalRepository(restored_app).record_evaluation(row)
                == row.receipt_sha256
            )
            PostgresOperationalRepository(restored_app).submit_capability_feedback(
                grant_hash, "useful", "restore-chunk"
            )
        finally:
            restored.dispose()
            restored_app.dispose()
    finally:
        run("dropdb", restored_db)


def test_capability_authorization_idempotency_expiry_and_revocation(trial):
    from sqlalchemy import text
    from sqlalchemy.exc import IntegrityError

    from supportiq.postgres import (
        PostgresOperationalRepository,
        PostgresRetentionRepository,
    )

    engines, _, _ = trial
    owner = engines["supportiq_migrate"]
    app = engines["supportiq_app"]
    repository = PostgresOperationalRepository(app)
    retention = PostgresRetentionRepository(owner)
    scope, other_scope = uuid4(), uuid4()
    item, other, rolled_back = (
        observation("mine"),
        observation("other-scope"),
        observation(),
    )
    grant, other_grant = "1" * 64, "2" * 64
    expires = datetime.now(UTC) + timedelta(minutes=10)
    repository.issue_feedback_observation(scope, item, grant, expires)
    repository.issue_feedback_observation(other_scope, other, other_grant, expires)
    with pytest.raises(IntegrityError):
        repository.issue_feedback_observation(uuid4(), rolled_back, grant, expires)
    with owner.connect() as conn:
        assert (
            conn.scalar(
                text("SELECT count(*) FROM supportiq.observation WHERE id=:id"),
                {"id": rolled_back.observation_id},
            )
            == 0
        )
    with app.connect() as conn:
        assert (
            conn.scalar(text("SELECT count(*) FROM supportiq.feedback_capability")) == 0
        )
    with pytest.raises(InvalidCapability):
        repository.submit_capability_feedback("3" * 64, "useful", None)
    with pytest.raises(UnknownEvidence):
        repository.submit_capability_feedback(grant, "useful", "other-scope")
    with ThreadPoolExecutor(2) as pool:
        list(
            pool.map(
                lambda _: repository.submit_capability_feedback(
                    grant, "useful", "mine"
                ),
                range(8),
            )
        )
    with pytest.raises(RecordConflict):
        repository.submit_capability_feedback(grant, "missing_detail", "mine")
    with owner.connect() as conn:
        assert (
            conn.scalar(
                text("SELECT count(*) FROM supportiq.feedback WHERE scope=:scope"),
                {"scope": scope},
            )
            == 1
        )
    assert retention.delete_feedback(scope, item.observation_id)
    with pytest.raises(InvalidCapability):
        repository.submit_capability_feedback(grant, "useful", "mine")

    now = datetime.now(UTC)
    with owner.begin() as conn:
        conn.execute(
            text(
                "UPDATE supportiq.feedback_capability SET expires_at=:now WHERE digest=:digest"
            ),
            {"now": now, "digest": other_grant},
        )
    with pytest.raises(InvalidCapability):
        repository.submit_capability_feedback(other_grant, "useful", "other-scope")
    assert retention.purge(now) == (0, 0)
    with owner.connect() as conn:
        assert (
            conn.scalar(
                text(
                    "SELECT count(*) FROM supportiq.feedback_capability WHERE digest=:digest"
                ),
                {"digest": other_grant},
            )
            == 0
        )


def test_scope_and_observation_deletion_revoke_capabilities(trial):
    from supportiq.postgres import (
        PostgresOperationalRepository,
        PostgresRetentionRepository,
    )

    engines, _, _ = trial
    repository = PostgresOperationalRepository(engines["supportiq_app"])
    retention = PostgresRetentionRepository(engines["supportiq_migrate"])
    expires = datetime.now(UTC) + timedelta(minutes=10)
    for choice, digest in (("observation", "4" * 64), ("scope", "5" * 64)):
        scope, item = uuid4(), observation("chunk")
        repository.issue_feedback_observation(scope, item, digest, expires)
        if choice == "observation":
            assert retention.delete_observation(scope, item.observation_id)
        else:
            retention.delete_scope(scope)
        with pytest.raises(InvalidCapability):
            repository.submit_capability_feedback(digest, "useful", "chunk")
