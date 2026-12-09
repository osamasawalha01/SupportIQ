"""Short-lived feedback capabilities and a bounded, separate database worker."""

import asyncio
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from secrets import token_urlsafe
from time import monotonic
from uuid import uuid4

from supportiq.evidence_contracts import (
    EvidenceResult,
    FeedbackGrant,
    FeedbackSubmission,
)
from supportiq.persistence import FeedbackRepository, GrantPersistenceError
from supportiq.schemas.persistence import Language, Observation
from supportiq.telemetry import emit

CAPABILITY_TTL = timedelta(minutes=10)
OBSERVATION_DEADLINE = 0.35
FEEDBACK_DEADLINE = 0.75


def query_language(query: str) -> Language:
    arabic = any("\u0600" <= char <= "\u06ff" and char.isalpha() for char in query)
    latin = any("A" <= char <= "Z" or "a" <= char <= "z" for char in query)
    if arabic:
        return "mixed" if latin else "ar"
    return "en" if latin else "und"


class EvidenceFeedback:
    def __init__(self, repository: FeedbackRepository) -> None:
        self.repository = repository

    def observe(
        self, result: EvidenceResult, language: Language, profile_sha256: str
    ) -> FeedbackGrant:
        record = Observation(
            observation_id=uuid4(),
            release_id=result.release_id,
            profile_sha256=profile_sha256,
            language=language,
            latency_ms=round(result.retrieval_ms),
            citations=tuple(item.chunk_id for item in result.evidence),
            unanswered_reason=None if result.evidence else "no_eligible_evidence",
        )
        grant = FeedbackGrant(
            capability=token_urlsafe(32),
            expires_at=datetime.now(UTC) + CAPABILITY_TTL,
        )
        self.repository.issue_feedback_observation(
            uuid4(),
            record,
            sha256(grant.capability.encode("ascii")).hexdigest(),
            grant.expires_at,
        )
        return grant

    def submit(self, body: FeedbackSubmission) -> None:
        digest = sha256(body.capability.encode("ascii")).hexdigest()
        self.repository.submit_capability_feedback(digest, body.code, body.citation)


class FeedbackBusy(RuntimeError):
    """A previous operation still owns the database worker."""


class FeedbackDeadline(TimeoutError):
    """The request stopped waiting while database work retained the slot."""


class FeedbackWorker:
    def __init__(
        self, executor: ThreadPoolExecutor, repository: FeedbackRepository
    ) -> None:
        self.executor = executor
        self.service = EvidenceFeedback(repository)
        self.pending: asyncio.Future | None = None

    async def run[T](
        self,
        action: Callable[..., T],
        *args,
        deadline: float,
        request_id: str = "",
        operation: str = "feedback",
    ) -> T:
        if self.pending is not None and not self.pending.done():
            emit(
                "worker",
                "busy",
                request_id=request_id,
                route="search" if operation == "grant" else "feedback",
                worker=operation,
            )
            raise FeedbackBusy
        started = monotonic()
        route = "search" if operation == "grant" else "feedback"
        emit("worker", "admitted", request_id=request_id, route=route, worker=operation)
        self.pending = asyncio.get_running_loop().run_in_executor(
            self.executor, action, *args
        )

        def finished(future):
            outcome = "cancelled"
            if not future.cancelled():
                error = future.exception()
                outcome = (
                    error.outcome
                    if isinstance(error, GrantPersistenceError)
                    else "unknown"
                    if error
                    else "committed"
                )
            emit(
                f"{operation}_worker",
                outcome,
                request_id=request_id,
                route=route,
                elapsed=monotonic() - started,
            )

        self.pending.add_done_callback(finished)
        timeout = asyncio.timeout(deadline)
        try:
            async with timeout:
                return await asyncio.shield(self.pending)
        except TimeoutError:
            if timeout.expired():
                emit(
                    "worker",
                    "deadline",
                    request_id=request_id,
                    route=route,
                    worker=operation,
                )
                raise FeedbackDeadline from None
            raise
