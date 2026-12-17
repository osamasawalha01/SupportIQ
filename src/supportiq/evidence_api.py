"""Loopback FastAPI boundary for the evidence-first MVP."""

import argparse
import asyncio
import hmac
import json
import logging
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, asynccontextmanager
from functools import partial
from pathlib import Path
from time import perf_counter
from uuid import UUID, uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.types import ASGIApp, Receive, Scope, Send

from supportiq.compute_device import CUDA_UNAVAILABLE, CudaUnavailableError
from supportiq.data.retrieval_context import RetrievalExecutionError
from supportiq.evidence_contracts import (
    ChatEvent,
    ErrorCode,
    EvidenceError,
    EvidenceQuery,
    EvidenceResult,
    FeedbackReceipt,
    FeedbackSubmission,
    Health,
)
from supportiq.evidence_feedback import (
    FEEDBACK_DEADLINE,
    OBSERVATION_DEADLINE,
    FeedbackBusy,
    FeedbackDeadline,
    FeedbackWorker,
    SessionFeedback,
    query_language,
)
from supportiq.evidence_service import (
    CANDIDATE_PROFILE,
    DEFAULT_EVIDENCE_PROFILE,
    open_evidence_service,
)
from supportiq.evidence_web import mount_evidence_web
from supportiq.persistence import (
    FeedbackRepository,
    GrantPersistenceError,
    InvalidCapability,
    RecordConflict,
    UnknownEvidence,
)
from supportiq.telemetry import RequestTelemetry, emit, local_telemetry

SEARCH = "/v1/evidence/search"
FEEDBACK = "/v1/feedback"
EVENTS = "/v1/conversation/events"
BODY_LIMIT = 32 * 1024
FEEDBACK_BODY_LIMIT = 2 * 1024
LOG = logging.getLogger("supportiq.evidence")
FAILURES = {
    "invalid_request": 422,
    "unsupported_media_type": 415,
    "body_too_large": 413,
    "not_ready": 503,
    "busy": 503,
    "retrieval_unavailable": 503,
    "deadline_exceeded": 504,
    "integrity_error": 500,
    "internal_error": 500,
    "feedback_unavailable": 503,
    "invalid_feedback_capability": 403,
    "feedback_citation_unavailable": 422,
    "feedback_conflict": 409,
}


def event(name: str, **values) -> None:
    try:
        LOG.info(json.dumps({"event": name, **values}, allow_nan=False))
    except Exception:
        pass


def failure(code: ErrorCode, request_id: str) -> JSONResponse:
    event("request_rejected", code=code, request_id=request_id)
    emit("rejected", code, request_id=request_id)
    return JSONResponse(
        EvidenceError(code=code, request_id=request_id).model_dump(),
        status_code=FAILURES[code],
        headers={"Cache-Control": "no-store"},
    )


class SearchBodyLimit:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        path = scope.get("path")
        if (
            scope["type"] != "http"
            or scope.get("method") != "POST"
            or path not in (SEARCH, FEEDBACK, EVENTS)
        ):
            await self.app(scope, receive, send)
            return
        limit = BODY_LIMIT if path == SEARCH else FEEDBACK_BODY_LIMIT
        request_id = scope.setdefault("state", {}).setdefault("request_id", uuid4().hex)
        headers = dict(scope["headers"])
        if (
            headers.get(b"content-type", b"").partition(b";")[0].strip().lower()
            != b"application/json"
            or headers.get(b"content-encoding", b"identity").lower() != b"identity"
        ):
            await failure("unsupported_media_type", request_id)(scope, receive, send)
            return
        declared = headers.get(b"content-length")
        if declared is not None:
            if not declared.isdigit() or len(declared) > 10:
                await failure("invalid_request", request_id)(scope, receive, send)
                return
            if int(declared) > limit:
                await failure("body_too_large", request_id)(scope, receive, send)
                return
        body = bytearray()
        try:
            async with asyncio.timeout(5):
                while True:
                    message = await receive()
                    if message["type"] == "http.disconnect":
                        return
                    block = message.get("body", b"")
                    if len(body) + len(block) > limit:
                        await failure("body_too_large", request_id)(
                            scope, receive, send
                        )
                        return
                    body.extend(block)
                    if not message.get("more_body"):
                        break
        except TimeoutError:
            await failure("deadline_exceeded", request_id)(scope, receive, send)
            return

        async def replay():
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        await self.app(scope, replay, send)


class SerialWorker:
    """Own the native stack on a single thread, even after a caller times out."""

    def __init__(self, executor: ThreadPoolExecutor, service) -> None:
        self.executor = executor
        self.service = service
        self.pending: asyncio.Future | None = None

    @property
    def busy(self) -> bool:
        return self.pending is not None and not self.pending.done()

    def submit(self, query: str, request_id: str) -> asyncio.Future:
        self.pending = asyncio.get_running_loop().run_in_executor(
            self.executor, self.service.search, query, request_id
        )
        self.pending.add_done_callback(self._consume)
        return self.pending

    @staticmethod
    def _consume(future: asyncio.Future) -> None:
        if not future.cancelled():
            future.exception()


def create_app(
    loader=None,
    *,
    deadline_seconds: float = 5.0,
    feedback_repository: FeedbackRepository | None = None,
    chat_writer=None,
    frontend_directory: Path | None = None,
) -> FastAPI:
    if loader is None:
        loader = partial(open_evidence_service, Path.cwd())

    # The browser's random tab-local handle never becomes a DB scope or a read grant.
    scope_key = os.urandom(32)

    def scope_for(handle: UUID) -> UUID:
        return UUID(
            bytes=hmac.digest(scope_key, handle.bytes, "sha256")[:16], version=4
        )

    pending_event = None

    async def store_event(handle, kind, language, ms=0):
        nonlocal pending_event
        worker = app.state.feedback_worker
        if (
            not handle
            or not chat_writer
            or not worker
            or (pending_event and not pending_event.done())
        ):
            return False
        pending_event = asyncio.get_running_loop().run_in_executor(
            worker.executor, chat_writer, scope_for(handle), kind, language, ms
        )
        pending_event.add_done_callback(
            lambda f: None if f.cancelled() else f.exception()
        )
        try:
            await asyncio.wait_for(asyncio.shield(pending_event), OBSERVATION_DEADLINE)
        except Exception:
            return False
        return True

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        started = perf_counter()
        app.state.worker = None
        app.state.feedback_worker = None
        app.state.startup_problem = None
        loop = asyncio.get_running_loop()
        with ExitStack() as stack:
            executor = stack.enter_context(
                ThreadPoolExecutor(max_workers=1, thread_name_prefix="evidence")
            )
            if feedback_repository is not None:
                feedback_executor = stack.enter_context(
                    ThreadPoolExecutor(max_workers=1, thread_name_prefix="feedback")
                )
                app.state.feedback_worker = FeedbackWorker(
                    feedback_executor, feedback_repository
                )
            manager = None
            try:
                manager = loader()
                service = await loop.run_in_executor(executor, manager.__enter__)
            except Exception as error:
                if isinstance(error, CudaUnavailableError):
                    app.state.startup_problem = "cuda_unavailable"
                    logging.getLogger(__name__).warning(CUDA_UNAVAILABLE)
                event("startup_unavailable")
                emit("readiness", "unavailable", elapsed=perf_counter() - started)
                yield
                return
            app.state.worker = SerialWorker(executor, service)
            emit("readiness", "ready", elapsed=perf_counter() - started)
            try:
                yield
            finally:
                app.state.worker = None
                try:
                    await loop.run_in_executor(
                        executor, manager.__exit__, None, None, None
                    )
                except Exception:
                    event("shutdown_cleanup_failed")
                    emit("readiness", "cleanup_failed")

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None)
    app.add_middleware(SearchBodyLimit)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
    app.add_middleware(RequestTelemetry)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, _error: RequestValidationError):
        return failure(
            "invalid_request", getattr(request.state, "request_id", uuid4().hex)
        )

    @app.get("/health/live")
    async def live() -> Health:
        return Health(status="live")

    @app.post(EVENTS, status_code=204)
    async def chat_event(body: ChatEvent, request: Request):
        if not await store_event(body.conversation, body.kind, body.language):
            return failure("feedback_unavailable", request.state.request_id)

    @app.get("/health/ready", response_model=Health, responses={503: {"model": Health}})
    async def ready():
        worker = app.state.worker
        if worker is None:
            return JSONResponse(
                Health(
                    status="unavailable", problem=app.state.startup_problem
                ).model_dump(),
                status_code=503,
            )
        if getattr(app.state, "private_workspace", False):
            return JSONResponse({"status": "ready"})
        return Health(
            status="ready",
            conversation_monitoring=chat_writer is not None,
            release_id=worker.service.selected.release_id,
            compute_device=worker.service.compute_device,
        )

    @app.post(
        SEARCH,
        response_model=EvidenceResult,
        responses={
            status: {"model": EvidenceError}
            for status in (413, 415, 422, 500, 503, 504)
        },
    )
    async def search(body: EvidenceQuery, request: Request):
        request_id = request.state.request_id
        arrival = perf_counter()

        async def rejected(reason):
            await store_event(
                body.conversation,
                reason,
                query_language(body.query),
                round((perf_counter() - arrival) * 1000),
            )
            return failure(reason, request_id)

        worker = app.state.worker
        if worker is None:
            return await rejected("not_ready")
        if worker.busy:
            emit(
                "worker",
                "busy",
                route="search",
                worker="retrieval",
                request_id=request_id,
            )
            return await rejected("busy")
        started = perf_counter()
        emit(
            "worker",
            "admitted",
            route="search",
            worker="retrieval",
            request_id=request_id,
        )
        try:
            result = await asyncio.wait_for(
                asyncio.shield(worker.submit(body.retrieval_query, request_id)),
                timeout=deadline_seconds,
            )
        except TimeoutError:
            emit(
                "worker",
                "deadline",
                route="search",
                worker="retrieval",
                request_id=request_id,
            )
            return await rejected("deadline_exceeded")
        except RetrievalExecutionError:
            return await rejected("retrieval_unavailable")
        except ValueError:
            return await rejected("integrity_error")
        except Exception:
            return await rejected("internal_error")
        emit(
            "worker",
            "completed",
            route="search",
            worker="retrieval",
            request_id=request_id,
            elapsed=perf_counter() - started,
        )
        if hasattr(request.state, "chat_live") and not request.state.chat_live():
            return failure("invalid_request", request_id)
        feedback_worker = app.state.feedback_worker
        payload = result.model_dump(mode="json", exclude={"feedback"})
        outcome = "disabled"
        if feedback_worker is not None:
            try:
                grant = await feedback_worker.run(
                    feedback_worker.service.observe,
                    result,
                    query_language(body.query),
                    worker.service.profile_sha256,
                    scope_for(body.conversation)
                    if body.conversation and chat_writer
                    else None,
                    deadline=OBSERVATION_DEADLINE,
                    request_id=request_id,
                    operation="grant",
                )
                payload["feedback"] = grant.model_dump(mode="json")
                outcome = "issued"
            except FeedbackBusy:
                outcome = "busy"
            except FeedbackDeadline:
                outcome = "deadline"
            except GrantPersistenceError as error:
                outcome = error.outcome
            except Exception:
                outcome = "unknown"
        emit("grant_response", outcome, route="search", request_id=request_id)
        return JSONResponse(
            payload,
            headers={"Cache-Control": "no-store"},
        )

    @app.post(
        FEEDBACK,
        response_model=FeedbackReceipt,
        responses={
            status: {"model": EvidenceError}
            for status in (403, 409, 413, 415, 422, 503, 504)
        },
    )
    async def feedback(body: FeedbackSubmission, request: Request):
        request_id = request.state.request_id
        worker = app.state.feedback_worker
        if worker is None:
            return failure("feedback_unavailable", request_id)
        try:
            await worker.run(
                worker.service.submit,
                body,
                deadline=FEEDBACK_DEADLINE,
                request_id=request_id,
            )
        except InvalidCapability:
            return failure("invalid_feedback_capability", request_id)
        except UnknownEvidence:
            return failure("feedback_citation_unavailable", request_id)
        except RecordConflict:
            return failure("feedback_conflict", request_id)
        except Exception:
            return failure("feedback_unavailable", request_id)
        return JSONResponse(
            FeedbackReceipt(status="saved").model_dump(),
            headers={"Cache-Control": "no-store"},
        )

    app.state.chat_search = search
    app.state.chat_feedback = feedback
    app.state.chat_event = chat_event
    app.state.monitoring = chat_writer is not None
    if frontend_directory is not None:
        mount_evidence_web(app, frontend_directory)
    return app


def main() -> None:
    import uvicorn

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--profile",
        choices=("selected", CANDIDATE_PROFILE),
        default=DEFAULT_EVIDENCE_PROFILE,
    )
    parser.add_argument(
        "--compute-device",
        choices=("auto", "cpu", "cuda"),
        default="auto",
        help="query encoder device selected at startup (restart to change)",
    )
    parser.add_argument(
        "--feedback-database",
        help="enable structured feedback using this local database",
    )
    parser.add_argument("--feedback-port", type=int, default=5432)
    parser.add_argument(
        "--frontend",
        type=Path,
        help="serve a built React workspace on this loopback listener",
    )
    parser.add_argument(
        "--owner-cert",
        type=Path,
        help="enable the Admin gateway with this trusted localhost certificate",
    )
    parser.add_argument(
        "--owner-key", type=Path, help="TLS private key for the Admin gateway"
    )
    args = parser.parse_args()
    if bool(args.owner_cert) != bool(args.owner_key) or (
        args.owner_cert and not args.frontend
    ):
        parser.error(
            "the Admin gateway requires --frontend, --owner-cert and --owner-key together"
        )
    os.environ.update(
        HF_HUB_OFFLINE="1",
        HF_HUB_DISABLE_TELEMETRY="1",
        TRANSFORMERS_OFFLINE="1",
        LANGSMITH_TRACING="false",
        LANGCHAIN_TRACING_V2="false",
    )
    logging.basicConfig(level=logging.WARNING)
    engine = repository = None
    if args.feedback_database:
        if not args.owner_cert:
            parser.error(
                "Persistent monitoring requires the authenticated HTTPS gateway."
            )
        from getpass import getpass

        try:
            from supportiq.postgres import PostgresOperationalRepository, local_engine
        except ImportError:
            parser.error("feedback requires the optional persistence extra")
        engine = local_engine(
            "supportiq_app",
            getpass("Application role password: "),
            database=args.feedback_database,
            port=args.feedback_port,
            feedback_runtime=True,
        )
        repository = PostgresOperationalRepository(engine)
    else:
        repository = SessionFeedback()
    try:
        app = create_app(
            partial(
                open_evidence_service,
                Path.cwd(),
                profile=args.profile,
                compute_mode=args.compute_device,
            ),
            feedback_repository=repository,
            chat_writer=repository.record_chat_event if engine is not None else None,
            frontend_directory=args.frontend,
        )
        if args.owner_cert:
            from supportiq.owner_account import ACCOUNT, OwnerAccount
            from supportiq.owner_web import mount_owner_gateway
            from supportiq.users import Users

            directory = Users(
                ACCOUNT.with_name("users.json"), OwnerAccount.load(ACCOUNT).username
            )
            app.state.private_workspace = True
            mount_owner_gateway(app, 8000, users=directory)
        with local_telemetry("evidence"):
            uvicorn.run(
                app,
                host="127.0.0.1",
                port=8000,
                workers=1,
                # Windows Proactor can leave TLS transports open after browser resets.
                loop="asyncio:SelectorEventLoop"
                if sys.platform == "win32" and args.owner_cert
                else "auto",
                timeout_graceful_shutdown=5,
                access_log=False,
                proxy_headers=False,
                ssl_certfile=args.owner_cert,
                ssl_keyfile=args.owner_key,
            )
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    main()
