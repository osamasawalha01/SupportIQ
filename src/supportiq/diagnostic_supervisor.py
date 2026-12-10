"""Server-owned admission, revocation, and delivery of one diagnostic at a time."""

import os
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import UTC, datetime
from math import isfinite
from queue import Empty, Full, Queue
from threading import Event, Lock, Thread
from time import monotonic
from uuid import UUID, uuid4

from supportiq.diagnostic_ipc import (
    CONTROL_BYTES,
    REPLY_BYTES,
    Envelope,
    ProtocolError,
    Result,
    Start,
    Step,
    read_frame,
    write_frame,
)
from supportiq.diagnostic_policy import (
    MAX_DNS_QUERIES,
    AuthorizedCheck,
    DiagnosticPolicy,
    OwnerBinding,
    authorize,
    encode_result,
    may_deliver,
)
from supportiq.schemas.diagnostics import (
    DEADLINE_SECONDS,
    DiagnosticRequest,
    DiagnosticResult,
)

_POLL_SECONDS = 0.025
_CLEANUP_SECONDS = 1.0


class CleanupUnconfirmed(RuntimeError):
    """The process or pipe resources could not be confirmed closed."""


class WorkerPipes:
    """Drain output and write control messages without blocking the controller."""

    def __init__(self, process: subprocess.Popen, revoked: Event):
        self.process = process
        self.inbox = Queue(maxsize=2)
        self.outbox = Queue(maxsize=1)
        self.failed = Event()
        self.closing = Event()
        self.revoked = revoked
        self.reader = Thread(target=self._read, daemon=True)
        self.writer = Thread(target=self._write, daemon=True)
        try:
            self.reader.start()
            self.writer.start()
        except RuntimeError:
            self.close(graceful=False)
            raise

    def _read(self) -> None:
        try:
            while not self.closing.is_set():
                frame = read_frame(self.process.stdout, REPLY_BYTES)
                self.inbox.put_nowait(frame)
                if frame is None:
                    return
        except (OSError, ProtocolError, Full, ValueError):
            self.failed.set()

    def _write(self) -> None:
        try:
            while not self.closing.is_set():
                try:
                    frame = self.outbox.get(timeout=_POLL_SECONDS)
                except Empty:
                    continue
                if not self.closing.is_set() and not self.revoked.is_set():
                    write_frame(self.process.stdin, frame, CONTROL_BYTES)
        except (OSError, ProtocolError, ValueError):
            if not self.closing.is_set():
                self.failed.set()

    def send(self, frame: Envelope) -> None:
        try:
            self.outbox.put_nowait(frame)
        except Full:
            raise ProtocolError("unexpected outstanding control frame") from None

    def close(self, *, graceful: bool) -> bool:
        """Use one cleanup budget and release handles only after both pumps stop."""
        self.closing.set()
        deadline = monotonic() + _CLEANUP_SECONDS

        def remaining() -> float:
            return max(0.0, deadline - monotonic())

        try:
            if graceful:
                try:
                    self.process.wait(timeout=min(_POLL_SECONDS, remaining()))
                except subprocess.TimeoutExpired:
                    graceful = False
            if not graceful:
                if self.process.poll() is None:
                    self.process.kill()
                self.process.wait(timeout=remaining())
            for thread in (self.reader, self.writer):
                if thread.ident is not None:
                    thread.join(timeout=remaining())
            # Closing a pipe while a pump is blocked on it can itself block.
            if self.reader.is_alive() or self.writer.is_alive():
                raise CleanupUnconfirmed("worker pipe pumps did not stop")
            self.process.stdin.close()
            self.process.stdout.close()
        except CleanupUnconfirmed:
            raise
        except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired):
            raise CleanupUnconfirmed("worker cleanup could not be confirmed") from None
        return graceful and self.process.returncode == 0


def launch_worker(revoked: Event) -> WorkerPipes:
    # Do not inherit proxy, trust override, keylog, credential, or Python settings.
    env = {
        key: os.environ[key] for key in ("SYSTEMROOT", "WINDIR") if key in os.environ
    }
    process = subprocess.Popen(
        [sys.executable, "-I", "-B", "-m", "supportiq.diagnostic_worker"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        bufsize=0,
        close_fds=True,
        env=env,
    )
    return WorkerPipes(process, revoked)


@dataclass
class _Call:
    call_id: UUID
    check: AuthorizedCheck
    start: Start
    done: Event = field(default_factory=Event)
    revoked: Event = field(default_factory=Event)
    payload: bytes | None = None
    cleanup_unconfirmed: bool = False


class DiagnosticSupervisor:
    """Trusted callers supply live owner state. No application route mounts this class."""

    def __init__(self):
        self._lock = Lock()
        self._policy = DiagnosticPolicy(schema_version=1, targets=())
        self._generation = 0
        self._owner: OwnerBinding | None = None
        self._active: _Call | None = None
        self._closed = False

    def replace_catalog(self, policy: DiagnosticPolicy) -> None:
        # Revalidate to prevent use of an unvalidated or mutated model.
        replacement = DiagnosticPolicy.model_validate_json(policy.model_dump_json())
        with self._lock:
            self._policy = replacement
            self._generation += 1
            if self._active is not None:
                self._invalidate(self._active)

    def set_owner(self, owner: OwnerBinding | None) -> None:
        with self._lock:
            self._owner = owner
            if self._active is not None and not self._eligible(self._active):
                self._invalidate(self._active)

    def _eligible(self, call: _Call) -> bool:
        return call.start.generation == self._generation and may_deliver(
            call.check,
            self._owner,
            now=monotonic(),
            deadline=call.start.deadline,
            cancelled=call.revoked.is_set(),
        )

    def _invalidate(self, call: _Call) -> None:
        call.revoked.set()
        call.payload = None
        if self._active is call and call.done.is_set() and not call.cleanup_unconfirmed:
            self._active = None

    def cancel(self, call_id: UUID) -> None:
        with self._lock:
            if self._active is not None and self._active.call_id == call_id:
                self._invalidate(self._active)

    def shutdown(self) -> bool:
        """Revoke work and report whether the child was reaped within a bounded wait."""
        with self._lock:
            self._closed = True
            call = self._active
            if call is None:
                return True
            self._invalidate(call)
        return call.done.wait(DEADLINE_SECONDS) and not call.cleanup_unconfirmed

    def admit(
        self,
        request: DiagnosticRequest,
        owner: OwnerBinding | None,
        *,
        deadline: float | None = None,
    ) -> UUID | str:
        request = DiagnosticRequest.model_validate_json(
            request.model_dump_json(exclude_unset=True)
        )
        with self._lock:
            if self._closed:
                return "disabled"
            started = monotonic()
            check = authorize(self._policy, request, owner, self._owner, now=started)
            if not isinstance(check, AuthorizedCheck):
                return check
            if deadline is not None and (not isfinite(deadline) or deadline <= started):
                return "timeout"
            if self._active is not None:
                if (
                    self._active.cleanup_unconfirmed
                    or self._eligible(self._active)
                    or not self._active.done.is_set()
                ):
                    return "busy"
                self._invalidate(self._active)
            call_id = uuid4()
            start = Start(
                call_id=call_id,
                generation=self._generation,
                request=request,
                target=check.target,
                resolver=self._policy.resolver_address,
                started=started,
                deadline=min(started + DEADLINE_SECONDS, deadline)
                if deadline is not None
                else started + DEADLINE_SECONDS,
            )
            call = _Call(call_id, check, start)
            self._active = call
            try:
                Thread(target=self._run, args=(call,), daemon=True).start()
            except RuntimeError:
                self._active = None
                return "protocol_error"
            return call_id

    def collect(self, call_id: UUID) -> bytes | None:
        """Wait up to the original deadline and consume a valid result once."""
        with self._lock:
            call = self._active
            if call is None or call.call_id != call_id:
                return None
        while not call.done.wait(
            max(0, min(_POLL_SECONDS, call.start.deadline - monotonic()))
        ):
            with self._lock:
                if not self._eligible(call):
                    self._invalidate(call)
                    return None
        with self._lock:
            if self._active is not call:
                return None
            payload = call.payload if self._eligible(call) else None
            self._invalidate(call)
            return payload

    def _exchange(self, call: _Call, worker: WorkerPipes) -> bytes | None:
        with self._lock:
            if not self._eligible(call):
                return None
            worker.send(call.start)
        sequence = dns_steps = 0
        tls_step = False
        result = None
        while True:
            with self._lock:
                if not self._eligible(call):
                    return None
            if worker.failed.is_set():
                raise ProtocolError("worker pipe failed")
            try:
                frame = worker.inbox.get(timeout=_POLL_SECONDS)
            except Empty:
                continue
            if frame is None:
                if result is None or worker.failed.is_set():
                    raise ProtocolError("worker exited without result")
                return result
            if (
                frame.call_id != call.call_id
                or frame.generation != call.start.generation
                or result is not None
            ):
                raise ProtocolError("misdirected or duplicate frame")
            if isinstance(frame, Result):
                if frame.result.code == "observed" and (
                    not dns_steps
                    or (call.start.request.operation == "tls_check" and not tls_step)
                ):
                    raise ProtocolError("observation without an authorized step")
                result = encode_result(call.start.request, frame.result)
                continue
            sequence += 1
            if (
                not isinstance(frame, Step)
                or frame.kind != "step"
                or frame.sequence != sequence
            ):
                raise ProtocolError("out of order frame")
            if frame.phase == "dns" and not tls_step and dns_steps < MAX_DNS_QUERIES:
                dns_steps += 1
            elif (
                frame.phase == "tls"
                and not tls_step
                and dns_steps >= 2
                and call.start.request.operation == "tls_check"
            ):
                tls_step = True
            else:
                raise ProtocolError("unauthorized network step")
            # The grant is serialized with catalog replacement and cancellation.
            with self._lock:
                if not self._eligible(call):
                    return None
                worker.send(frame.model_copy(update={"kind": "grant"}))

    def _run(self, call: _Call) -> None:
        result = None
        failed = False
        worker = None
        startup_cleanup_unconfirmed = False
        try:
            with self._lock:
                if not self._eligible(call):
                    return
            worker = launch_worker(call.revoked)
            result = self._exchange(call, worker)
        except CleanupUnconfirmed:
            startup_cleanup_unconfirmed = True
        except (OSError, ProtocolError, RuntimeError, ValueError):
            failed = True
        finally:
            # This thread owns the slot until process and pipe cleanup is confirmed.
            if startup_cleanup_unconfirmed:
                self._record_unconfirmed_cleanup(call)
            else:
                self._finish(call, worker, result, failed)

    def _record_unconfirmed_cleanup(self, call: _Call) -> None:
        with self._lock:
            call.cleanup_unconfirmed = True
            self._invalidate(call)
            call.done.set()

    def _finish(self, call, worker, result, failed):
        if worker is not None:
            try:
                graceful = worker.close(graceful=result is not None)
            except (OSError, RuntimeError, ValueError):
                self._record_unconfirmed_cleanup(call)
                return
            failed |= result is not None and not graceful
        with self._lock:
            if self._eligible(call):
                call.payload = self._error(call) if failed else result
            call.done.set()
            if call.payload is None:
                self._active = None

    @staticmethod
    def _error(call: _Call) -> bytes:
        return encode_result(
            call.start.request,
            DiagnosticResult(
                schema_version=1,
                target_id=call.start.request.target_id,
                operation=call.start.request.operation,
                code="protocol_error",
                measured_at_utc=datetime.now(UTC),
                duration_ms=min(
                    DEADLINE_SECONDS * 1000,
                    int((monotonic() - call.start.started) * 1000),
                ),
            ),
        )
