"""Optional owner-only PostgreSQL adapter. No imports from the evidence API."""

from collections.abc import Callable, Mapping
from contextlib import contextmanager
from datetime import timedelta
from hashlib import sha256
from pathlib import Path
from uuid import UUID, uuid4

from sqlalchemy import Engine, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from supportiq.data.release_models import regular_file
from supportiq.data.release_store import read_release
from supportiq.knowledge_gap import review_buckets
from supportiq.review import (
    ManualMerge,
    ObservationRef,
    PublicGapEvidence,
    ReviewConflict,
    ReviewUnavailable,
    ReviewUpdate,
    validate_transition,
)
from supportiq.schemas.knowledge_gap import (
    DashboardAggregate,
    ObservationSignal,
    OwnerReviewContext,
    ReviewDecision,
    ReviewWindow,
    SourceSection,
)
from supportiq.schemas.persistence import Feedback, Observation

OBSERVATION_TTL = timedelta(days=30)
FEEDBACK_TTL = timedelta(days=90)
MAX_ROWS = 10_000


def release_sections(registry: Path, release_id: str) -> dict[str, SourceSection]:
    """Resolve section identity only from a verified on-disk release."""
    bundle = read_release(registry, release_id)
    return {
        chunk.chunk_id: SourceSection(
            schema_version=1,
            document_id=chunk.document_id,
            section_id="lines-" + "-".join(str(h.line) for h in chunk.heading_path)
            if chunk.heading_path
            else "root",
            source_revision=chunk.source.commit,
        )
        for chunks in bundle.chunks.values()
        for chunk in chunks
    }


class PostgresOwnerReview:
    """The dedicated reviewer login and its provisioned owner/domain authorize access."""

    def __init__(
        self,
        engine: Engine,
        resolve_release: Callable[[str], Mapping[str, SourceSection]],
        *,
        evidence_directory: Path | None = None,
        approved_reproductions: Mapping[UUID, PublicGapEvidence] | None = None,
    ):
        self.engine = engine
        self.resolve_release = resolve_release
        self.evidence_directory = evidence_directory
        self.approved_reproductions = dict(approved_reproductions or {})

    @contextmanager
    def _transaction(self, owner: OwnerReviewContext, *, readonly=False):
        try:
            with self.engine.begin() as conn:
                if readonly:
                    conn.execute(
                        text(
                            "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY"
                        )
                    )
                row = conn.execute(
                    text("""
                    SELECT owner_id,domain_id,CURRENT_USER AS role,transaction_timestamp() AS now
                    FROM supportiq.review_owner
                """)
                ).one_or_none()
                if row is None or (row.owner_id, row.domain_id, row.role) != (
                    owner.owner_id,
                    owner.review_domain_id,
                    "supportiq_reviewer",
                ):
                    raise PermissionError("owner review access denied")
                yield conn, row.now
        except IntegrityError:
            raise ReviewConflict("review evidence or revision changed") from None
        except SQLAlchemyError as exc:
            if getattr(getattr(exc, "orig", None), "sqlstate", None) == "42501":
                raise PermissionError("owner review access denied") from None
            raise ReviewUnavailable("local review store unavailable") from None

    def conversations(self, owner: OwnerReviewContext):
        from supportiq.administration import ConversationRow, Conversations

        with self._transaction(owner, readonly=True) as (conn, _):
            rows = conn.execute(
                text("""
                SELECT * FROM supportiq.review_conversations
                ORDER BY updated DESC, scope LIMIT 50
            """)
            ).mappings()
            return Conversations(
                enabled=True, rows=[ConversationRow.model_validate(row) for row in rows]
            )

    @staticmethod
    def _rows(conn, window, now):
        rows = conn.execute(
            text("""
            SELECT * FROM supportiq.review_signals
            WHERE created_at >= :start AND created_at < :end AND created_at > :cutoff
            ORDER BY scope,id LIMIT :limit
        """),
            {
                "start": window.start_inclusive,
                "end": min(window.end_exclusive, now),
                "cutoff": now - OBSERVATION_TTL,
                "limit": MAX_ROWS + 1,
            },
        ).all()
        if len(rows) > MAX_ROWS:
            raise ReviewUnavailable("review window exceeds the bounded snapshot size")
        return rows

    def read_signals(
        self, owner: OwnerReviewContext, window: ReviewWindow
    ) -> tuple[ObservationSignal, ...]:
        if owner.review_domain_id != window.review_domain_id:
            raise PermissionError("review window is outside the authorized domain")
        with self._transaction(owner, readonly=True) as (conn, now):
            rows = self._rows(conn, window, now)
        releases = {}
        signals = []
        for row in rows:
            feedback_at = row.feedback_at
            feedback = section = None
            if feedback_at is not None and feedback_at < min(window.end_exclusive, now):
                feedback = Feedback(
                    feedback_id=row.feedback_id,
                    observation_id=row.id,
                    code=row.code,
                    citation=row.chunk_id,
                )
                if row.chunk_id is not None:
                    if row.release_id not in releases:
                        try:
                            releases[row.release_id] = self.resolve_release(
                                row.release_id
                            )
                        except (OSError, ValueError, RuntimeError):
                            releases[row.release_id] = {}
                    section = releases[row.release_id].get(row.chunk_id)
            signals.append(
                ObservationSignal(
                    schema_version=1,
                    review_domain_id=owner.review_domain_id,
                    observation_scope=row.scope,
                    observed_at=row.created_at,
                    feedback=feedback,
                    feedback_at=feedback_at if feedback else None,
                    selected_section=section,
                    observation=Observation(
                        observation_id=row.id,
                        release_id=row.release_id,
                        profile_sha256=row.profile_sha256,
                        language=row.language,
                        latency_ms=row.latency_ms,
                        citations=tuple(row.citations),
                        unanswered_reason=row.reason,
                    ),
                )
            )
        return tuple(signals)

    def read_buckets(self, owner: OwnerReviewContext, window: ReviewWindow):
        return review_buckets(owner, window, self.read_signals(owner, window))

    def _case(self, conn, case_id, now, *, lock=False):
        sql = "SELECT * FROM supportiq.review_case WHERE id=:id"
        if lock:
            sql += " FOR UPDATE"
        case = conn.execute(text(sql), {"id": case_id}).one_or_none()
        members = conn.execute(
            text("""
            SELECT m.scope,m.observation_id,m.feedback_id,
                   s.release_id,s.profile_sha256,s.created_at
            FROM supportiq.review_member m JOIN supportiq.review_signals s
              ON (m.scope,m.observation_id)=(s.scope,s.id)
            WHERE m.case_id=:id
            ORDER BY m.scope,m.observation_id
        """),
            {"id": case_id},
        ).all()
        if (
            case is None
            or not members
            or any(m.created_at <= now - OBSERVATION_TTL for m in members)
        ):
            raise ReviewConflict("review case or evidence is unavailable")
        return case, members

    @staticmethod
    def _decision(owner, case, members):
        return ReviewDecision(
            schema_version=1,
            review_domain_id=owner.review_domain_id,
            actor_id=owner.owner_id,
            review_id=case.id,
            revision=case.revision,
            lifecycle=case.lifecycle,
            disposition=case.disposition,
            severity=case.severity,
            decided_at=case.decided_at,
            expires_at=min(m.created_at for m in members) + OBSERVATION_TTL,
            public_reproduction_id=case.reproduction_id.hex
            if case.reproduction_id
            else None,
            corpus_check="pinned_sources_checked"
            if case.reproduction_id
            else "not_checked",
        )

    def read_case(self, owner: OwnerReviewContext, case_id: UUID) -> ReviewDecision:
        with self._transaction(owner, readonly=True) as (conn, now):
            return self._decision(owner, *self._case(conn, case_id, now))

    def open_case(
        self, owner: OwnerReviewContext, ref: ObservationRef
    ) -> ReviewDecision:
        with self._transaction(owner) as (conn, now):
            row = conn.execute(
                text("""
                SELECT * FROM supportiq.review_signals
                WHERE scope=:scope AND id=:id AND created_at > :cutoff AND created_at <= :now
            """),
                {
                    "scope": ref.scope,
                    "id": ref.observation_id,
                    "cutoff": now - OBSERVATION_TTL,
                    "now": now,
                },
            ).one_or_none()
            if row is None or (row.reason is None and row.feedback_id is None):
                raise ReviewConflict("operational signal is unavailable")
            case_id = uuid4()
            conn.execute(
                text(
                    "INSERT INTO supportiq.review_case (id,decided_at) VALUES (:id,:now)"
                ),
                {"id": case_id, "now": now},
            )
            conn.execute(
                text("""
                INSERT INTO supportiq.review_member(case_id,scope,observation_id,feedback_id)
                VALUES (:case,:scope,:observation,:feedback)
            """),
                {
                    "case": case_id,
                    "scope": row.scope,
                    "observation": row.id,
                    "feedback": row.feedback_id,
                },
            )
            return self._decision(owner, *self._case(conn, case_id, now))

    def _require_proof(self, reproduction_id, members):
        evidence = self.approved_reproductions.get(reproduction_id)
        if (
            evidence is None
            or evidence.reproduction_id != reproduction_id
            or self.evidence_directory is None
            or any(m.release_id != evidence.release_id for m in members)
        ):
            raise ReviewConflict("matching approved public reproduction required")
        try:
            path = regular_file(self.evidence_directory, f"{reproduction_id.hex}.md")
            verified = sha256(path.read_bytes()).hexdigest() == evidence.artifact_sha256
            resolved = self.resolve_release(evidence.release_id)
        except (OSError, ValueError, RuntimeError):
            raise ReviewConflict(
                "public reproduction or pinned source unavailable"
            ) from None
        if not verified or evidence.checked_section not in resolved.values():
            raise ReviewConflict(
                "public reproduction or pinned source failed verification"
            )

    def update(
        self,
        owner: OwnerReviewContext,
        case_id: UUID,
        revision: int,
        change: ReviewUpdate,
    ):
        with self._transaction(owner) as (conn, now):
            case, members = self._case(conn, case_id, now, lock=True)
            if revision != case.revision:
                raise ReviewConflict("stale review revision")
            validate_transition(case.lifecycle, change)
            if (
                change.lifecycle == "resolved"
                and change.disposition != case.disposition
            ):
                raise ReviewConflict("resolving a case must preserve its disposition")
            reproduction = change.reproduction_id
            if change.disposition == "corpus_gap" and change.lifecycle in (
                "confirmed",
                "resolved",
            ):
                if reproduction is None:
                    raise ReviewConflict(
                        "matching approved public reproduction required"
                    )
                self._require_proof(reproduction, members)
            elif reproduction is not None:
                raise ReviewConflict(
                    "a public reproduction is reserved for a confirmed or resolved gap"
                )
            row = conn.execute(
                text("""
                UPDATE supportiq.review_case SET revision=revision+1,lifecycle=:life,
                    disposition=:disposition,severity=:severity,decided_at=:now,reproduction_id=:proof
                WHERE id=:id RETURNING *
            """),
                {
                    "id": case_id,
                    "life": change.lifecycle,
                    "disposition": change.disposition,
                    "severity": change.severity,
                    "now": now,
                    "proof": reproduction,
                },
            ).one()
            return self._decision(owner, row, members)

    def manual_merge(self, owner: OwnerReviewContext, command: ManualMerge):
        with self._transaction(owner) as (conn, now):
            keep, absorb = command.surviving_case, command.absorbed_case
            if keep == absorb:
                raise ReviewConflict("manual merge requires distinct cases")
            cases = {
                key: self._case(conn, key, now, lock=True)
                for key in sorted((keep, absorb))
            }
            a, left = cases[keep]
            b, right = cases[absorb]
            if (a.revision, b.revision) != (
                command.surviving_revision,
                command.absorbed_revision,
            ):
                raise ReviewConflict("stale review revision")
            if any(
                c.lifecycle not in ("new", "investigating", "reopened") for c in (a, b)
            ):
                raise ReviewConflict("only open investigations can be merged")
            if len({(m.release_id, m.profile_sha256) for m in (*left, *right)}) != 1:
                raise ReviewConflict(
                    "cases must share their release and retrieval profile"
                )
            conn.execute(
                text(
                    "UPDATE supportiq.review_member SET case_id=:keep WHERE case_id=:absorb"
                ),
                {"keep": keep, "absorb": absorb},
            )
            conn.execute(
                text("DELETE FROM supportiq.review_case WHERE id=:absorb"),
                {"absorb": absorb},
            )
            row = conn.execute(
                text("""
                UPDATE supportiq.review_case SET revision=revision+1,lifecycle='investigating',
                    decided_at=:now, disposition=NULL, severity='unrated', reproduction_id=NULL
                WHERE id=:id RETURNING *
            """),
                {"id": keep, "now": now},
            ).one()
            return self._decision(owner, row, (*left, *right))

    def dashboard(self, owner: OwnerReviewContext, window: ReviewWindow):
        """Fixed coarse cells. No exports or persistence of derived counts."""
        if owner.review_domain_id != window.review_domain_id:
            raise PermissionError("review window is outside the authorized domain")
        with self._transaction(owner, readonly=True) as (conn, now):
            rows = self._rows(conn, window, now)
            detached = conn.execute(
                text("""
                SELECT count(*),min(created_at) FROM supportiq.review_detached_feedback
                WHERE created_at >= :start AND created_at < :end AND created_at > :cutoff
            """),
                {
                    "start": window.start_inclusive,
                    "end": min(now, window.end_exclusive),
                    "cutoff": now - FEEDBACK_TTL,
                },
            ).one()
            cells = []
            total = len(rows)
            no_evidence = sum(row.reason is not None for row in rows)
            expiry = min((r.created_at + OBSERVATION_TTL for r in rows), default=now)
            # Suppress the complementary parent total when a small child could be inferred.
            visible = no_evidence >= 3 and total - no_evidence >= 3
            for metric, count in (
                ("observations", total),
                ("no_evidence", no_evidence),
            ):
                cells.append(
                    DashboardAggregate(
                        schema_version=1,
                        window=window,
                        metric=metric,
                        denominator_unit="persisted_observations",
                        disclosure="visible" if visible else "suppressed",
                        numerator=count if visible else None,
                        denominator=total if visible else None,
                        expires_at=expiry,
                    )
                )
            count, first = detached
            cells.append(
                DashboardAggregate(
                    schema_version=1,
                    window=window,
                    metric="detached_feedback",
                    denominator_unit="feedback_records",
                    disclosure="visible" if count >= 3 else "suppressed",
                    numerator=count if count >= 3 else None,
                    denominator=count if count >= 3 else None,
                    expires_at=first + FEEDBACK_TTL if first else now,
                )
            )
            return tuple(cells)
