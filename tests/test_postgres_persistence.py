"""Explicitly opt in against a dedicated, empty native test database."""

import os
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from getpass import getpass
from hashlib import sha256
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


def test_dashboard_read_role_and_migration_rollback(trial):
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import text
    from sqlalchemy.exc import DBAPIError

    from supportiq.dashboard_release import DashboardAccessDenied, closed_cohort
    from supportiq.postgres import PostgresOperationalRepository, local_engine, migrate
    from supportiq.postgres_dashboard import PostgresDashboardReader
    from supportiq.schemas.knowledge_gap import OwnerReviewContext

    engines, _, port = trial
    admin, app = engines["supportiq_migrate"], engines["supportiq_app"]
    password = os.environ.get("SUPPORTIQ_TEST_PASSWORD_SUPPORTIQ_DASHBOARD") or getpass(
        "Synthetic supportiq_dashboard password: "
    )
    engine = local_engine("supportiq_dashboard", password, database=DB, port=port)
    principal = OwnerReviewContext(
        schema_version=1, owner_id=uuid4(), review_domain_id=uuid4()
    )
    cohort = closed_cohort(datetime.now(UTC))
    scope, record = uuid4(), observation()
    PostgresOperationalRepository(app).record_observation(scope, record)
    try:
        with admin.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO supportiq.review_owner(owner_id,domain_id) VALUES(:owner,:domain)"
                ),
                {"owner": principal.owner_id, "domain": principal.review_domain_id},
            )
            conn.execute(
                text(
                    "UPDATE supportiq.observation SET created_at=:day WHERE scope=:scope"
                ),
                {
                    "day": datetime.combine(
                        cohort.week_start_utc, datetime.min.time(), UTC
                    ),
                    "scope": scope,
                },
            )
        reader = PostgresDashboardReader(engine, principal)
        assert reader(cohort).members == ((scope, record.observation_id, True),)
        with engine.connect() as conn:
            assert conn.scalar(text("SHOW default_transaction_read_only")) == "on"
        with pytest.raises(DashboardAccessDenied):
            PostgresDashboardReader(
                engine, principal.model_copy(update={"review_domain_id": uuid4()})
            )(cohort)

        for denied in (
            "SELECT * FROM supportiq.observation",
            "SELECT * FROM supportiq.citation",
            "SELECT * FROM supportiq.feedback",
            "SELECT * FROM supportiq.feedback_capability",
            "SELECT * FROM supportiq.review_signals",
            "SELECT * FROM supportiq.review_case",
            "SELECT * FROM supportiq.evaluation",
            "DELETE FROM supportiq.dashboard_owner",
            "CREATE TEMP TABLE dashboard_private_test(id int)",
            "CREATE TABLE public.dashboard_private_test(id int)",
            "SET ROLE supportiq_reviewer",
        ):
            # Explicitly disable the role's default read-only setting for this
            # transaction to exercise the underlying PostgreSQL privilege boundary.
            with pytest.raises(DBAPIError) as error, engine.begin() as conn:
                conn.execute(text("SET TRANSACTION READ WRITE"))
                conn.execute(text(denied))
            assert error.value.orig.sqlstate == "42501"
        with pytest.raises(DBAPIError), app.begin() as conn:
            conn.execute(text("SELECT * FROM supportiq.dashboard_population"))

        cfg = Config()
        cfg.set_main_option(
            "script_location", str(SCRIPTS.resolve()).replace("%", "%%")
        )
        with admin.begin() as conn:
            cfg.attributes["connection"] = conn
            command.downgrade(cfg, "0003_owner_review")
            assert (
                conn.scalar(
                    text("SELECT to_regclass('supportiq.dashboard_population')")
                )
                is None
            )
            assert (
                conn.scalar(
                    text(
                        "SELECT count(*) FROM supportiq.observation WHERE scope=:scope"
                    ),
                    {"scope": scope},
                )
                == 1
            )
            assert (
                conn.scalar(text("SELECT owner_id FROM supportiq.review_owner"))
                == principal.owner_id
            )
        with pytest.raises(DashboardAccessDenied):
            reader(cohort)
        migrate(admin, SCRIPTS)
        assert reader(cohort).members == ((scope, record.observation_id, True),)
    finally:
        engine.dispose()
        with admin.begin() as conn:
            conn.execute(text("DELETE FROM supportiq.review_owner"))
            conn.execute(
                text("DELETE FROM supportiq.observation WHERE scope=:scope"),
                {"scope": scope},
            )


def test_conversation_monitor(trial):
    from sqlalchemy import text
    from sqlalchemy.exc import DBAPIError

    from supportiq.postgres import (
        PostgresOperationalRepository,
        PostgresRetentionRepository,
        local_engine,
    )
    from supportiq.postgres_review import PostgresOwnerReview
    from supportiq.schemas.knowledge_gap import OwnerReviewContext

    engines, _, port = trial
    app, admin = engines["supportiq_app"], engines["supportiq_migrate"]
    role = "supportiq_reviewer"
    reviewer = local_engine(
        role,
        os.environ.get("SUPPORTIQ_TEST_PASSWORD_SUPPORTIQ_REVIEWER")
        or getpass("Reviewer password: "),
        database=DB,
        port=port,
    )
    read = PostgresOwnerReview(reviewer, lambda _: {})
    principal = OwnerReviewContext(
        schema_version=1, owner_id=uuid4(), review_domain_id=uuid4()
    )
    scope = uuid4()
    store = PostgresOperationalRepository(app)
    maintenance = PostgresRetentionRepository(admin)
    try:
        with admin.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO supportiq.review_owner(owner_id,domain_id) VALUES (:o,:d)"
                ),
                dict(o=principal.owner_id, d=principal.review_domain_id),
            )
        store.record_chat_event(scope, "greeting", "en", 0)
        item = observation("a")
        store.record_observation(scope, item)
        store.record_feedback(scope, feedback(item, "a"))
        empty = observation()
        store.record_observation(scope, empty)
        store.record_chat_event(scope, "busy", "mixed", 2)
        store.record_chat_event(scope, "resolved", "und", 0)
        row = next(r for r in read.conversations(principal).rows if r.scope == scope)
        assert (
            row.turns,
            row.searches,
            row.empty_count,
            row.latency_ms,
            row.votes,
            row.useful,
        ) == (4, 2, 1, 55, 1, 0)
        assert (
            row.failures == ["busy"]
            and row.feedback == ["missing_detail"]
            and row.resolved
        )
        assert (
            row.responses == 3
            and row.latest_signal == empty.observation_id
            and set(row.languages) == {"en", "ar-jo", "mixed"}
            and row.updated >= row.started
        )
        with pytest.raises(PermissionError):
            read.conversations(
                principal.model_copy(update={"review_domain_id": uuid4()})
            )
        with pytest.raises(DBAPIError), app.begin() as conn:
            conn.execute(text("SELECT * FROM supportiq.review_conversations"))
        with pytest.raises(DBAPIError):
            store.record_chat_event(scope, "private text", "en", 1)
        maintenance.delete_scope(scope)
        assert not any(r.scope == scope for r in read.conversations(principal).rows)
    finally:
        reviewer.dispose()
        with admin.begin() as conn:
            conn.execute(text("DELETE FROM supportiq.review_owner"))


def test_conversation_event_maintenance(trial):
    from sqlalchemy import text
    from sqlalchemy.exc import DBAPIError

    from supportiq.postgres import (
        PostgresOperationalRepository,
        PostgresRetentionRepository,
        _lock_operational_writes,
    )

    engines, _, _ = trial
    admin, app = engines["supportiq_migrate"], engines["supportiq_app"]
    scope = uuid4()
    store = PostgresOperationalRepository(app)
    with admin.begin() as owner:
        _lock_operational_writes(owner)
        with pytest.raises(DBAPIError) as blocked, app.begin() as writer:
            writer.execute(text("SET LOCAL lock_timeout = '150ms'"))
            writer.execute(
                text("LOCK TABLE supportiq.conversation_event IN ROW EXCLUSIVE MODE")
            )
        assert blocked.value.orig.sqlstate == "55P03"
    store.record_chat_event(scope, "greeting", "ar", 0)
    store.record_chat_event(scope, "resolved", "und", 0)
    now = datetime.now(UTC)
    with admin.begin() as conn:
        conn.execute(
            text("""
            UPDATE supportiq.conversation_event SET created_at=:boundary
            WHERE scope=:scope AND kind='greeting'
        """),
            {"boundary": now - timedelta(days=30), "scope": scope},
        )
    retention = PostgresRetentionRepository(admin)
    retention.purge(now)
    with admin.connect() as conn:
        assert conn.scalars(
            text("SELECT kind FROM supportiq.conversation_event WHERE scope=:scope"),
            {"scope": scope},
        ).all() == ["resolved"]
    retention.delete_scope(scope)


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

    from supportiq.persistence import GrantPersistenceError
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
    with pytest.raises(GrantPersistenceError) as rejected:
        repository.issue_feedback_observation(uuid4(), rolled_back, grant, expires)
    assert rejected.value.outcome == "transaction_failure"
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


def test_owner_review_rollback_and_grants(trial):
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import text
    from sqlalchemy.exc import DBAPIError

    from supportiq.postgres import (
        PostgresOperationalRepository,
        PostgresRetentionRepository,
        local_engine,
        migrate,
    )
    from supportiq.postgres_review import PostgresOwnerReview
    from supportiq.review import ObservationRef, ReviewConflict
    from supportiq.schemas.knowledge_gap import OwnerReviewContext

    engines, _, port = trial
    app, admin = engines["supportiq_app"], engines["supportiq_migrate"]
    password = os.environ.get("SUPPORTIQ_TEST_PASSWORD_SUPPORTIQ_REVIEWER") or getpass(
        "Synthetic supportiq_reviewer password: "
    )
    viewer = local_engine("supportiq_reviewer", password, database=DB, port=port)
    owner = OwnerReviewContext(
        schema_version=1, owner_id=uuid4(), review_domain_id=uuid4()
    )
    scope, item = uuid4(), observation("rollback-chunk")
    grant_hash = "e" * 64
    operational = PostgresOperationalRepository(app)
    operational.issue_feedback_observation(
        scope, item, grant_hash, datetime.now(UTC) + timedelta(minutes=10)
    )
    operational.submit_capability_feedback(
        grant_hash, "missing_detail", "rollback-chunk"
    )

    try:
        for engine, statement in (
            (app, "SELECT * FROM supportiq.review_signals"),
            (
                app,
                "INSERT INTO supportiq.review_case(id,decided_at) VALUES (gen_random_uuid(),now())",
            ),
            (viewer, "SELECT digest FROM supportiq.observation"),
            (viewer, "SELECT digest FROM supportiq.feedback_capability"),
            (viewer, "DELETE FROM supportiq.feedback"),
            (viewer, "UPDATE supportiq.review_owner SET owner_id=gen_random_uuid()"),
            (viewer, "CREATE TABLE supportiq.reviewer_write_test(id int)"),
        ):
            with pytest.raises(DBAPIError) as rejected, engine.begin() as conn:
                conn.execute(text(statement))
            assert rejected.value.orig.sqlstate == "42501"

        with admin.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO supportiq.review_owner(owner_id,domain_id) VALUES (:owner,:domain)"
                ),
                {"owner": owner.owner_id, "domain": owner.review_domain_id},
            )
        review = PostgresOwnerReview(viewer, lambda _: {})
        ref = ObservationRef(
            schema_version=1, scope=scope, observation_id=item.observation_id
        )
        opened = review.open_case(owner, ref)
        with pytest.raises(ReviewConflict):
            review.open_case(owner, ref)
        with viewer.connect() as conn:
            assert conn.scalar(text("SELECT count(*) FROM supportiq.review_case")) == 1
            assert (
                conn.scalar(text("SELECT count(*) FROM supportiq.review_member")) == 1
            )
        assert review.read_case(owner, opened.review_id).revision == 1

        cfg = Config()
        cfg.set_main_option(
            "script_location", str(SCRIPTS.resolve()).replace("%", "%%")
        )
        with admin.begin() as conn:
            cfg.attributes["connection"] = conn
            command.downgrade(cfg, "0002_feedback_capabilities")
            assert conn.scalar(
                text("SELECT version_num FROM supportiq.alembic_version")
            ) == ("0002_feedback_capabilities")
            assert (
                conn.scalar(text("SELECT to_regclass('supportiq.review_case')")) is None
            )
            for table in ("observation", "citation", "feedback", "feedback_capability"):
                assert (
                    conn.scalar(
                        text(
                            f"SELECT count(*) FROM supportiq.{table} WHERE scope=:scope"
                        ),
                        {"scope": scope},
                    )
                    == 1
                )
        operational.submit_capability_feedback(
            grant_hash, "missing_detail", "rollback-chunk"
        )
        with pytest.raises(DBAPIError) as rejected, viewer.begin() as conn:
            conn.execute(text("SELECT * FROM supportiq.observation"))
        assert rejected.value.orig.sqlstate == "42501"
        migrate(admin, SCRIPTS)
        with viewer.connect() as conn:
            assert conn.scalar(text("SELECT count(*) FROM supportiq.review_owner")) == 0
            assert conn.scalar(text("SELECT count(*) FROM supportiq.review_case")) == 0
        operational.submit_capability_feedback(
            grant_hash, "missing_detail", "rollback-chunk"
        )
    finally:
        viewer.dispose()
        PostgresRetentionRepository(admin).delete_scope(scope)


def test_owner_review_native(trial, tmp_path):
    from sqlalchemy import text
    from sqlalchemy.exc import DBAPIError

    from supportiq.postgres import (
        PostgresOperationalRepository,
        PostgresRetentionRepository,
        local_engine,
    )
    from supportiq.postgres_review import PostgresOwnerReview
    from supportiq.review import (
        ManualMerge,
        ObservationRef,
        PublicGapEvidence,
        ReviewConflict,
        ReviewUpdate,
    )
    from supportiq.schemas.knowledge_gap import (
        OwnerReviewContext,
        ReviewWindow,
        SourceSection,
    )

    engines, _, port = trial
    password = os.environ.get("SUPPORTIQ_TEST_PASSWORD_SUPPORTIQ_REVIEWER") or getpass(
        "Synthetic supportiq_reviewer password: "
    )
    viewer = local_engine("supportiq_reviewer", password, database=DB, port=port)
    app, admin = engines["supportiq_app"], engines["supportiq_migrate"]
    owner = OwnerReviewContext(
        schema_version=1, owner_id=uuid4(), review_domain_id=uuid4()
    )
    member = SourceSection(
        schema_version=1,
        document_id="test",
        section_id="lines-10",
        source_revision="c" * 40,
    )
    proof = tmp_path / "proof"
    proof.mkdir()
    reproduction = uuid4()
    artifact = proof / f"{reproduction.hex}.md"
    artifact.write_bytes(b"Synthetic reproducible support case and expected procedure.")
    approved = PublicGapEvidence(
        schema_version=1,
        reproduction_id=reproduction,
        release_id=RELEASE,
        artifact_sha256=sha256(artifact.read_bytes()).hexdigest(),
        checked_section=member,
    )
    repo = PostgresOwnerReview(
        viewer,
        lambda _: {"chunk": member},
        evidence_directory=proof,
        approved_reproductions={reproduction: approved},
    )
    operational = PostgresOperationalRepository(app)
    maintenance = PostgresRetentionRepository(admin)
    with admin.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO supportiq.review_owner(owner_id,domain_id) VALUES (:owner,:domain)"
            ),
            {"owner": owner.owner_id, "domain": owner.review_domain_id},
        )
    try:
        earlier = datetime.now(UTC) - timedelta(minutes=1)

        def make(*, cited=False, other_release=False):
            scope, item = uuid4(), observation(*(["chunk"] if cited else []))
            if other_release:
                item = item.model_copy(update={"release_id": "cf-" + "d" * 64})
            operational.record_observation(scope, item)
            reply = feedback(item, "chunk") if cited else None
            if reply:
                operational.record_feedback(scope, reply)
            return ObservationRef(
                schema_version=1, scope=scope, observation_id=item.observation_id
            ), reply

        a, reply = make(cited=True)
        b, _ = make()
        c, _ = make(other_release=True)
        for _ in range(2):
            make(cited=True)
            make()
        window = ReviewWindow(
            schema_version=1,
            review_domain_id=owner.review_domain_id,
            start_inclusive=earlier,
            end_exclusive=datetime.now(UTC) + timedelta(minutes=1),
        )
        with pytest.raises(PermissionError):
            PostgresOwnerReview(app, lambda _: {}).read_buckets(owner, window)
        with pytest.raises(PermissionError):
            repo.read_buckets(owner.model_copy(update={"owner_id": uuid4()}), window)
        with pytest.raises(PermissionError):
            repo.read_buckets(
                owner, window.model_copy(update={"review_domain_id": uuid4()})
            )
        with pytest.raises(DBAPIError), viewer.begin() as conn:
            conn.execute(text("SELECT digest FROM supportiq.feedback_capability"))
        first, second, other = (repo.open_case(owner, ref) for ref in (a, b, c))
        with pytest.raises(ReviewConflict, match="same|share"):
            repo.manual_merge(
                owner,
                ManualMerge(
                    schema_version=1,
                    surviving_case=first.review_id,
                    absorbed_case=other.review_id,
                    surviving_revision=1,
                    absorbed_revision=1,
                    authorized=True,
                ),
            )
        merged = repo.manual_merge(
            owner,
            ManualMerge(
                schema_version=1,
                surviving_case=first.review_id,
                absorbed_case=second.review_id,
                surviving_revision=1,
                absorbed_revision=1,
                authorized=True,
            ),
        )
        assert merged.lifecycle == "investigating" and merged.revision == 2
        with pytest.raises(ReviewConflict):
            repo.read_case(owner, second.review_id)
        with pytest.raises(ReviewConflict):
            repo.update(
                owner,
                first.review_id,
                2,
                ReviewUpdate(
                    schema_version=1,
                    lifecycle="resolved",
                    severity="low",
                    disposition="corpus_gap",
                ),
            )
        confirmed = ReviewUpdate(
            schema_version=1,
            lifecycle="confirmed",
            severity="high",
            disposition="corpus_gap",
            reproduction_id=reproduction,
        )
        artifact.write_bytes(b"modified")
        with pytest.raises(ReviewConflict, match="verification"):
            repo.update(owner, first.review_id, 2, confirmed)
        artifact.write_bytes(
            b"Synthetic reproducible support case and expected procedure."
        )

        def attempt(_):
            try:
                return repo.update(owner, first.review_id, 2, confirmed).revision
            except ReviewConflict:
                return "stale"

        with ThreadPoolExecutor(2) as pool:
            assert set(pool.map(attempt, range(2))) == {3, "stale"}
        assert (
            repo.read_case(owner, first.review_id).corpus_check
            == "pinned_sources_checked"
        )
        assert repo.read_buckets(owner, window) == repo.read_buckets(owner, window)
        assert repo.dashboard(owner, window)[0].numerator == 7
        assert maintenance.delete_feedback(a.scope, reply.feedback_id)
        with pytest.raises(ReviewConflict):
            repo.read_case(owner, first.review_id)
        with viewer.connect() as conn:
            assert (
                conn.scalar(
                    text(
                        "SELECT count(*) FROM supportiq.review_case WHERE reproduction_id IS NOT NULL"
                    )
                )
                == 0
            )
            assert (
                conn.scalar(
                    text(
                        "SELECT count(*) FROM supportiq.review_member WHERE scope=:scope"
                    ),
                    {"scope": a.scope},
                )
                == 0
            )
        maintenance.delete_scope(c.scope)
        with pytest.raises(ReviewConflict):
            repo.read_case(owner, other.review_id)
        expiring = repo.open_case(owner, b)
        with admin.begin() as conn:
            conn.execute(
                text(
                    "UPDATE supportiq.observation SET created_at=now()-interval '31 days' WHERE scope=:s"
                ),
                {"s": b.scope},
            )
        with pytest.raises(ReviewConflict):
            repo.read_case(owner, expiring.review_id)
        assert maintenance.purge(datetime.now(UTC))[0] >= 1
        with viewer.connect() as conn:
            assert (
                conn.scalar(
                    text("SELECT count(*) FROM supportiq.review_case WHERE id=:id"),
                    {"id": expiring.review_id},
                )
                == 0
            )
        assert repo.dashboard(owner, window)[0].disclosure == "suppressed"
        assert all(
            bucket.observation_count >= 1 for bucket in repo.read_buckets(owner, window)
        )

        # Measure the bounded database snapshot separately from metadata lookup and grouping.
        for _ in range(100):
            make()
        durations = []
        for _ in range(20):
            tick = time.perf_counter()
            with repo._transaction(owner, readonly=True) as (conn, now):
                loaded = repo._rows(
                    conn, window.model_copy(update={"end_exclusive": now}), now
                )
            durations.append((time.perf_counter() - tick) * 1000)
        assert len(loaded) >= 100
        print(
            f"REVIEW_DB_SAMPLE rows={len(loaded)} n=20 p95_ms={sorted(durations)[18]:.3f}"
        )
    finally:
        viewer.dispose()
