"""Same-origin browser adapter for the local dashboard service."""

import argparse
import asyncio
import hmac
import re
from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path
from secrets import token_urlsafe
from time import monotonic

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from pydantic import ValidationError
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import ClientDisconnect

from supportiq import dashboard_client
from supportiq.dashboard_auth import IDLE_SECONDS, SESSION_SECONDS
from supportiq.evidence_web import mount_evidence_web
from supportiq.schemas.dashboard import OwnerLogin
from supportiq.telemetry import RequestTelemetry, emit, local_telemetry

COOKIE = "__Host-supportiq-owner"
PREFIX = "/v1/browser-dashboard"
HANDLE = re.compile(r"[A-Za-z0-9_-]{43}")


@dataclass
class Session:
    bearer: str = field(repr=False)
    csrf: str = field(repr=False)
    absolute: float
    idle: float


async def read_login(request: Request) -> OwnerLogin:
    if (
        request.headers.get("content-type") != "application/json"
        or request.headers.get("content-encoding", "identity") != "identity"
    ):
        raise ValueError("unsupported owner request")
    body = bytearray()
    async with asyncio.timeout(2):
        async for chunk in request.stream():
            if len(body) + len(chunk) > 256:
                raise ValueError("owner request too large")
            body.extend(chunk)
    return OwnerLogin.model_validate_json(body)


def mount_owner_gateway(
    app: FastAPI, port: int, *, client=dashboard_client, clock=monotonic
) -> None:
    origin = f"https://localhost:{port}" if port != 443 else "https://localhost"
    sessions: dict[bytes, Session] = {}
    pending: asyncio.Task | None = None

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

    def purge(now: float) -> None:
        for digest, session in list(sessions.items()):
            if now >= min(session.idle, session.absolute):
                del sessions[digest]

    def lookup(request: Request):
        purge(clock())
        handle = request.cookies.get(COOKIE, "")
        digest = (
            sha256(handle.encode("ascii")).digest() if HANDLE.fullmatch(handle) else b""
        )
        return digest, sessions.get(digest)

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
            "csrf": session.csrf,
            "remaining_ms": max(
                0, int((min(session.idle, session.absolute) - clock()) * 1000)
            ),
        }

    @app.post(f"{PREFIX}/login", include_in_schema=False)
    async def login(request: Request):
        if not boundary(request):
            return invalid(403)
        try:
            body = await read_login(request)
        except (ValueError, ValidationError, TimeoutError, ClientDisconnect):
            return invalid(400)
        started = clock()
        try:
            grant = await dispatch(client.sign_in, body.secret)
        except dashboard_client.DashboardRejected as exc:
            return invalid(exc.status if exc.status in (400, 401, 429) else 503)
        previous, _ = lookup(request)
        sessions.pop(previous, None)
        if len(sessions) >= 4:
            del sessions[next(iter(sessions))]
        handle = token_urlsafe(32)
        session = Session(
            grant.token,
            token_urlsafe(32),
            started + min(grant.expires_in_seconds, SESSION_SECONDS),
            started + IDLE_SECONDS,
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
        if request.method == "POST":
            csrf = request.headers.getlist("x-csrf-token")
            if (
                len(csrf) != 1
                or not HANDLE.fullmatch(csrf[0])
                or not hmac.compare_digest(csrf[0], session.csrf)
            ):
                return invalid(403)
        if operation == "logout":
            del sessions[digest]
            try:
                await dispatch(client.sign_out, session.bearer)
            except dashboard_client.DashboardRejected:
                pass
            response = Response(status_code=204)
            response.delete_cookie(
                COOKIE, secure=True, httponly=True, samesite="strict"
            )
            return response
        try:
            value = await dispatch(reads[operation], session.bearer)
        except dashboard_client.DashboardRejected as exc:
            if exc.status == 401:
                sessions.pop(digest, None)
                return invalid()
            return invalid(503)
        if lookup(request)[1] is not session:
            return invalid()
        if operation == "operations":
            session.idle = clock() + IDLE_SECONDS
        payload = value.model_dump(mode="json", exclude_none=True)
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
    for operation in ("operations", "logout"):
        mount(operation, "POST")


def create_owner_app(
    directory: Path, port: int, *, client=dashboard_client, clock=monotonic
) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost"])
    app.add_middleware(RequestTelemetry)
    mount_evidence_web(app, directory)
    mount_owner_gateway(app, port, client=client, clock=clock)
    return app


def main() -> None:
    import uvicorn

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frontend", type=Path, required=True)
    parser.add_argument("--cert", type=Path, required=True)
    parser.add_argument("--key", type=Path, required=True)
    parser.add_argument("--port", type=int, default=8443)
    args = parser.parse_args()
    with local_telemetry("owner"):
        uvicorn.run(
            create_owner_app(args.frontend, args.port),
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
