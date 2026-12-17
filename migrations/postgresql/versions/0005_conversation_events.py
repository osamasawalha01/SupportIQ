"""Redacted conversation events. Successful searches already have observations."""

from alembic import op

revision = "0005_conversation_events"
down_revision = "0004_dashboard_reads"


def upgrade():
    op.execute("""
        CREATE TABLE supportiq.conversation_event (
            scope uuid NOT NULL,
            id uuid NOT NULL,
            created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            kind text NOT NULL CHECK (kind IN ('resolved','reopened','greeting','clarification',
                'busy','not_ready','deadline_exceeded','retrieval_unavailable','integrity_error','internal_error')),
            language text NOT NULL CHECK (language IN ('ar','en','mixed','und')),
            latency_ms integer NOT NULL CHECK (latency_ms >= 0),
            PRIMARY KEY (scope,id)
        )
    """)
    op.execute(
        "CREATE INDEX conversation_expiry ON supportiq.conversation_event(created_at)"
    )
    op.execute("ALTER TABLE supportiq.conversation_event ENABLE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY conversation_insert ON supportiq.conversation_event
        FOR INSERT TO supportiq_app WITH CHECK (
          scope = nullif(current_setting('supportiq.scope',true),'')::uuid)
    """)
    op.execute("GRANT INSERT ON supportiq.conversation_event TO supportiq_app")
    op.execute("""
        CREATE VIEW supportiq.review_conversations WITH (security_barrier=true) AS
        WITH events AS (
          SELECT scope,id,created_at,language,latency_ms,
                 CASE WHEN reason IS NULL THEN 'sources' ELSE 'empty' END AS kind, code
            FROM supportiq.review_signals WHERE created_at > now()-interval '720 hours'
          UNION ALL
          SELECT scope,id,created_at,language,latency_ms,kind,NULL
            FROM supportiq.conversation_event
            WHERE created_at > now()-interval '720 hours' AND EXISTS (SELECT 1 FROM supportiq.review_owner)
        )
        SELECT scope, min(created_at) AS started, max(created_at) AS updated,
          count(*) FILTER (WHERE kind NOT IN ('resolved','reopened')) AS turns,
          count(*) FILTER (WHERE kind IN ('greeting','clarification','sources','empty')) AS responses,
          (array_agg(id ORDER BY created_at DESC,id DESC)
            FILTER (WHERE kind='empty' OR code <> 'useful'))[1] AS latest_signal,
          count(*) FILTER (WHERE kind IN ('sources','empty')) AS searches,
          round(avg(latency_ms) FILTER (WHERE kind IN ('sources','empty')))::integer AS latency_ms,
          array_agg(DISTINCT language) FILTER (WHERE language <> 'und') AS languages,
          count(*) FILTER (WHERE kind='empty') AS empty_count,
          array_agg(DISTINCT kind) FILTER (WHERE kind NOT IN
             ('sources','empty','resolved','reopened','greeting','clarification')) AS failures,
          count(code) AS votes, count(*) FILTER (WHERE code='useful') AS useful,
          array_agg(DISTINCT code) FILTER (WHERE code IS NOT NULL) AS feedback,
          (array_agg(kind ORDER BY created_at DESC,id DESC))[1]='resolved' AS resolved,
          'documentation'::text AS provider
        FROM events GROUP BY scope
        HAVING count(*) FILTER (WHERE kind NOT IN ('resolved','reopened')) > 0
    """)
    op.execute("GRANT SELECT ON supportiq.review_conversations TO supportiq_reviewer")


def downgrade():
    op.execute("DROP VIEW supportiq.review_conversations")
    op.execute("DROP TABLE supportiq.conversation_event")
