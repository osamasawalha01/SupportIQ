"""Loopback FastAPI boundary for the evidence-first MVP."""

import argparse
import asyncio
import json
import logging
import os
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from functools import partial
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.types import ASGIApp, Receive, Scope, Send

from supportiq.data.retrieval_context import RetrievalExecutionError
from supportiq.evidence_contracts import (
    ErrorCode,
    EvidenceError,
    EvidenceQuery,
    EvidenceResult,
    Health,
)
from supportiq.evidence_service import (
    CANDIDATE_PROFILE,
    DEFAULT_EVIDENCE_PROFILE,
    open_evidence_service,
)

SEARCH = "/v1/evidence/search"
BODY_LIMIT = 32 * 1024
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
}


def event(name: str, **values) -> None:
    LOG.info(json.dumps({"event": name, **values}, allow_nan=False))


def failure(code: ErrorCode, request_id: str) -> JSONResponse:
    event("request_rejected", code=code, request_id=request_id)
    return JSONResponse(
        EvidenceError(code=code, request_id=request_id).model_dump(),
        status_code=FAILURES[code],
        headers={"Cache-Control": "no-store"},
    )


class SearchBodyLimit:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (scope["type"], scope.get("method"), scope.get("path")) != (
            "http",
            "POST",
            SEARCH,
        ):
            await self.app(scope, receive, send)
            return
        request_id = uuid4().hex
        scope.setdefault("state", {})["request_id"] = request_id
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
            if int(declared) > BODY_LIMIT:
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
                    if len(body) + len(block) > BODY_LIMIT:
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


def create_app(loader=None, *, deadline_seconds: float = 5.0) -> FastAPI:
    if loader is None:
        loader = partial(open_evidence_service, Path.cwd())

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        started = perf_counter()
        app.state.worker = None
        loop = asyncio.get_running_loop()
        with ThreadPoolExecutor(
            max_workers=1, thread_name_prefix="evidence"
        ) as executor:
            manager = None
            try:
                manager = loader()
                service = await loop.run_in_executor(executor, manager.__enter__)
            except Exception:
                event("startup_unavailable")
                yield
                return
            app.state.worker = SerialWorker(executor, service)
            event(
                "startup_ready",
                release_id=service.selected.release_id,
                duration_ms=round((perf_counter() - started) * 1000, 3),
            )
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

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None)
    app.add_middleware(SearchBodyLimit)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])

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
                Health(status="unavailable").model_dump(), status_code=503
            )
        return Health(status="ready", release_id=worker.service.selected.release_id)

    @app.post(
        SEARCH,
        response_model=EvidenceResult,
        responses={
            status: {"model": EvidenceError} for status in set(FAILURES.values())
        },
    )
    async def search(body: EvidenceQuery, request: Request):
        request_id = request.state.request_id
        worker = app.state.worker
        if worker is None:
            return failure("not_ready", request_id)
        if worker.busy:
            return failure("busy", request_id)
        started = perf_counter()
        try:
            result = await asyncio.wait_for(
                asyncio.shield(worker.submit(body.query, request_id)),
                timeout=deadline_seconds,
            )
        except TimeoutError:
            return failure("deadline_exceeded", request_id)
        except RetrievalExecutionError:
            return failure("retrieval_unavailable", request_id)
        except ValueError:
            return failure("integrity_error", request_id)
        except Exception:
            return failure("internal_error", request_id)
        event(
            "retrieval_finished",
            request_id=request_id,
            status=result.status,
            count=len(result.evidence),
            release_id=result.release_id,
            retrieval_ms=round(result.retrieval_ms, 3),
            duration_ms=round((perf_counter() - started) * 1000, 3),
        )
        return JSONResponse(
            result.model_dump(mode="json"), headers={"Cache-Control": "no-store"}
        )

    return app


def main() -> None:
    import uvicorn

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--profile",
        choices=("selected", CANDIDATE_PROFILE),
        default=DEFAULT_EVIDENCE_PROFILE,
    )
    args = parser.parse_args()
    os.environ.update(
        HF_HUB_OFFLINE="1",
        HF_HUB_DISABLE_TELEMETRY="1",
        TRANSFORMERS_OFFLINE="1",
        LANGSMITH_TRACING="false",
        LANGCHAIN_TRACING_V2="false",
    )
    logging.basicConfig(level=logging.WARNING)
    LOG.setLevel(logging.INFO)
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(message)s"))
    LOG.addHandler(handler)
    LOG.propagate = False
    uvicorn.run(
        create_app(partial(open_evidence_service, Path.cwd(), profile=args.profile)),
        host="127.0.0.1",
        port=8000,
        workers=1,
        access_log=False,
        proxy_headers=False,
    )


if __name__ == "__main__":
    main()
