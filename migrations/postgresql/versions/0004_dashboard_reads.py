"""Expose only the owner binding and the cohort population to the dashboard."""

from alembic import op

revision = "0004_dashboard_reads"
down_revision = "0003_owner_review"


def upgrade():
    op.execute("""
        CREATE VIEW supportiq.dashboard_owner AS
        SELECT owner_id, domain_id FROM supportiq.review_owner
    """)
    op.execute("""
        CREATE VIEW supportiq.dashboard_population WITH (security_barrier=true) AS
        SELECT o.scope, o.id, o.created_at, u.observation_id IS NOT NULL AS no_evidence
        FROM supportiq.observation o
        LEFT JOIN supportiq.unanswered u ON (u.scope,u.observation_id)=(o.scope,o.id)
        WHERE EXISTS (SELECT 1 FROM supportiq.review_owner)
          AND o.created_at > transaction_timestamp() - interval '720 hours'
    """)
    op.execute("GRANT USAGE ON SCHEMA supportiq TO supportiq_dashboard")
    op.execute("""
        GRANT SELECT ON supportiq.dashboard_owner, supportiq.dashboard_population
        TO supportiq_dashboard
    """)


def downgrade():
    op.execute("DROP VIEW supportiq.dashboard_population, supportiq.dashboard_owner")
    op.execute("REVOKE USAGE ON SCHEMA supportiq FROM supportiq_dashboard")
