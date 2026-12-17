"""Server-side loopback transport for the typed dashboard API."""

from http.client import HTTPConnection, HTTPException

from pydantic import BaseModel, ValidationError

from supportiq.administration import Conversations, Preference, ProviderState
from supportiq.schemas.dashboard import (
    DashboardReceiptViews,
    DashboardStatus,
    OperationalMeasurement,
    OwnerLogin,
    SessionGrant,
)

_PREFIX = "/v1/dashboard/"
_MAX_RESPONSE_BYTES = 64 * 1024


class DashboardRejected(Exception):
    """Only the HTTP status crosses the transport boundary."""

    def __init__(self, status: int):
        self.status = status
        super().__init__(status)


def _request[T: BaseModel](
    method: str,
    endpoint: str,
    contract: type[T] | None,
    *,
    token: str | None = None,
    login: OwnerLogin | Preference | None = None,
    passive: bool = False,
) -> T | None:
    connection = HTTPConnection(
        "127.0.0.1",
        8766,
        timeout=12 if isinstance(login, OwnerLogin) and login.username else 3.5,
    )
    headers = {"Accept": "application/json"}
    if passive:
        headers["X-SupportIQ-Session-Check"] = "passive"
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    if login is not None:
        headers["Content-Type"] = "application/json"
    try:
        connection.request(
            method,
            _PREFIX + endpoint,
            body=login.model_dump_json(exclude_none=True).encode() if login else None,
            headers=headers,
        )
        with connection.getresponse() as response:
            if contract is None and response.status == 204:
                return None
            if response.status != 200 or contract is None:
                raise DashboardRejected(response.status)
            if response.headers.get_content_type() != "application/json":
                raise DashboardRejected(503)
            payload = response.read(_MAX_RESPONSE_BYTES + 1)
            if len(payload) > _MAX_RESPONSE_BYTES:
                raise DashboardRejected(503)
            return contract.model_validate_json(payload)
    except (HTTPException, OSError, ValidationError, ValueError):
        raise DashboardRejected(503) from None
    finally:
        connection.close()


def sign_in(secret: str, username: str | None = None) -> SessionGrant:
    try:
        login = OwnerLogin(secret=secret, username=username)
    except ValidationError:
        raise DashboardRejected(400) from None
    return _request("POST", "session", SessionGrant, login=login)


def sign_out(token: str) -> None:
    _request("DELETE", "session", None, token=token)


def status(token: str, *, passive: bool = False) -> DashboardStatus:
    return _request("GET", "status", DashboardStatus, token=token, passive=passive)


def operations(token: str) -> OperationalMeasurement:
    return _request("GET", "operations", OperationalMeasurement, token=token)


def conversations(token: str):
    return _request("GET", "conversations", Conversations, token=token)


def providers(token: str, preference: Preference | None = None):
    return _request(
        "POST" if preference else "GET",
        "providers",
        ProviderState,
        token=token,
        login=preference,
    )


def evaluation(token: str) -> DashboardReceiptViews:
    return _request("GET", "evaluation", DashboardReceiptViews, token=token)
