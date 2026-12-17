"""Same-origin browser adapter for the local dashboard service."""

import argparse
import asyncio
import hmac
import re
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path
from secrets import token_urlsafe
from time import monotonic
from uuid import UUID, uuid4

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from pydantic import ValidationError
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import ClientDisconnect

from supportiq import dashboard_client
from supportiq.adam import Chats, protect
from supportiq.administration import Preference
from supportiq.dashboard_auth import IDLE_SECONDS, SESSION_SECONDS
from supportiq.diagnostic_bridge import DiagnosticBridge
from supportiq.diagnostic_mcp_protocol import strict_object
from supportiq.evidence_web import mount_evidence_web
from supportiq.schemas.dashboard import OwnerLogin
from supportiq.schemas.diagnostics import DEADLINE_SECONDS, DiagnosticRequest
from supportiq.telemetry import RequestTelemetry, emit, local_telemetry
from supportiq.users import COMMAND, Change, User, Users

COOKIE = "__Host-supportiq-owner"
PREFIX = "/v1/browser-dashboard"
HANDLE = re.compile(r"[A-Za-z0-9_-]{43}")


@dataclass
class Session:
    bearer: str = field(repr=False)
    csrf: str = field(repr=False)
    absolute: float
    idle: float
    user: User | None = None
    chats: Chats = field(default_factory=Chats, repr=False)
    diagnostic_ticket: UUID | None = None
    pending_diagnostic_ticket: UUID | None = None


async def read_body(request: Request, limit: int) -> bytes:
    if (
        request.headers.get("content-type") != "application/json"
        or request.headers.get("content-encoding", "identity") != "identity"
    ):
        raise ValueError("unsupported owner request")
    body = bytearray()
    async with asyncio.timeout(2):
        async for chunk in request.stream():
            if len(body) + len(chunk) > limit:
                raise ValueError("owner request too large")
            body.extend(chunk)
    return bytes(body)


def mount_owner_gateway(
    app: FastAPI,
    port: int,
    *,
    client=dashboard_client,
    clock=monotonic,
    users: Users | None = None,
    diagnostics: DiagnosticBridge | None = None,
) -> None:
    origin = f"https://localhost:{port}" if port != 443 else "https://localhost"
    sessions: dict[bytes, Session] = {}
    pending: asyncio.Task | None = None
    diagnostic_owner: Session | None = None

    async def dispatch(fn, *args):
        nonlocal pending
        if pending is not None and not pending.done():
            emit("worker", "busy", worker="owner_gateway")
            raise dashboard_client.DashboardRejected(503)
        emit("worker", "admitted", worker="owner_gateway")
        pending = asyncio.create_task(asyncio.to_thread(fn, *args))
        # A disconnected browser does not release the upstream slot early.
        pending.add_done_callback(
            lambda task: task.exception() if not task.cancelled() else None
        )
        return await asyncio.shield(pending)

    def boundary(request: Request) -> bool:
        return (
            f"{request.url.scheme}://{request.url.netloc}" == origin
            and not request.url.query
            and request.headers.getlist("x-supportiq") == ["dashboard"]
            and request.headers.getlist("sec-fetch-site") == ["same-origin"]
            and request.headers.getlist("origin") in ([origin], [])
            and (
                request.method == "GET" or request.headers.getlist("origin") == [origin]
            )
        )

    def drop(digest: bytes) -> None:
        session = sessions.pop(digest, None)
        if (
            diagnostics is not None
            and diagnostics.active is not None
            and session is diagnostic_owner
        ):
            diagnostics.active.cancel()

    def purge(now: float) -> None:
        for digest, session in list(sessions.items()):
            if now >= min(session.idle, session.absolute):
                drop(digest)

    def lookup(request: Request):
        purge(clock())
        handle = request.cookies.get(COOKIE, "")
        digest = (
            sha256(handle.encode("ascii")).digest() if HANDLE.fullmatch(handle) else b""
        )
        session = sessions.get(digest)
        if (
            session
            and session.user
            and users.rows.get(session.user.id) is not session.user
        ):
            drop(digest)
            return digest, None
        return digest, session

    attempts = []

    def limited():
        now = clock()
        attempts[:] = [t for t in attempts if now - t < 60]
        if len(attempts) >= 5:
            return True
        attempts.append(now)
        return False

    def invalid(status: int = 401) -> Response:
        return JSONResponse(
            {
                "error": {
                    400: "invalid",
                    401: "session_required",
                    403: "forbidden",
                    429: "limited",
                    503: "unavailable",
                }[status]
            },
            status_code=status,
        )

    def session_data(session: Session) -> dict:
        return {
            **(
                {
                    "role": "user" if session.user else "admin",
                    "temporary": bool(session.user and session.user.temporary),
                }
                if users
                else {}
            ),
            "csrf": session.csrf,
            "remaining_ms": max(
                0, int((min(session.idle, session.absolute) - clock()) * 1000)
            ),
        }

    def csrf_ok(request: Request, session: Session) -> bool:
        csrf = request.headers.getlist("x-csrf-token")
        return (
            len(csrf) == 1
            and HANDLE.fullmatch(csrf[0]) is not None
            and hmac.compare_digest(csrf[0], session.csrf)
        )

    @app.post(f"{PREFIX}/login", include_in_schema=False)
    async def login(request: Request):
        if not boundary(request):
            return invalid(403)
        try:
            body = OwnerLogin.model_validate_json(await read_body(request, 256))
        except (ValueError, ValidationError, TimeoutError, ClientDisconnect):
            return invalid(400)
        started = clock()
        user = None
        if users and (not body.username or limited()):
            return invalid(429 if body.username else 400)
        try:
            if users:
                user = await dispatch(users.login, body.username, body.secret)
            if not user:
                grant = await dispatch(
                    client.sign_in,
                    body.secret,
                    *([body.username] if body.username else []),
                )
        except PermissionError:
            return invalid()
        except dashboard_client.DashboardRejected as exc:
            return invalid(exc.status if exc.status in (400, 401, 429) else 503)
        previous, _ = lookup(request)
        drop(previous)
        if len(sessions) >= 4:
            drop(next(iter(sessions)))
        handle = token_urlsafe(32)
        session = Session(
            "" if user else grant.token,
            token_urlsafe(32),
            started
            + (
                SESSION_SECONDS
                if user
                else min(grant.expires_in_seconds, SESSION_SECONDS)
            ),
            started + IDLE_SECONDS,
            user=user,
        )
        sessions[sha256(handle.encode("ascii")).digest()] = session
        response = JSONResponse(session_data(session))
        response.set_cookie(
            COOKIE, handle, secure=True, httponly=True, samesite="strict"
        )
        return response

    reads = {
        "session": lambda bearer: client.status(bearer, passive=True),
        "evaluation": client.evaluation,
        "operations": client.operations,
    }

    async def authorized(request: Request, operation: str):
        if not boundary(request):
            return invalid(403)
        digest, session = lookup(request)
        if session is None:
            return invalid()
        if request.method == "POST" and not csrf_ok(request, session):
            return invalid(403)
        if operation == "logout":
            drop(digest)
            try:
                if not session.user:
                    await dispatch(client.sign_out, session.bearer)
            except dashboard_client.DashboardRejected:
                pass
            response = Response(status_code=204)
            response.delete_cookie(
                COOKIE, secure=True, httponly=True, samesite="strict"
            )
            return response
        if session.user and operation == "session":
            return JSONResponse(session_data(session))
        if session.user and operation != "password":
            return invalid(403)
        try:
            if users and operation in ("users", "manage", "password"):
                if operation == "password":
                    if not session.user:
                        return invalid(403)
                    if limited():
                        return invalid(429)
                    command = Change.model_validate_json(await read_body(request, 2048))
                    if lookup(request)[1] is not session:
                        return invalid()
                    await dispatch(users.apply, command, session.user)
                    drop(digest)
                    return JSONResponse({"changed": True})
                command = (
                    COMMAND.validate_json(await read_body(request, 2048))
                    if operation == "manage"
                    else None
                )
                await dispatch(client.status, session.bearer)
                if lookup(request)[1] is not session:
                    return invalid()
                if command:
                    await dispatch(users.apply, command)
                if lookup(request)[1] is not session:
                    return invalid()
                session.idle = clock() + IDLE_SECONDS
                return JSONResponse({"users": users.public()})
            if operation == "preference":
                try:
                    choice = Preference.model_validate_json(
                        await read_body(request, 256)
                    )
                except (ValueError, TimeoutError, ClientDisconnect):
                    return invalid(400)
                value = await dispatch(client.providers, session.bearer, choice)
            elif operation in ("conversations", "providers"):
                value = await dispatch(getattr(client, operation), session.bearer)
            else:
                value = await dispatch(reads[operation], session.bearer)
        except (ValueError, TimeoutError, ClientDisconnect):
            return invalid(400)
        except OSError:
            return invalid(503)
        except dashboard_client.DashboardRejected as exc:
            if exc.status == 401:
                drop(digest)
                return invalid()
            return invalid(503)
        if lookup(request)[1] is not session:
            return invalid()
        if operation in ("operations", "preference", "conversations", "providers"):
            session.idle = clock() + IDLE_SECONDS
        payload = value.model_dump(
            mode="json", exclude_none=operation != "conversations"
        )
        if operation == "session":
            payload = {**session_data(session), "status": payload}
        return JSONResponse(payload)

    def mount(operation: str, method: str) -> None:
        async def endpoint(request: Request):
            return await authorized(request, operation)

        app.add_api_route(
            f"{PREFIX}/{operation}", endpoint, methods=[method], include_in_schema=False
        )

    for operation in ("session", "evaluation"):
        mount(operation, "GET")
    for operation in (
        "operations",
        "logout",
        "preference",
        "conversations",
        "providers",
    ):
        mount(operation, "POST")

    if users:
        for action in ("users", "manage", "password"):
            mount(action, "POST")
        protect(app, lookup)

        @app.post("/v1/chat/{action}", include_in_schema=False)
        async def chat(action: str, request: Request):
            if not boundary(request):
                return invalid(403)
            _, session = lookup(request)
            if not session:
                return invalid()
            if not csrf_ok(request, session) or (
                session.user and session.user.temporary
            ):
                return invalid(403)
            try:
                data = await read_body(request, 32768)

                def valid():
                    return lookup(request)[1] is session

                if not valid():
                    return invalid()
                if not session.user:
                    await dispatch(client.status, session.bearer)
                    if not valid():
                        return invalid()
                session.idle = clock() + IDLE_SECONDS
                request.state.request_id = uuid4().hex
                return await session.chats.handle(action, data, request, valid)
            except PermissionError:
                return invalid(403)
            except (ValueError, TimeoutError, ClientDisconnect):
                return invalid(400)
            except dashboard_client.DashboardRejected as exc:
                return invalid(401 if exc.status == 401 else 503)

    if diagnostics is None:
        return

    def diagnostic_response(payload: dict, status: int = 200):
        return JSONResponse(payload, status, headers={"Cache-Control": "no-store"})

    async def diagnostic_authorized(digest: bytes, session: Session) -> bool:
        try:
            await dispatch(
                lambda bearer: client.status(bearer, passive=True), session.bearer
            )
        except dashboard_client.DashboardRejected as error:
            if error.status == 401:
                drop(digest)
            return False
        return sessions.get(digest) is session and clock() < min(
            session.idle, session.absolute
        )

    @app.get(f"{PREFIX}/diagnostics", include_in_schema=False)
    async def diagnostic_targets(request: Request):
        if not boundary(request):
            return diagnostic_response({"code": "denied"}, 403)
        digest, session = lookup(request)
        if (
            session is None
            or session.user
            or not await diagnostic_authorized(digest, session)
        ):
            return diagnostic_response({"code": "denied"}, 401)
        if not diagnostics.available():
            return diagnostic_response({"code": "unavailable"})
        session.diagnostic_ticket = uuid4()
        return diagnostic_response(
            {
                "code": "ready",
                "ticket": str(session.diagnostic_ticket),
                "targets": [
                    {"target_id": t.target_id, "operations": t.operations}
                    for t in diagnostics.policy.targets
                ],
            }
        )

    @app.post(f"{PREFIX}/diagnostics/{{action}}", include_in_schema=False)
    async def diagnostic_action(request: Request, action: str):
        nonlocal diagnostic_owner
        deadline = clock() + DEADLINE_SECONDS
        if action not in ("run", "cancel") or not boundary(request):
            return diagnostic_response({"code": "denied"}, 403)
        digest, session = lookup(request)
        if session is None or session.user or not csrf_ok(request, session):
            return diagnostic_response({"code": "denied"}, 403)
        try:
            payload = strict_object(await read_body(request, 4096))
            ticket = UUID(payload.pop("ticket"))
        except (
            KeyError,
            TypeError,
            AttributeError,
            ValueError,
            TimeoutError,
            ClientDisconnect,
        ):
            return diagnostic_response({"code": "invalid"}, 400)
        if action == "cancel":
            if payload:
                return diagnostic_response({"code": "invalid"}, 400)
            if session.diagnostic_ticket == ticket:
                session.diagnostic_ticket = None
            if session.pending_diagnostic_ticket == ticket:
                session.pending_diagnostic_ticket = None
            current = diagnostics.active
            if (
                current is not None
                and diagnostic_owner is session
                and current.lease.call == ticket
            ):
                current.cancel()
            return diagnostic_response({"code": "cancelled"})
        if ticket != session.diagnostic_ticket:
            return diagnostic_response({"code": "denied"}, 403)
        session.diagnostic_ticket = None
        try:
            check = DiagnosticRequest.model_validate(payload, strict=True)
        except ValidationError:
            return diagnostic_response({"code": "invalid"}, 400)
        session.pending_diagnostic_ticket = ticket
        try:
            async with asyncio.timeout(max(0.0, deadline - clock())):
                if not await diagnostic_authorized(digest, session):
                    return diagnostic_response({"code": "denied"}, 403)
            if session.pending_diagnostic_ticket != ticket:
                return diagnostic_response({"code": "cancelled"})
        except TimeoutError:
            return diagnostic_response({"code": "timeout"})
        finally:
            if session.pending_diagnostic_ticket == ticket:
                session.pending_diagnostic_ticket = None
        # Keep the cancellation check and admission in the same event-loop turn.
        try:
            invocation = diagnostics.acquire(
                check,
                call=ticket,
                revision=1,
                expires=min(session.idle, session.absolute),
                deadline=deadline,
            )
        except (OSError, ValueError):
            return diagnostic_response({"code": "unavailable"})
        if isinstance(invocation, str):
            return diagnostic_response({"code": invocation})
        diagnostic_owner = session

        async def operate():
            try:
                result = await diagnostics.execute(invocation)
                if result is None or invocation.cancelled:
                    return None
                budget = min(deadline, session.absolute, session.idle) - clock()
                async with asyncio.timeout(max(0.0, budget)):
                    if (
                        await diagnostic_authorized(digest, session)
                        and clock() < deadline
                        and diagnostics.available()
                        and not invocation.cancelled
                    ):
                        return result
            except TimeoutError:
                return None

        task = asyncio.create_task(operate())
        disconnected = asyncio.create_task(request.receive())
        try:
            while not task.done():
                if (
                    clock() >= deadline
                    or lookup(request)[1] is not session
                    or disconnected.done()
                    or not diagnostics.available()
                ):
                    invocation.cancel()
                    return diagnostic_response(
                        {"code": "timeout" if clock() >= deadline else "cancelled"}
                    )
                await asyncio.wait(
                    {task, disconnected},
                    timeout=0.025,
                    return_when=asyncio.FIRST_COMPLETED,
                )
            result = task.result()
            if (
                result is None
                or disconnected.done()
                or clock() >= deadline
                or lookup(request)[1] is not session
                or invocation.cancelled
                or not diagnostics.available()
            ):
                code = (
                    "timeout"
                    if clock() >= deadline
                    else ("cancelled" if invocation.cancelled else "unavailable")
                )
                return diagnostic_response({"code": code})
            return diagnostic_response(
                {
                    "code": "completed",
                    "ticket": str(ticket),
                    "result": result.model_dump(mode="json", exclude_none=True),
                }
            )
        finally:
            disconnected.cancel()
            if task.done():
                diagnostics.release(invocation)
            else:
                invocation.cancel()
                task.add_done_callback(lambda _: diagnostics.release(invocation))


def create_owner_app(
    directory: Path,
    port: int,
    *,
    client=dashboard_client,
    clock=monotonic,
    diagnostics: DiagnosticBridge | None = None,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_app):
        yield
        if diagnostics is not None:
            await diagnostics.shutdown()

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost"])
    app.add_middleware(RequestTelemetry)
    mount_evidence_web(app, directory)
    mount_owner_gateway(app, port, client=client, clock=clock, diagnostics=diagnostics)
    return app


def main() -> None:
    import uvicorn

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frontend", type=Path, required=True)
    parser.add_argument("--cert", type=Path, required=True)
    parser.add_argument("--key", type=Path, required=True)
    parser.add_argument("--port", type=int, default=8443)
    parser.add_argument("--diagnostics-catalog", type=Path)
    args = parser.parse_args()
    diagnostics = None
    if args.diagnostics_catalog:
        try:
            diagnostics = DiagnosticBridge(args.diagnostics_catalog)
        except (OSError, ValueError):
            pass
    with local_telemetry("owner"):
        uvicorn.run(
            create_owner_app(args.frontend, args.port, diagnostics=diagnostics),
            host="127.0.0.1",
            port=args.port,
            ssl_certfile=args.cert,
            ssl_keyfile=args.key,
            proxy_headers=False,
            access_log=False,
            timeout_keep_alive=2,
            timeout_graceful_shutdown=5,
        )


if __name__ == "__main__":
    main()
