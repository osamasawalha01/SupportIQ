"""Read the minimum private cohort projection using the separate dashboard role."""

from datetime import UTC, datetime, time

from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError

from supportiq.dashboard_release import (
    MAX_ROWS,
    CohortSnapshot,
    DashboardAccessDenied,
    DashboardUnavailable,
)
from supportiq.schemas.dashboard import OperationalCohort
from supportiq.schemas.knowledge_gap import OwnerReviewContext


class PostgresDashboardReader:
    def __init__(self, engine: Engine, owner: OwnerReviewContext):
        self.engine = engine
        self.owner = owner

    def __call__(self, cohort: OperationalCohort) -> CohortSnapshot:
        try:
            with self.engine.begin() as conn:
                conn.execute(
                    text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
                )
                binding = conn.execute(
                    text("""
                    SELECT owner_id,domain_id,CURRENT_USER AS role,transaction_timestamp() AS now
                    FROM supportiq.dashboard_owner
                    """)
                ).one_or_none()
                if binding is None or (
                    binding.owner_id,
                    binding.domain_id,
                    binding.role,
                ) != (
                    self.owner.owner_id,
                    self.owner.review_domain_id,
                    "supportiq_dashboard",
                ):
                    raise DashboardAccessDenied("dashboard owner access denied")
                rows = conn.execute(
                    text("""
                    SELECT scope,id,no_evidence FROM supportiq.dashboard_population
                    WHERE created_at >= :start AND created_at < :end
                    ORDER BY scope,id LIMIT :limit
                    """),
                    {
                        "start": datetime.combine(cohort.week_start_utc, time(), UTC),
                        "end": datetime.combine(cohort.end_exclusive_utc, time(), UTC),
                        "limit": MAX_ROWS + 1,
                    },
                ).all()
                if len(rows) > MAX_ROWS:
                    raise DashboardUnavailable
                return CohortSnapshot(binding.now, tuple(tuple(row) for row in rows))
        except SQLAlchemyError as error:
            if getattr(getattr(error, "orig", None), "sqlstate", None) == "42501":
                raise DashboardAccessDenied("dashboard owner access denied") from None
            raise DashboardUnavailable from None
