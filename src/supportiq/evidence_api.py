"""Loopback FastAPI boundary for the evidence-first MVP."""

import argparse
import asyncio
import json
import logging
import os
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, asynccontextmanager
from functools import partial
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.types import ASGIApp, Receive, Scope, Send

from supportiq.compute_device import CUDA_UNAVAILABLE, CudaUnavailableError
from supportiq.data.retrieval_context import RetrievalExecutionError
from supportiq.evidence_contracts import (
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
            or path not in (SEARCH, FEEDBACK)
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
    frontend_directory: Path | None = None,
) -> FastAPI:
    if loader is None:
        loader = partial(open_evidence_service, Path.cwd())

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
        return Health(
            status="ready",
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
        worker = app.state.worker
        if worker is None:
            return failure("not_ready", request_id)
        if worker.busy:
            emit(
                "worker",
                "busy",
                route="search",
                worker="retrieval",
                request_id=request_id,
            )
            return failure("busy", request_id)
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
                asyncio.shield(worker.submit(body.query, request_id)),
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
            return failure("deadline_exceeded", request_id)
        except RetrievalExecutionError:
            return failure("retrieval_unavailable", request_id)
        except ValueError:
            return failure("integrity_error", request_id)
        except Exception:
            return failure("internal_error", request_id)
        emit(
            "worker",
            "completed",
            route="search",
            worker="retrieval",
            request_id=request_id,
            elapsed=perf_counter() - started,
        )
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
        help="enable the owner gateway with this trusted localhost certificate",
    )
    parser.add_argument(
        "--owner-key", type=Path, help="TLS private key for the owner gateway"
    )
    args = parser.parse_args()
    if bool(args.owner_cert) != bool(args.owner_key) or (
        args.owner_cert and not args.frontend
    ):
        parser.error(
            "the owner gateway requires --frontend, --owner-cert and --owner-key together"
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
    try:
        app = create_app(
            partial(
                open_evidence_service,
                Path.cwd(),
                profile=args.profile,
                compute_mode=args.compute_device,
            ),
            feedback_repository=repository,
            frontend_directory=args.frontend,
        )
        if args.owner_cert:
            from supportiq.owner_web import mount_owner_gateway

            mount_owner_gateway(app, 8000)
        with local_telemetry("evidence"):
            uvicorn.run(
                app,
                host="127.0.0.1",
                port=8000,
                workers=1,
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
