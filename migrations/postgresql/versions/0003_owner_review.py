"""Owner-only review over the dedicated local operational database."""

from alembic import op

revision = "0003_owner_review"
down_revision = "0002_feedback_capabilities"


def upgrade():
    op.execute("""
        CREATE TABLE supportiq.review_owner (
            singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
            owner_id uuid NOT NULL,
            domain_id uuid NOT NULL
        )
    """)
    op.execute("""
        CREATE VIEW supportiq.review_signals AS
        SELECT o.scope, o.id, o.created_at, o.release_id, o.profile_sha256,
               o.language, o.latency_ms, u.reason, f.id AS feedback_id,
               f.code, f.chunk_id, f.created_at AS feedback_at,
               ARRAY(SELECT c.chunk_id FROM supportiq.citation c
                     WHERE (c.scope,c.observation_id)=(o.scope,o.id)
                     ORDER BY c.rank) AS citations
        FROM supportiq.observation o
        LEFT JOIN supportiq.unanswered u ON (u.scope,u.observation_id)=(o.scope,o.id)
        LEFT JOIN LATERAL (
          SELECT id, code, chunk_id, created_at FROM supportiq.feedback
          WHERE (scope,observation_id)=(o.scope,o.id)
          ORDER BY created_at DESC,id DESC LIMIT 1
        ) f ON true
        WHERE EXISTS (SELECT 1 FROM supportiq.review_owner)
    """)
    op.execute("""
        CREATE VIEW supportiq.review_detached_feedback AS
        SELECT code, created_at FROM supportiq.feedback
        WHERE observation_id IS NULL AND EXISTS (SELECT 1 FROM supportiq.review_owner)
    """)
    op.execute("""
        CREATE TABLE supportiq.review_case (
            id uuid PRIMARY KEY,
            revision integer NOT NULL DEFAULT 1 CHECK (revision > 0),
            lifecycle text NOT NULL DEFAULT 'new' CHECK (
                lifecycle IN ('new','investigating','confirmed','dismissed','resolved','reopened')),
            disposition text CHECK (disposition IN ('corpus_gap','retrieval_or_selection',
                'ambiguous_request','citation_issue','language_issue','other_dissatisfaction',
                'insufficient_information')),
            severity text NOT NULL DEFAULT 'unrated' CHECK (severity IN ('unrated','low','medium','high')),
            decided_at timestamptz NOT NULL,
            reproduction_id uuid,
            CHECK (lifecycle NOT IN ('confirmed','dismissed','resolved') OR disposition IS NOT NULL),
            CHECK (disposition IS DISTINCT FROM 'corpus_gap' OR lifecycle NOT IN ('confirmed','resolved')
                   OR reproduction_id IS NOT NULL)
        )
    """)
    op.execute("""
        CREATE TABLE supportiq.review_member (
            case_id uuid NOT NULL REFERENCES supportiq.review_case ON DELETE CASCADE,
            scope uuid NOT NULL,
            observation_id uuid NOT NULL,
            feedback_id uuid,
            PRIMARY KEY(scope, observation_id),
            FOREIGN KEY(scope, observation_id) REFERENCES supportiq.observation(scope,id) ON DELETE CASCADE,
            FOREIGN KEY(scope, feedback_id) REFERENCES supportiq.feedback(scope,id) ON DELETE CASCADE
        )
    """)
    op.execute("CREATE INDEX review_member_case ON supportiq.review_member(case_id)")
    op.execute(
        "CREATE INDEX review_member_feedback ON supportiq.review_member(scope,feedback_id)"
    )
    op.execute("""
        CREATE FUNCTION supportiq.withdraw_review_after_member_delete() RETURNS trigger
        LANGUAGE plpgsql SET search_path=pg_catalog AS $$
        BEGIN
            DELETE FROM supportiq.review_case WHERE id=OLD.case_id;
            RETURN OLD;
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER withdraw_review AFTER DELETE ON supportiq.review_member
        FOR EACH ROW EXECUTE FUNCTION supportiq.withdraw_review_after_member_delete()
    """)
    op.execute("GRANT USAGE ON SCHEMA supportiq TO supportiq_reviewer")
    op.execute("""
        GRANT SELECT ON supportiq.review_owner, supportiq.review_signals,
            supportiq.review_detached_feedback TO supportiq_reviewer
    """)
    op.execute("""
        GRANT SELECT, INSERT, UPDATE, DELETE ON supportiq.review_case,
            supportiq.review_member TO supportiq_reviewer
    """)


def downgrade():
    op.execute("DROP TABLE supportiq.review_member, supportiq.review_case")
    op.execute("DROP FUNCTION supportiq.withdraw_review_after_member_delete()")
    op.execute("DROP VIEW supportiq.review_signals, supportiq.review_detached_feedback")
    op.execute("DROP TABLE supportiq.review_owner")
    op.execute("REVOKE USAGE ON SCHEMA supportiq FROM supportiq_reviewer")
