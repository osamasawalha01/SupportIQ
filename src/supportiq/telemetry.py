"""Bounded local telemetry with fixed event fields and no request payloads."""

import json
import math
import os
import re
from argparse import ArgumentParser
from collections import Counter
from contextlib import contextmanager, suppress
from pathlib import Path
from queue import Empty, Full, Queue
from threading import Event, Thread
from time import monotonic, time
from uuid import uuid4

FILE_LIMIT = 2 * 1024 * 1024
RETENTION = 7 * 86400
SERVICE_NAMES = {"evidence", "dashboard", "owner"}
ROUTES = {
    "/v1/evidence/search": "search",
    "/v1/feedback": "feedback",
    "/health/live": "live",
    "/health/ready": "ready",
    **{
        f"/v1/dashboard/{name}": f"dashboard_{name}"
        for name in ("session", "status", "evaluation", "corpus", "operations")
    },
    **{
        f"/v1/browser-dashboard/{name}": f"owner_{name}"
        for name in ("login", "session", "evaluation", "operations", "logout")
    },
}
OUTCOMES = {
    "issued",
    "disabled",
    "search_failed",
    "busy",
    "deadline",
    "committed",
    "completed",
    "unknown",
    "commit_unconfirmed",
    "connection_failure",
    "pool_timeout",
    "lock_unavailable",
    "statement_cancelled",
    "transaction_failure",
    "cancelled",
    "admitted",
    "ready",
    "unavailable",
    "invalid_request",
    "unsupported_media_type",
    "body_too_large",
    "not_ready",
    "retrieval_unavailable",
    "deadline_exceeded",
    "integrity_error",
    "internal_error",
    "feedback_unavailable",
    "invalid_feedback_capability",
    "feedback_citation_unavailable",
    "feedback_conflict",
    "owner_gateway",
    "dashboard_snapshot",
    "retrieval",
    "grant",
    "feedback",
    "cleanup_failed",
}
EVENTS = {
    "request",
    "rejected",
    "readiness",
    "worker",
    "grant_response",
    "grant_worker",
    "feedback_worker",
}
WORKERS = {"retrieval", "grant", "feedback", "dashboard_snapshot", "owner_gateway"}
BUCKETS_MS = (1, 5, 25, 100, 350, 750, 3000)
_active = None


class LocalTelemetry:
    def __init__(self, directory: Path, service: str):
        if service not in SERVICE_NAMES:
            raise ValueError("unknown telemetry service")
        self.directory = directory
        self.files = [
            directory / f"{service}.jsonl{suffix}" for suffix in ("", ".1", ".2", ".3")
        ]
        self.queue = Queue(maxsize=256)
        self.stop = Event()
        self.dropped = 0
        self.writer = Thread(target=self._run, daemon=True)

    def offer(self, record: dict) -> None:
        try:
            self.queue.put_nowait(record)
        except Full:
            self.dropped += 1

    def _maintain(self, now: float) -> None:
        for path in self.files:
            if path.is_symlink():
                raise OSError("linked telemetry file")
            if not path.exists():
                continue
            if not path.is_file():
                raise OSError("telemetry target is not a regular file")
            try:
                with path.open("rb") as stream:
                    first = json.loads(stream.readline(1025))
                age = now - first["at"]
                expired = not 0 <= age < RETENTION
            except (TypeError, ValueError, KeyError):
                expired = True
            if expired or path.stat().st_size > FILE_LIMIT:
                path.unlink()

    def _write(self, record: dict) -> None:
        payload = (
            json.dumps(record, separators=(",", ":"), allow_nan=False) + "\n"
        ).encode("ascii")
        if len(payload) > 1024:
            raise ValueError("telemetry record exceeds limit")
        active = self.files[0]
        if any(path.is_symlink() for path in self.files):
            raise OSError("linked telemetry file")
        if active.exists() and active.stat().st_size + len(payload) > FILE_LIMIT:
            for previous, following in reversed(list(zip(self.files, self.files[1:]))):
                if previous.exists():
                    previous.replace(following)
        with active.open("ab") as stream:
            stream.write(payload)

    def _run(self) -> None:
        maintain_at = summary_at = 0.0
        while not self.stop.is_set() or not self.queue.empty():
            try:
                record = self.queue.get(timeout=0.25)
            except Empty:
                record = None
            try:
                now = time()
                tick = monotonic()
                if tick >= maintain_at:
                    self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
                    self._maintain(now)
                    maintain_at = tick + 1
                if record:
                    self._write(record)
                if tick >= summary_at:
                    self._write({"at": now, "event": "sink", "dropped": self.dropped})
                    summary_at = tick + 30
            except (OSError, ValueError):
                if record:
                    self.dropped += 1


@contextmanager
def local_telemetry(service: str):
    global _active
    directory = os.environ.get("SUPPORTIQ_TELEMETRY_DIR")
    if not directory:
        yield
        return
    sink = LocalTelemetry(Path(directory), service)
    try:
        sink.writer.start()
    except RuntimeError:
        yield
        return
    _active = sink
    try:
        yield
    finally:
        _active = None
        sink.stop.set()
        sink.writer.join(timeout=1)


def emit(
    name: str,
    outcome: str,
    *,
    request_id: str = "",
    route: str = "",
    worker: str = "",
    elapsed: float | None = None,
    http: int | None = None,
) -> None:
    sink = _active
    if sink is None:
        return
    with suppress(Exception):
        if (
            name not in EVENTS
            or outcome not in OUTCOMES
            or (route and route not in ROUTES.values())
        ):
            return
        record = {"at": time(), "event": name, "outcome": outcome}
        if route:
            record["route"] = route
        if worker in WORKERS:
            record["worker"] = worker
        if name == "grant_response":
            record["browser_receipt"] = "unobserved"
        if re.fullmatch(r"[0-9a-f]{32}", request_id):
            record["request_id"] = request_id
        if http is not None and 100 <= http <= 599:
            record["http"] = http
        if elapsed is not None and math.isfinite(elapsed) and elapsed >= 0:
            ms = round(elapsed * 1000, 3)
            record["ms"] = ms
            record["bucket_ms"] = next((end for end in BUCKETS_MS if ms <= end), "inf")
        sink.offer(record)


class RequestTelemetry:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        route = ROUTES.get(scope.get("path")) if scope["type"] == "http" else None
        if _active is None or route is None:
            await self.app(scope, receive, send)
            return
        start = monotonic()
        scope.setdefault("state", {}).setdefault("request_id", uuid4().hex)
        status = None

        async def observed(message):
            nonlocal status
            await send(message)
            if message["type"] == "http.response.start":
                status = message["status"]

        try:
            await self.app(scope, receive, observed)
        finally:
            request_id = scope.get("state", {}).get("request_id", "")
            emit(
                "request",
                "completed" if status is not None else "unknown",
                route=route,
                request_id=request_id,
                elapsed=monotonic() - start,
                http=status,
            )
            if route == "search" and status != 200:
                emit(
                    "grant_response",
                    "search_failed",
                    route=route,
                    request_id=request_id,
                )


def summarize(directory: Path) -> Counter:
    """Count retained events by fixed labels. Correlation IDs never enter aggregates."""
    counts = Counter()
    for service in sorted(SERVICE_NAMES):
        reader = LocalTelemetry(directory, service)
        for path in reader.files:
            if (
                path.is_symlink()
                or not path.is_file()
                or path.stat().st_size > FILE_LIMIT
            ):
                continue
            with path.open("rb") as stream:
                for line in stream:
                    try:
                        item = json.loads(line)
                        event = item["event"]
                        outcome = item["outcome"]
                        route = item.get("route", "-")
                        worker = item.get("worker", "-")
                        bucket = item.get("bucket_ms", "-")
                        status = item.get("http", "-")
                        if (
                            event in EVENTS
                            and outcome in OUTCOMES
                            and route in (*ROUTES.values(), "-")
                            and worker in (*WORKERS, "-")
                            and bucket in (*BUCKETS_MS, "-", "inf")
                            and (
                                status == "-"
                                or type(status) is int
                                and 100 <= status <= 599
                            )
                            and 0 <= time() - item["at"] < RETENTION
                        ):
                            counts[
                                (
                                    service,
                                    event,
                                    route,
                                    worker,
                                    outcome,
                                    str(status),
                                    str(bucket),
                                )
                            ] += 1
                    except (KeyError, TypeError, ValueError):
                        continue
    return counts


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    fields = ("service", "event", "route", "worker", "outcome", "http", "bucket_ms")
    counts = summarize(parser.parse_args().directory)
    rows = [
        dict(zip(fields, key, strict=True), count=count)
        for key, count in sorted(counts.items())
    ]
    print(json.dumps(rows, indent=2))


if __name__ == "__main__":
    main()
