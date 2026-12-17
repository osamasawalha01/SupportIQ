"""Short-lived feedback capabilities and a bounded, separate database worker."""

import asyncio
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from secrets import token_urlsafe
from time import monotonic
from uuid import UUID, uuid4

from supportiq.evidence_contracts import (
    EvidenceResult,
    FeedbackGrant,
    FeedbackSubmission,
)
from supportiq.persistence import (
    FeedbackRepository,
    GrantPersistenceError,
    InvalidCapability,
    RecordConflict,
    UnknownEvidence,
)
from supportiq.schemas.persistence import ChunkId, FeedbackCode, Language, Observation
from supportiq.telemetry import emit

CAPABILITY_TTL = timedelta(minutes=10)
OBSERVATION_DEADLINE = 0.35
FEEDBACK_DEADLINE = 0.75


class SessionFeedback:
    """Bounded, process-only feedback for the single feedback worker."""

    def __init__(self) -> None:
        self._grants: dict[str, tuple[datetime, tuple[str, ...]]] = {}
        self._votes: dict[str, tuple[FeedbackCode, ChunkId | None]] = {}

    def issue_feedback_observation(
        self,
        scope: UUID,
        record: Observation,
        capability_sha256: str,
        expires_at: datetime,
    ) -> None:
        now = datetime.now(UTC)
        for digest, (expiry, _) in list(self._grants.items()):
            if expiry <= now:
                del self._grants[digest]
                self._votes.pop(digest, None)
        if len(self._grants) >= 1024 or capability_sha256 in self._grants:
            raise GrantPersistenceError("unknown")
        self._grants[capability_sha256] = (expires_at, record.citations)

    def submit_capability_feedback(
        self, capability_sha256: str, code: FeedbackCode, citation: ChunkId | None
    ) -> None:
        grant = self._grants.get(capability_sha256)
        if grant is None or grant[0] <= datetime.now(UTC):
            raise InvalidCapability
        if citation is not None and citation not in grant[1]:
            raise UnknownEvidence
        vote = (code, citation)
        if self._votes.setdefault(capability_sha256, vote) != vote:
            raise RecordConflict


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
        self,
        result: EvidenceResult,
        language: Language,
        profile_sha256: str,
        scope: UUID | None = None,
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
            temporary=isinstance(self.repository, SessionFeedback),
        )
        self.repository.issue_feedback_observation(
            scope or uuid4(),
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
