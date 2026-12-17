"""Optional SQLAlchemy/Psycopg adapter. No connections are opened on import."""

from datetime import UTC, datetime, timedelta
from getpass import getpass
from hashlib import sha256
from pathlib import Path
from uuid import UUID

from alembic import command
from alembic.config import Config
from sqlalchemy import URL, Engine, create_engine, text
from sqlalchemy.exc import (
    DBAPIError,
    IntegrityError,
    InterfaceError,
    OperationalError,
    SQLAlchemyError,
)
from sqlalchemy.exc import TimeoutError as PoolTimeout

from supportiq.persistence import (
    GrantPersistenceError,
    InvalidCapability,
    RecordConflict,
    UnknownEvidence,
)
from supportiq.schemas.persistence import (
    ChunkId,
    EvaluationRecord,
    Feedback,
    FeedbackCode,
    Observation,
)


def local_engine(
    role: str,
    password: str,
    *,
    database: str,
    port: int = 5432,
    feedback_runtime: bool = False,
) -> Engine:
    return create_engine(
        URL.create(
            "postgresql+psycopg",
            username=role,
            password=password,
            host="127.0.0.1",
            port=port,
            database=database,
        ),
        isolation_level="READ COMMITTED",
        hide_parameters=True,
        pool_size=1 if feedback_runtime else 2,
        max_overflow=0,
        pool_timeout=1 if feedback_runtime else 5,
        connect_args={
            "connect_timeout": 2 if feedback_runtime else 5,
            "options": (
                "-c statement_timeout=1000 -c lock_timeout=500"
                if feedback_runtime
                else "-c statement_timeout=10000 -c lock_timeout=5000"
            ),
        },
    )


def migrate(engine: Engine, scripts: Path, *, downgrade: bool = False) -> None:
    cfg = Config()
    cfg.set_main_option("script_location", str(scripts.resolve()).replace("%", "%%"))
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        if downgrade:
            command.downgrade(cfg, "base")
        else:
            command.upgrade(cfg, "head")


def _set_scope(conn, scope: UUID) -> None:
    conn.execute(
        text("SELECT set_config('supportiq.scope', :scope, true)"),
        {"scope": str(scope)},
    )


def _digest(record: Observation | Feedback) -> str:
    return sha256(record.model_dump_json().encode()).hexdigest()


def _check_digest(existing: str, proposed: str) -> None:
    if existing != proposed:
        raise RecordConflict("operation identity already used for another payload")


def grant_failure(error: SQLAlchemyError, stage: str) -> str:
    if stage == "checkout" and isinstance(error, PoolTimeout):
        return "pool_timeout"
    state = (
        getattr(error.orig, "sqlstate", None) if isinstance(error, DBAPIError) else None
    )
    if state in ("08007", "40003") and stage == "commit":
        return "commit_unconfirmed"
    if state == "55P03":
        return "lock_unavailable"
    if state == "57014":
        return "statement_cancelled"
    if isinstance(error, IntegrityError) or (
        isinstance(state, str) and state.startswith(("23", "40")) and state != "40003"
    ):
        return "transaction_failure"
    if stage == "commit":
        return "commit_unconfirmed"
    if isinstance(error, DBAPIError) and (
        error.connection_invalidated
        or (isinstance(state, str) and state.startswith("08"))
        or (
            stage == "checkout"
            and state is None
            and isinstance(error, (OperationalError, InterfaceError))
        )
    ):
        return "connection_failure"
    return "unknown"


class PostgresOperationalRepository:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def record_observation(self, scope: UUID, record: Observation) -> UUID:
        with self.engine.begin() as conn:
            _set_scope(conn, scope)
            self._insert_observation(conn, scope, record)
        return record.observation_id

    def record_chat_event(self, scope, kind, language, latency_ms):
        from uuid import uuid4

        with self.engine.begin() as conn:
            _set_scope(conn, scope)
            conn.execute(
                text("""
                INSERT INTO supportiq.conversation_event(scope,id,kind,language,latency_ms)
                VALUES (:scope,:id,:kind,:language,:ms)
            """),
                dict(
                    scope=scope, id=uuid4(), kind=kind, language=language, ms=latency_ms
                ),
            )

    def issue_feedback_observation(
        self,
        scope: UUID,
        record: Observation,
        capability_sha256: str,
        expires_at: datetime,
    ) -> None:
        stage = "checkout"
        try:
            with self.engine.begin() as conn:
                stage = "transaction"
                _set_scope(conn, scope)
                self._insert_observation(conn, scope, record)
                conn.execute(
                    text("""
                    INSERT INTO supportiq.feedback_capability (digest,scope,observation_id,expires_at)
                    VALUES (:digest,:scope,:observation,:expires)
                """),
                    {
                        "digest": capability_sha256,
                        "scope": scope,
                        "observation": record.observation_id,
                        "expires": expires_at,
                    },
                )
                stage = "commit"
        except SQLAlchemyError as error:
            raise GrantPersistenceError(grant_failure(error, stage)) from None

    @staticmethod
    def _insert_observation(conn, scope: UUID, record: Observation) -> None:
        params = {
            "scope": scope,
            "id": record.observation_id,
            "digest": _digest(record),
            "release_id": record.release_id,
            "profile": record.profile_sha256,
            "language": record.language,
            "latency": record.latency_ms,
        }
        inserted = conn.execute(
            text("""
                    INSERT INTO supportiq.observation
                        (scope,id,digest,release_id,profile_sha256,language,latency_ms)
                    VALUES (:scope,:id,:digest,:release_id,:profile,:language,:latency)
                    ON CONFLICT (scope,id) DO NOTHING RETURNING id
                """),
            params,
        ).scalar()
        if inserted is None:
            existing = conn.execute(
                text(
                    "SELECT digest FROM supportiq.observation WHERE scope=:scope AND id=:id"
                ),
                params,
            ).scalar_one()
            _check_digest(existing, params["digest"])
        elif record.unanswered_reason is not None:
            conn.execute(
                text("INSERT INTO supportiq.unanswered VALUES (:scope,:id,:reason)"),
                {**params, "reason": record.unanswered_reason},
            )
        else:
            conn.execute(
                text("INSERT INTO supportiq.citation VALUES (:scope,:id,:chunk,:rank)"),
                [
                    {**params, "chunk": chunk, "rank": rank}
                    for rank, chunk in enumerate(record.citations, 1)
                ],
            )

    def record_feedback(self, scope: UUID, record: Feedback) -> UUID:
        with self.engine.begin() as conn:
            _set_scope(conn, scope)
            self._insert_feedback(conn, scope, record)
        return record.feedback_id

    def submit_capability_feedback(
        self, capability_sha256: str, code: FeedbackCode, citation: ChunkId | None
    ) -> None:
        with self.engine.begin() as conn:
            # Coordinate with explicit deletion before looking up the capability.
            conn.execute(text("LOCK TABLE supportiq.feedback IN ROW EXCLUSIVE MODE"))
            conn.execute(
                text("SELECT set_config('supportiq.capability', :digest, true)"),
                {"digest": capability_sha256},
            )
            grant = conn.execute(
                text("""
                    SELECT scope, observation_id FROM supportiq.feedback_capability
                    WHERE digest=:digest AND expires_at > clock_timestamp()
                """),
                {"digest": capability_sha256},
            ).one_or_none()
            if grant is None:
                raise InvalidCapability("feedback capability unavailable")
            _set_scope(conn, grant.scope)
            self._insert_feedback(
                conn,
                grant.scope,
                Feedback(
                    feedback_id=grant.observation_id,
                    observation_id=grant.observation_id,
                    code=code,
                    citation=citation,
                ),
            )

    @staticmethod
    def _insert_feedback(conn, scope: UUID, record: Feedback) -> None:
        params = {
            "scope": scope,
            "id": record.feedback_id,
            "observation": record.observation_id,
            "code": record.code,
            "chunk": record.citation,
            "digest": _digest(record),
        }
        try:
            inserted = conn.execute(
                text("""
                        INSERT INTO supportiq.feedback
                            (scope,id,digest,observation_id,chunk_id,code)
                        SELECT scope,:id,:digest,id,:chunk,:code FROM supportiq.observation
                        WHERE scope=:scope AND id=:observation
                            AND created_at > statement_timestamp() - interval '720 hours'
                        ON CONFLICT (scope,id) DO NOTHING RETURNING id
                    """),
                params,
            ).scalar()
            if inserted is None:
                existing = conn.execute(
                    text(
                        "SELECT digest FROM supportiq.feedback WHERE scope=:scope AND id=:id"
                    ),
                    params,
                ).scalar()
                if existing is None:
                    raise UnknownEvidence("observation or citation unavailable")
                _check_digest(existing, params["digest"])
        except IntegrityError as exc:
            # Includes concurrent expiry between selecting the observation and the FK check.
            if exc.orig.diag.constraint_name not in (
                "feedback_observation_fk",
                "feedback_citation_fk",
            ):
                raise
            raise UnknownEvidence("observation or citation unavailable") from None

    def record_evaluation(self, record: EvaluationRecord) -> str:
        values = record.model_dump()
        with self.engine.begin() as conn:
            inserted = conn.execute(
                text("""
                    INSERT INTO supportiq.evaluation (receipt_sha256,benchmark_sha256,release_id,
                        profile_sha256,scorer_sha256,mlflow_run_id)
                    VALUES (:receipt_sha256,:benchmark_sha256,:release_id,
                        :profile_sha256,:scorer_sha256,:mlflow_run_id)
                    ON CONFLICT DO NOTHING RETURNING receipt_sha256
                """),
                values,
            ).scalar()
            if inserted is None:
                existing = (
                    conn.execute(
                        text("""
                        SELECT receipt_sha256,benchmark_sha256,release_id,profile_sha256,
                            scorer_sha256,mlflow_run_id FROM supportiq.evaluation
                        WHERE receipt_sha256=:receipt_sha256
                    """),
                        values,
                    )
                    .mappings()
                    .one_or_none()
                )
                if existing != values:
                    raise RecordConflict(
                        "evaluation identity already used for another receipt"
                    )
        return record.receipt_sha256


class PostgresRetentionRepository:
    """Maintenance operations using the schema-owner role."""

    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def purge(self, as_of: datetime) -> tuple[int, int]:
        if as_of.utcoffset() is None:
            raise ValueError("retention clock must be timezone-aware")
        as_of = as_of.astimezone(UTC)
        with self.engine.begin() as conn:
            _lock_operational_writes(conn)
            conn.execute(
                text(
                    "DELETE FROM supportiq.feedback_capability WHERE expires_at <= :as_of"
                ),
                {"as_of": as_of},
            )
            feedback = conn.execute(
                text("DELETE FROM supportiq.feedback WHERE created_at <= :cutoff"),
                {"cutoff": as_of - timedelta(days=90)},
            ).rowcount
            cutoff = {"cutoff": as_of - timedelta(days=30)}
            conn.execute(
                text(
                    "DELETE FROM supportiq.conversation_event WHERE created_at <= :cutoff"
                ),
                cutoff,
            )
            conn.execute(
                text("""
                    UPDATE supportiq.feedback f SET observation_id=NULL, chunk_id=NULL
                    FROM supportiq.observation o
                    WHERE f.scope=o.scope AND f.observation_id=o.id AND o.created_at <= :cutoff
                """),
                cutoff,
            )
            observations = conn.execute(
                text("DELETE FROM supportiq.observation WHERE created_at <= :cutoff"),
                cutoff,
            ).rowcount
        return observations, feedback

    def delete_observation(self, scope: UUID, observation_id: UUID) -> bool:
        params = {"scope": scope, "id": observation_id}
        with self.engine.begin() as conn:
            # Lock the parent before removing feedback so a racing FK check cannot
            # attach new feedback between the two deletes.
            conn.execute(
                text(
                    "SELECT id FROM supportiq.observation WHERE scope=:scope AND id=:id FOR UPDATE"
                ),
                params,
            )
            conn.execute(
                text(
                    "DELETE FROM supportiq.feedback WHERE scope=:scope AND observation_id=:id"
                ),
                params,
            )
            return bool(
                conn.execute(
                    text(
                        "DELETE FROM supportiq.observation WHERE scope=:scope AND id=:id"
                    ),
                    params,
                ).rowcount
            )

    def delete_feedback(self, scope: UUID, feedback_id: UUID) -> bool:
        with self.engine.begin() as conn:
            conn.execute(
                text("LOCK TABLE supportiq.feedback IN SHARE ROW EXCLUSIVE MODE")
            )
            conn.execute(
                text("""
                    DELETE FROM supportiq.feedback_capability c USING supportiq.feedback f
                    WHERE f.scope=:scope AND f.id=:id AND f.id=f.observation_id
                        AND c.scope=f.scope AND c.observation_id=f.observation_id
                """),
                {"scope": scope, "id": feedback_id},
            )
            return bool(
                conn.execute(
                    text(
                        "DELETE FROM supportiq.feedback WHERE scope=:scope AND id=:id"
                    ),
                    {"scope": scope, "id": feedback_id},
                ).rowcount
            )

    def delete_scope(self, scope: UUID) -> None:
        with self.engine.begin() as conn:
            _lock_operational_writes(conn)
            conn.execute(
                text("DELETE FROM supportiq.conversation_event WHERE scope=:scope"),
                {"scope": scope},
            )
            conn.execute(
                text("DELETE FROM supportiq.feedback WHERE scope=:scope"),
                {"scope": scope},
            )
            conn.execute(
                text("DELETE FROM supportiq.observation WHERE scope=:scope"),
                {"scope": scope},
            )


def _lock_operational_writes(conn) -> None:
    conn.execute(
        text("LOCK TABLE supportiq.conversation_event IN SHARE ROW EXCLUSIVE MODE")
    )
    # Serialize maintenance writes in the same lock order. Plain reads can continue.
    conn.execute(text("LOCK TABLE supportiq.observation IN SHARE ROW EXCLUSIVE MODE"))
    conn.execute(text("LOCK TABLE supportiq.feedback IN SHARE ROW EXCLUSIVE MODE"))


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(
        description="Apply SupportIQ persistence migrations"
    )
    parser.add_argument("database")
    parser.add_argument("--port", type=int, default=5432)
    parser.add_argument("--scripts", type=Path, default=Path("migrations/postgresql"))
    parser.add_argument("--downgrade-to-base", action="store_true")
    args = parser.parse_args()
    engine = local_engine(
        "supportiq_migrate",
        getpass("Migration role password: "),
        database=args.database,
        port=args.port,
    )
    try:
        migrate(engine, args.scripts, downgrade=args.downgrade_to_base)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
