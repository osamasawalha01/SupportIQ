"""Serialize disclosure decisions without retaining counts or operational rows."""

import hmac
import os
import sqlite3
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import UUID, uuid4

from supportiq.schemas.dashboard import (
    Fraction,
    OperationalCohort,
    OperationalMeasurement,
)

MAX_ROWS = 10_000


class DashboardUnavailable(RuntimeError):
    """An operational snapshot cannot safely be disclosed."""


class DashboardAccessDenied(RuntimeError):
    """The configured owner does not authorize this read."""


@dataclass(frozen=True)
class CohortSnapshot:
    observed_at: datetime
    members: tuple[tuple[UUID, UUID, bool], ...]


type SnapshotLoader = Callable[[OperationalCohort], CohortSnapshot]


def _monday(now: datetime) -> date:
    today = now.astimezone(UTC).date()
    return today - timedelta(days=today.weekday())


def closed_cohort(now: datetime) -> OperationalCohort:
    return OperationalCohort(
        schema_version=1, week_start_utc=_monday(now) - timedelta(days=7)
    )


def _available_at(cohort: OperationalCohort) -> datetime:
    return datetime.combine(cohort.end_exclusive_utc, time(), UTC) + timedelta(days=1)


class CohortReleaseGuard:
    """A one-cohort ledger with a separately stored authenticated witness."""

    def __init__(self, database: Path, witness: Path, key: bytes, domain: UUID):
        if len(key) < 32 or database.resolve() == witness.resolve():
            raise ValueError("invalid dashboard release guard configuration")
        self.database = database
        self.witness = witness
        self.key = key
        self.domain = domain

    def _connect(self):
        # An unavailable guard must not be silently recreated by sqlite3.connect.
        connection = sqlite3.connect(
            self.database.absolute().as_uri() + "?mode=rw", uri=True, timeout=0.2
        )
        connection.execute("PRAGMA synchronous=FULL")
        return connection

    def _sign(self, row: tuple) -> bytes:
        return (
            hmac.digest(
                self.key, ("supportiq-dashboard-v1|" + "|".join(row)).encode(), "sha256"
            )
            .hex()
            .encode("ascii")
        )

    def _update_witness(self, row: tuple) -> None:
        temp = None
        try:
            with NamedTemporaryFile(
                dir=self.witness.parent,
                prefix=".dashboard-",
                suffix=".tmp",
                delete=False,
            ) as stream:
                temp = Path(stream.name)
                stream.write(self._sign(row))
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp, self.witness)
        finally:
            if temp is not None:
                temp.unlink(missing_ok=True)

    def initialize(self, now: datetime) -> None:
        """Explicit bootstrap or recovery into new files. Burn the current UTC week."""
        if self.witness.exists():
            raise FileExistsError("dashboard witness already exists")
        self.database.touch(exist_ok=False)
        row = (uuid4().hex, self.domain.hex, _monday(now).isoformat(), "withheld", "")
        with closing(self._connect()) as conn, conn:
            conn.execute(
                "CREATE TABLE guard (singleton INTEGER PRIMARY KEY CHECK(singleton=1), "
                "instance TEXT NOT NULL, domain TEXT NOT NULL, week TEXT NOT NULL, "
                "state TEXT NOT NULL CHECK(state IN ('visible','withheld')), mark TEXT NOT NULL)"
            )
            conn.execute("INSERT INTO guard VALUES (1, ?, ?, ?, ?, ?)", row)
            self._update_witness(row)

    def _membership(self, cohort: OperationalCohort, snapshot: CohortSnapshot):
        if len(snapshot.members) > MAX_ROWS:
            raise DashboardUnavailable
        digest = hmac.new(self.key, digestmod="sha256")
        digest.update(
            b"no_eligible_evidence_rate:v1\0"
            + self.domain.bytes
            + cohort.week_start_utc.isoformat().encode()
        )
        missing = 0
        last = None
        for scope, observation, no_evidence in sorted(snapshot.members):
            member = (scope, observation)
            if last == member:
                raise DashboardUnavailable
            digest.update(scope.bytes + observation.bytes + bytes((no_evidence,)))
            missing += no_evidence
            last = member
        return digest.hexdigest(), missing, len(snapshot.members)

    def release(self, now: datetime, load: SnapshotLoader) -> OperationalMeasurement:
        cohort = closed_cohort(now)
        value = None
        if now >= _available_at(cohort):
            try:
                value = self._release(now, cohort, load)
            except (OSError, sqlite3.Error, ValueError, TypeError):
                raise DashboardUnavailable from None
        return OperationalMeasurement(
            schema_version=1,
            cohort=cohort,
            metric="no_eligible_evidence_rate",
            state="visible" if value else "suppressed",
            value=value,
        )

    def _release(self, now, cohort, load):
        with closing(self._connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT instance,domain,week,state,mark FROM guard WHERE singleton=1"
            ).fetchone()
            with self.witness.open("rb") as witness:
                signed = witness.read(65)
            if (
                row is None
                or row[1] != self.domain.hex
                or not hmac.compare_digest(signed, self._sign(row))
            ):
                raise DashboardUnavailable
            instance, domain, previous, state, previous_mark = row
            week = cohort.week_start_utc.isoformat()
            if week < previous or (week == previous and state == "withheld"):
                return None

            # Take the authoritative snapshot inside the serialized decision boundary.
            snapshot = load(cohort)
            if (
                abs(snapshot.observed_at - now) > timedelta(seconds=5)
                or closed_cohort(snapshot.observed_at) != cohort
                or snapshot.observed_at < _available_at(cohort)
            ):
                raise DashboardUnavailable
            mark, missing, total = self._membership(cohort, snapshot)
            eligible = missing >= 3 and total - missing >= 3
            if week == previous:
                eligible = eligible and hmac.compare_digest(mark, previous_mark)
            result = (
                instance,
                domain,
                week,
                "visible" if eligible else "withheld",
                mark if eligible else "",
            )
            if result != row:
                conn.execute(
                    "UPDATE guard SET week=?,state=?,mark=? WHERE singleton=1",
                    result[2:],
                )
                # Publish the witness before committing SQLite. An interruption
                # between them produces a mismatch and fails closed on restart.
                self._update_witness(result)
            return Fraction(numerator=missing, denominator=total) if eligible else None
