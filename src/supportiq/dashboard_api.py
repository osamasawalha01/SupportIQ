"""Separate loopback dashboard API. Starting it never starts evidence retrieval."""

import argparse
import asyncio
import os
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from getpass import getpass
from pathlib import Path
from time import monotonic
from uuid import UUID

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import ClientDisconnect

from supportiq.administration import Conversations, Preference, ProviderState, providers
from supportiq.dashboard_auth import (
    AuthenticationDenied,
    LoginLimited,
    OwnerSessions,
)
from supportiq.dashboard_release import (
    CohortReleaseGuard,
    DashboardAccessDenied,
    DashboardUnavailable,
    SnapshotLoader,
    closed_cohort,
)
from supportiq.data.dashboard_receipts import read_dashboard_receipts
from supportiq.schemas.dashboard import (
    ArtifactUnavailable,
    CorpusManifestView,
    DashboardReceiptViews,
    DashboardStatus,
    OperationalMeasurement,
    OwnerLogin,
    SessionGrant,
)
from supportiq.telemetry import RequestTelemetry, emit, local_telemetry

SESSION = "/v1/dashboard/session"
OPERATIONS = "/v1/dashboard/operations"
LOGIN_LIMIT = 256


def _now() -> datetime:
    return datetime.now(UTC)


async def _login_body(request: Request, contract=OwnerLogin):
    media_type = (
        request.headers.get("content-type", "").partition(";")[0].strip().lower()
    )
    if media_type != "application/json":
        raise HTTPException(415, "invalid_login_request")
    if request.headers.get("content-encoding", "identity").lower() != "identity":
        raise HTTPException(415, "invalid_login_request")
    declared = request.headers.get("content-length")
    if declared is not None:
        if not declared.isascii() or not declared.isdigit() or len(declared) > 10:
            raise HTTPException(400, "invalid_login_request")
        if int(declared) > LOGIN_LIMIT:
            raise HTTPException(413, "body_too_large")
    body = bytearray()
    try:
        async with asyncio.timeout(2):
            async for chunk in request.stream():
                if len(body) + len(chunk) > LOGIN_LIMIT:
                    raise HTTPException(413, "body_too_large")
                body.extend(chunk)
        return contract.model_validate_json(bytes(body))
    except (ClientDisconnect, ValidationError):
        raise HTTPException(400, "invalid_login_request") from None
    except TimeoutError:
        raise HTTPException(408, "deadline_exceeded") from None


def create_dashboard_app(
    root: Path,
    sessions: OwnerSessions,
    *,
    guard: CohortReleaseGuard | None = None,
    snapshot: SnapshotLoader | None = None,
    conversation_reader=None,
    settings_file: Path | None = None,
    now: Callable[[], datetime] = _now,
    deadline: float = 2.5,
) -> FastAPI:
    if (guard is None) != (snapshot is None):
        raise ValueError("dashboard persistence requires both reader and release guard")
    receipts = read_dashboard_receipts(root)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        with ThreadPoolExecutor(
            max_workers=1, thread_name_prefix="dashboard"
        ) as worker:
            app.state.worker = worker
            app.state.pending = None
            emit("readiness", "ready")
            yield

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    app.add_middleware(RequestTelemetry)

    @app.middleware("http")
    async def boundary(request: Request, call_next):
        if "origin" in request.headers or "sec-fetch-site" in request.headers:
            response = JSONResponse(
                {"detail": "local_client_required"}, status_code=403
            )
        elif request.scope["query_string"]:
            response = JSONResponse(
                {"detail": "query_parameters_not_allowed"}, status_code=400
            )
        else:
            response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response

    def require_owner(request: Request, *, touch: bool = True) -> str:
        headers = request.headers.getlist("authorization")
        scheme, _, token = (
            headers[0].partition(" ") if len(headers) == 1 else ("", "", "")
        )
        try:
            if scheme.lower() != "bearer":
                raise AuthenticationDenied
            sessions.require(token, touch=touch)
        except AuthenticationDenied:
            raise HTTPException(401, "owner_session_required") from None
        return token

    @app.post(SESSION, response_model=SessionGrant)
    async def login(request: Request):
        body = await _login_body(request)
        try:
            return SessionGrant(
                schema_version=1, token=sessions.login(body.secret, body.username)
            )
        except AuthenticationDenied:
            raise HTTPException(401, "owner_login_rejected") from None
        except LoginLimited:
            raise HTTPException(
                429, "owner_login_limited", headers={"Retry-After": "60"}
            ) from None

    @app.delete(SESSION, status_code=204)
    async def logout(request: Request):
        sessions.revoke(require_owner(request))

    @app.get("/v1/dashboard/status", response_model=DashboardStatus)
    async def status(request: Request):
        require_owner(
            request,
            touch=request.headers.getlist("x-supportiq-session-check") != ["passive"],
        )
        return DashboardStatus(
            schema_version=1, persistence="configured" if snapshot else "disabled"
        )

    @app.get("/v1/dashboard/evaluation", response_model=DashboardReceiptViews)
    async def evaluation(request: Request):
        require_owner(request)
        return receipts

    async def owner_work(request, fn, *args):
        require_owner(request)
        pending = app.state.pending
        if pending is not None and not pending.done():
            raise HTTPException(503, "owner_busy")
        task = asyncio.get_running_loop().run_in_executor(app.state.worker, fn, *args)
        app.state.pending = task
        task.add_done_callback(_consume)
        try:
            value = await asyncio.wait_for(asyncio.shield(task), deadline)
        except PermissionError:
            raise HTTPException(403, "owner_domain_denied") from None
        except Exception:
            raise HTTPException(503, "owner_data_unavailable") from None
        require_owner(request)
        return value

    @app.get("/v1/dashboard/conversations", response_model=Conversations)
    async def conversations(request: Request):
        require_owner(request)
        if conversation_reader is None:
            return Conversations(enabled=False, rows=[])
        return await owner_work(request, conversation_reader)

    @app.get("/v1/dashboard/providers", response_model=ProviderState)
    @app.post(
        "/v1/dashboard/providers", response_model=ProviderState, include_in_schema=False
    )
    async def provider_config(request: Request):
        require_owner(request)
        selection = (
            await _login_body(request, Preference) if request.method == "POST" else None
        )
        return await owner_work(
            request,
            providers,
            root,
            settings_file or Path.home() / ".supportiq" / "provider.json",
            selection,
        )

    @app.get(
        "/v1/dashboard/corpus", response_model=CorpusManifestView | ArtifactUnavailable
    )
    async def corpus(request: Request):
        require_owner(request)
        return receipts.corpus

    @app.get(
        OPERATIONS,
        response_model=OperationalMeasurement,
        response_model_exclude_none=True,
    )
    async def operations(request: Request):
        require_owner(request)
        current = now()
        state = "disabled"
        if guard is not None and snapshot is not None:
            state = "unavailable"
            pending = app.state.pending
            if pending is None or pending.done():
                started = monotonic()
                emit(
                    "worker",
                    "admitted",
                    worker="dashboard_snapshot",
                    route="dashboard_operations",
                )
                pending = asyncio.get_running_loop().run_in_executor(
                    app.state.worker, guard.release, current, snapshot
                )
                app.state.pending = pending
                pending.add_done_callback(_consume)
                try:
                    result = await asyncio.wait_for(asyncio.shield(pending), deadline)
                except DashboardAccessDenied:
                    raise HTTPException(403, "owner_domain_denied") from None
                except TimeoutError:
                    emit(
                        "worker",
                        "deadline",
                        worker="dashboard_snapshot",
                        route="dashboard_operations",
                    )
                except DashboardUnavailable:
                    emit(
                        "worker",
                        "unavailable",
                        worker="dashboard_snapshot",
                        route="dashboard_operations",
                    )
                except Exception:
                    # Keep adapter errors and tracebacks away from HTTP and access logs.
                    pass
                else:
                    require_owner(request)
                    emit(
                        "worker",
                        "completed",
                        worker="dashboard_snapshot",
                        route="dashboard_operations",
                        elapsed=monotonic() - started,
                    )
                    return result
            else:
                emit(
                    "worker",
                    "busy",
                    worker="dashboard_snapshot",
                    route="dashboard_operations",
                )
        return OperationalMeasurement(
            schema_version=1,
            cohort=closed_cohort(current),
            metric="no_eligible_evidence_rate",
            state=state,
        )

    return app


def _consume(future: asyncio.Future) -> None:
    if not future.cancelled():
        future.exception()


def main() -> None:
    import uvicorn

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["serve", "initialize-guard"])
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--database")
    parser.add_argument("--database-port", type=int, default=5432)
    parser.add_argument("--owner-id", type=UUID)
    parser.add_argument("--local-account", action="store_true")
    parser.add_argument(
        "--review-monitor",
        action="store_true",
        help="Use the separately authorized reviewer role for redacted conversation details",
    )
    parser.add_argument("--domain-id", type=UUID)
    parser.add_argument("--guard-db", type=Path)
    parser.add_argument("--guard-witness", type=Path)
    args = parser.parse_args()
    guard = snapshot = engine = reviewer_engine = conversation_reader = None
    try:
        if args.database or args.action == "initialize-guard":
            if not (args.domain_id and args.guard_db and args.guard_witness):
                raise ValueError("domain and both guard paths are required")
            guard = CohortReleaseGuard(
                args.guard_db,
                args.guard_witness,
                bytes.fromhex(os.environ["SUPPORTIQ_DASHBOARD_GUARD_KEY"]),
                args.domain_id,
            )
        if args.action == "initialize-guard":
            guard.initialize(_now())
            return
        from supportiq.owner_account import ACCOUNT, OwnerAccount

        sessions = OwnerSessions(
            OwnerAccount.load(ACCOUNT)
            if args.local_account or ACCOUNT.exists()
            else bytes.fromhex(os.environ["SUPPORTIQ_DASHBOARD_OWNER_VERIFIER"])
        )
        if args.database:
            from supportiq.postgres import local_engine
            from supportiq.postgres_dashboard import PostgresDashboardReader
            from supportiq.schemas.knowledge_gap import OwnerReviewContext

            if args.owner_id is None:
                raise ValueError("owner identity is required for persistence")
            engine = local_engine(
                "supportiq_dashboard",
                getpass("Dashboard database password: "),
                database=args.database,
                port=args.database_port,
                feedback_runtime=True,
            )
            snapshot = PostgresDashboardReader(
                engine,
                OwnerReviewContext(
                    schema_version=1,
                    owner_id=args.owner_id,
                    review_domain_id=args.domain_id,
                ),
            )
        if args.review_monitor:
            if not args.database or not isinstance(sessions.verifier, OwnerAccount):
                parser.error("Monitoring requires the database and local Admin account")
            from functools import partial

            from supportiq.postgres_review import PostgresOwnerReview, release_sections

            reviewer_engine = local_engine(
                "supportiq_reviewer",
                getpass("Reviewer database password: "),
                database=args.database,
                port=args.database_port,
                feedback_runtime=True,
            )
            review = PostgresOwnerReview(
                reviewer_engine,
                partial(
                    release_sections, Path.cwd() / "data/processed/releases/cloudflare"
                ),
            )
            context = OwnerReviewContext(
                schema_version=1,
                owner_id=args.owner_id,
                review_domain_id=args.domain_id,
            )
            conversation_reader = partial(review.conversations, context)
        with local_telemetry("dashboard"):
            uvicorn.run(
                create_dashboard_app(
                    Path.cwd(),
                    sessions,
                    guard=guard,
                    snapshot=snapshot,
                    conversation_reader=conversation_reader,
                ),
                host="127.0.0.1",
                port=args.port,
                proxy_headers=False,
                access_log=False,
                limit_concurrency=12,
                timeout_keep_alive=2,
            )
    except (KeyError, TypeError, ValueError, OSError, ImportError) as error:
        parser.exit(
            2, f"Dashboard configuration or startup failed ({type(error).__name__}).\n"
        )
    finally:
        if reviewer_engine is not None:
            reviewer_engine.dispose()
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    main()
