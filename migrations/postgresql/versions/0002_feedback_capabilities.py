"""Bind short-lived feedback capabilities to persisted observations."""

from alembic import op

revision = "0002_feedback_capabilities"
down_revision = "0001_operational_records"


def upgrade():
    op.execute("""
        CREATE TABLE supportiq.feedback_capability (
            digest text PRIMARY KEY CHECK (digest ~ '^[a-f0-9]{64}$'),
            scope uuid NOT NULL,
            observation_id uuid NOT NULL,
            expires_at timestamptz NOT NULL,
            UNIQUE (scope, observation_id),
            FOREIGN KEY (scope, observation_id)
                REFERENCES supportiq.observation (scope, id) ON DELETE CASCADE
        )
    """)
    op.execute(
        "CREATE INDEX feedback_capability_expiry ON supportiq.feedback_capability (expires_at)"
    )
    op.execute("ALTER TABLE supportiq.feedback_capability ENABLE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY capability_lookup ON supportiq.feedback_capability FOR SELECT TO supportiq_app
        USING (digest = current_setting('supportiq.capability', true)
            AND expires_at > clock_timestamp())
    """)
    op.execute("""
        CREATE POLICY trusted_issuance ON supportiq.feedback_capability FOR INSERT TO supportiq_app
        WITH CHECK (scope = nullif(current_setting('supportiq.scope', true), '')::uuid
            AND expires_at > clock_timestamp()
            AND expires_at <= clock_timestamp() + interval '15 minutes')
    """)
    op.execute("GRANT SELECT, INSERT ON supportiq.feedback_capability TO supportiq_app")


def downgrade():
    op.execute("DROP TABLE supportiq.feedback_capability")
