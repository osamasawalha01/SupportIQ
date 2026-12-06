"""Create application records and scope boundaries."""

from alembic import op

revision = "0001_operational_records"
down_revision = None

DDL = (
    """
    CREATE TABLE supportiq.observation (
        scope uuid NOT NULL,
        id uuid NOT NULL,
        created_at timestamptz NOT NULL DEFAULT statement_timestamp(),
        digest text NOT NULL CHECK (digest ~ '^[a-f0-9]{64}$'),
        release_id text NOT NULL CHECK (release_id ~ '^cf-[a-f0-9]{64}$'),
        profile_sha256 text NOT NULL CHECK (profile_sha256 ~ '^[a-f0-9]{64}$'),
        language text NOT NULL CHECK (language IN ('en','ar','ar-msa','ar-jo','mixed','und')),
        latency_ms integer NOT NULL CHECK (latency_ms >= 0),
        PRIMARY KEY (scope, id)
    )
    """,
    """
    CREATE TABLE supportiq.citation (
        scope uuid NOT NULL,
        observation_id uuid NOT NULL,
        chunk_id text NOT NULL CHECK (chunk_id ~ '^[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}$'),
        rank smallint NOT NULL CHECK (rank BETWEEN 1 AND 100),
        PRIMARY KEY (scope, observation_id, chunk_id),
        UNIQUE (scope, observation_id, rank),
        FOREIGN KEY (scope, observation_id)
            REFERENCES supportiq.observation (scope, id) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE supportiq.unanswered (
        scope uuid NOT NULL,
        observation_id uuid NOT NULL,
        reason text NOT NULL CHECK (reason IN ('empty_candidates','no_eligible_evidence')),
        PRIMARY KEY (scope, observation_id),
        FOREIGN KEY (scope, observation_id)
            REFERENCES supportiq.observation (scope, id) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE supportiq.feedback (
        scope uuid NOT NULL,
        id uuid NOT NULL,
        created_at timestamptz NOT NULL DEFAULT statement_timestamp(),
        digest text NOT NULL CHECK (digest ~ '^[a-f0-9]{64}$'),
        observation_id uuid,
        chunk_id text,
        code text NOT NULL CHECK (code IN (
            'useful','irrelevant_evidence','missing_detail','wrong_language','citation_issue'
        )),
        PRIMARY KEY (scope, id),
        CHECK (observation_id IS NOT NULL OR chunk_id IS NULL),
        CONSTRAINT feedback_observation_fk FOREIGN KEY (scope, observation_id)
            REFERENCES supportiq.observation (scope, id),
        CONSTRAINT feedback_citation_fk FOREIGN KEY (scope, observation_id, chunk_id)
            REFERENCES supportiq.citation (scope, observation_id, chunk_id)
    )
    """,
    """
    CREATE TABLE supportiq.evaluation (
        receipt_sha256 text PRIMARY KEY CHECK (receipt_sha256 ~ '^[a-f0-9]{64}$'),
        benchmark_sha256 text NOT NULL CHECK (benchmark_sha256 ~ '^[a-f0-9]{64}$'),
        release_id text NOT NULL CHECK (release_id ~ '^cf-[a-f0-9]{64}$'),
        profile_sha256 text NOT NULL CHECK (profile_sha256 ~ '^[a-f0-9]{64}$'),
        scorer_sha256 text NOT NULL CHECK (scorer_sha256 ~ '^[a-f0-9]{64}$'),
        mlflow_run_id text NOT NULL UNIQUE CHECK (mlflow_run_id ~ '^[a-f0-9]{32}$'),
        created_at timestamptz NOT NULL DEFAULT statement_timestamp()
    )
    """,
    "CREATE INDEX observation_expiry ON supportiq.observation (created_at)",
    "CREATE INDEX feedback_expiry ON supportiq.feedback (created_at)",
    "CREATE INDEX feedback_observation ON supportiq.feedback (scope, observation_id, chunk_id)",
    "GRANT USAGE ON SCHEMA supportiq TO supportiq_app",
    "GRANT SELECT, INSERT ON supportiq.evaluation TO supportiq_app",
)


def upgrade():
    for statement in DDL:
        op.execute(statement)
    for table in ("observation", "citation", "unanswered", "feedback"):
        op.execute(f"ALTER TABLE supportiq.{table} ENABLE ROW LEVEL SECURITY")
        scope = "scope = nullif(current_setting('supportiq.scope', true), '')::uuid"
        insert_scope = (
            f"{scope} AND observation_id IS NOT NULL" if table == "feedback" else scope
        )
        op.execute(
            f"CREATE POLICY app_scope ON supportiq.{table} TO supportiq_app "
            f"USING ({scope}) WITH CHECK ({insert_scope})"
        )
        op.execute(f"GRANT SELECT, INSERT ON supportiq.{table} TO supportiq_app")


def downgrade():
    for table in ("evaluation", "feedback", "unanswered", "citation", "observation"):
        op.execute(f"DROP TABLE supportiq.{table}")
    op.execute("REVOKE USAGE ON SCHEMA supportiq FROM supportiq_app")
