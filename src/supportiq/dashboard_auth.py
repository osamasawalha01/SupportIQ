"""Bounded in-memory authentication for one local dashboard owner."""

import hmac
import re
from collections import deque
from collections.abc import Callable
from hashlib import sha256
from secrets import token_urlsafe
from time import monotonic

from supportiq.owner_account import OwnerAccount

OWNER_SECRET = re.compile(r"siq-owner\.[A-Za-z0-9_-]{43}")
SESSION_TOKEN = re.compile(r"siq-dashboard\.[A-Za-z0-9_-]{43}")
SESSION_SECONDS = 900
IDLE_SECONDS = 300


class AuthenticationDenied(Exception):
    """Authentication material is invalid, expired, or revoked."""


class LoginLimited(Exception):
    """Too many recent owner login attempts."""


class OwnerSessions:
    """Store digests and monotonic expiry only. Used by a single ASGI worker."""

    def __init__(
        self, verifier: bytes | OwnerAccount, clock: Callable[[], float] = monotonic
    ):
        if (
            not isinstance(verifier, OwnerAccount)
            and len(verifier) != sha256().digest_size
        ):
            raise ValueError("invalid dashboard owner verifier")
        self.verifier = verifier
        self.clock = clock
        self.attempts: deque[float] = deque()
        self.sessions: dict[bytes, tuple[float, float]] = {}

    def _purge(self, now: float) -> None:
        self.sessions = {
            digest: (absolute, idle)
            for digest, (absolute, idle) in self.sessions.items()
            if min(absolute, idle) > now
        }

    def login(self, secret: str, username: str | None = None) -> str:
        now = self.clock()
        while self.attempts and self.attempts[0] <= now - 60:
            self.attempts.popleft()
        if len(self.attempts) >= 5:
            raise LoginLimited
        self.attempts.append(now)
        if isinstance(self.verifier, OwnerAccount):
            if not self.verifier.accepts(username or "", secret):
                raise AuthenticationDenied
        elif (
            username
            or not OWNER_SECRET.fullmatch(secret)
            or not hmac.compare_digest(
                sha256(secret.encode("ascii")).digest(), self.verifier
            )
        ):
            raise AuthenticationDenied
        self._purge(now)
        if len(self.sessions) >= 4:
            del self.sessions[next(iter(self.sessions))]
        token = f"siq-dashboard.{token_urlsafe(32)}"
        self.sessions[sha256(token.encode("ascii")).digest()] = (
            now + SESSION_SECONDS,
            now + IDLE_SECONDS,
        )
        return token

    def require(self, token: str, *, touch: bool = True) -> bytes:
        if not SESSION_TOKEN.fullmatch(token):
            raise AuthenticationDenied
        now = self.clock()
        self._purge(now)
        digest = sha256(token.encode("ascii")).digest()
        if digest not in self.sessions:
            raise AuthenticationDenied
        if touch:
            absolute, _ = self.sessions[digest]
            self.sessions[digest] = (absolute, now + IDLE_SECONDS)
        return digest

    def revoke(self, token: str) -> None:
        digest = self.require(token)
        del self.sessions[digest]
