"""Private protocol and lifecycle tests using a scripted child or inert real process."""

import json
import subprocess
import sys
from datetime import UTC, datetime
from io import BytesIO
from math import inf, nextafter
from queue import Queue
from threading import Event
from time import monotonic
from types import SimpleNamespace
from uuid import uuid4

import pytest

from supportiq import diagnostic_supervisor as supervisor
from supportiq import diagnostic_transport, diagnostic_worker
from supportiq.diagnostic_ipc import (
    CONTROL_BYTES,
    REPLY_BYTES,
    ProtocolError,
    Result,
    Start,
    Step,
    read_frame,
    write_frame,
)
from supportiq.diagnostic_policy import DiagnosticPolicy, DiagnosticTarget, OwnerBinding
from supportiq.schemas.diagnostics import (
    DiagnosticRequest,
    DiagnosticResult,
    TlsObservation,
)

TARGET = DiagnosticTarget(
    schema_version=1,
    target_id="edge",
    hostname="edge.supportiq-fixture.org.",
    operations=("dns_lookup", "tls_check"),
)
POLICY = DiagnosticPolicy(
    schema_version=1,
    live_enabled=True,
    resolver_address="8.8.8.8",
    targets=(TARGET,),
)
REQUEST = DiagnosticRequest(schema_version=1, target_id="edge", operation="tls_check")
DNS = DiagnosticRequest(
    schema_version=1, target_id="edge", operation="dns_lookup", record_type="A"
)


def owner():
    return OwnerBinding(uuid4(), 1, monotonic() + 20, frozenset({"edge"}))


def wire(data):
    if isinstance(data, str):
        data = data.encode()
    return len(data).to_bytes(4) + data


def start(request=REQUEST):
    now = monotonic()
    return Start(
        call_id=uuid4(),
        generation=1,
        request=request,
        target=TARGET,
        resolver=POLICY.resolver_address,
        started=now,
        deadline=now + 5,
    )


def step(frame, *, seq=1, phase="dns"):
    return Step(
        kind="step",
        call_id=frame.call_id,
        generation=frame.generation,
        sequence=seq,
        phase=phase,
    )


def output(frame, code="no_record"):
    return Result(
        call_id=frame.call_id,
        generation=frame.generation,
        result=DiagnosticResult(
            schema_version=1,
            target_id=frame.request.target_id,
            operation=frame.request.operation,
            code=code,
            measured_at_utc=datetime(2030, 1, 1, tzinfo=UTC),
            duration_ms=20,
        ),
    )


def test_ipc_round_trip_and_control_omits_tls_record_type():
    frame = start()
    stream = BytesIO()
    write_frame(stream, frame, CONTROL_BYTES)
    stream.seek(0)
    assert read_frame(stream, CONTROL_BYTES) == frame
    assert read_frame(stream, CONTROL_BYTES) is None
    assert b"record_type" not in stream.getvalue()


@pytest.mark.parametrize(
    "data",
    [
        b"\x00",
        b"\x00\x00\x00\x00",
        (4097).to_bytes(4),
        (8193).to_bytes(4) + b"ignored",
        b"\x00\x00\x00\x08a",
        wire(b"\xff"),
        wire("{"),
        wire("[" * 1024),
        wire('{"a":NaN}'),
        wire('{"a":{"k":1,"k":2}}'),
        wire('{"kind":"unregistered"}'),
        wire('{"version":true,"kind":"step"}'),
    ],
)
def test_ipc_rejects_invalid_or_oversized_frames(data):
    with pytest.raises(ProtocolError):
        read_frame(BytesIO(data), CONTROL_BYTES)


@pytest.mark.parametrize(
    "field", ["version", "kind", "call_id", "generation", "phase", "sequence"]
)
def test_ipc_rejects_missing_malformed_and_unknown_fields(field):
    data = step(start()).model_dump(mode="json")
    if field == "version":
        data.pop(field)
    else:
        data[field] = "not present or valid"
    with pytest.raises(ProtocolError):
        read_frame(BytesIO(wire(json.dumps(data))), CONTROL_BYTES)
    data = step(start()).model_dump(mode="json")
    data["unexpected"] = True
    with pytest.raises(ProtocolError):
        read_frame(BytesIO(wire(json.dumps(data))), CONTROL_BYTES)


def test_ipc_bounds_partial_writes_and_eof():
    class ShortBuffer(BytesIO):
        def write(self, data):
            return super().write(data[:3])

        def read(self, size):
            return super().read(min(size, 3))

    stream = ShortBuffer()
    frame = start(DNS)
    write_frame(stream, frame, CONTROL_BYTES)
    stream.seek(0)
    assert read_frame(stream, CONTROL_BYTES) == frame
    with pytest.raises(ProtocolError):
        write_frame(BytesIO(), frame, 2)

    class Closed(BytesIO):
        def write(self, data):
            return 0

    with pytest.raises(ProtocolError):
        write_frame(Closed(), frame, CONTROL_BYTES)


@pytest.mark.parametrize("size", [CONTROL_BYTES, CONTROL_BYTES + 1])
def test_worker_reader_enforces_control_cap_under_reply_limit(size):
    frame = step(start())
    payload = frame.model_dump_json().encode().ljust(size)
    worker = object.__new__(supervisor.WorkerPipes)
    worker.process = SimpleNamespace(stdout=BytesIO(wire(payload)))
    worker.inbox = Queue(maxsize=2)
    worker.closing = Event()
    worker.failed = Event()

    worker._read()

    assert worker.failed.is_set() == (size > CONTROL_BYTES)
    if size == CONTROL_BYTES:
        assert worker.inbox.get_nowait() == frame
        assert worker.inbox.get_nowait() is None
    else:
        assert worker.inbox.empty()


def test_ipc_result_limit_keeps_absolute_preparse_bound():
    frame = output(start())
    payload = frame.model_dump_json().encode().ljust(REPLY_BYTES)
    assert read_frame(BytesIO(wire(payload)), REPLY_BYTES) == frame
    untrusted = BytesIO(wire(payload + b" "))
    with pytest.raises(ProtocolError, match="invalid frame length"):
        read_frame(untrusted, REPLY_BYTES + 1)
    assert untrusted.tell() == 4

    false_result = step(start()).model_dump_json().replace('"step"', '"result"')
    with pytest.raises(ProtocolError, match="invalid frame"):
        read_frame(BytesIO(wire(false_result.ljust(CONTROL_BYTES + 1))), REPLY_BYTES)


def test_ipc_writer_cannot_use_reply_budget_for_control(monkeypatch):
    frame = step(start())
    payload = frame.model_dump_json().ljust(CONTROL_BYTES + 1)
    monkeypatch.setattr(Step, "model_dump_json", lambda self, **kwargs: payload)
    stream = BytesIO()
    with pytest.raises(ProtocolError, match="frame exceeds byte budget"):
        write_frame(stream, frame, REPLY_BYTES)
    assert stream.getvalue() == b""


class FakeWorker:
    def __init__(self, scenario):
        self.inbox = Queue()
        self.failed = Event()
        self.sent = []
        self.closed = Event()
        self.scenario = scenario

    def send(self, frame):
        self.sent.append(frame)
        self.scenario(self, frame)

    def close(self, *, graceful):
        self.closed.set()
        return graceful


def ready(monkeypatch, scenario):
    fake = FakeWorker(scenario)
    monkeypatch.setattr(supervisor, "launch_worker", lambda revoked: fake)
    driver = supervisor.DiagnosticSupervisor()
    session = owner()
    driver.set_owner(session)
    driver.replace_catalog(POLICY)
    return driver, session, fake


def test_default_denial_no_process_or_network(monkeypatch):
    monkeypatch.setattr(
        supervisor, "launch_worker", lambda _: pytest.fail("worker launched")
    )
    driver = supervisor.DiagnosticSupervisor()
    session = owner()
    assert driver.admit(REQUEST, session) == "denied"
    driver.set_owner(session)
    driver.replace_catalog(POLICY.model_copy(update={"live_enabled": False}))
    assert driver.admit(REQUEST, session) == "disabled"
    assert driver.admit(REQUEST, None) == "denied"
    assert driver.admit(REQUEST, owner()) == "denied"
    request = DiagnosticRequest(
        schema_version=1, target_id="other", operation="tls_check"
    )
    assert driver.admit(request, session) == "denied"


def test_one_time_publication_after_clean_exit(monkeypatch):
    def scenario(worker, frame):
        if isinstance(frame, Start):
            worker.inbox.put(step(frame))
        else:
            worker.inbox.put(output(worker.sent[0]))
            worker.inbox.put(None)

    driver, session, worker = ready(monkeypatch, scenario)
    ticket = driver.admit(DNS, session)
    assert isinstance(ticket, type(uuid4()))
    result = json.loads(driver.collect(ticket))
    assert result["code"] == "no_record"
    assert driver.collect(ticket) is None and worker.closed.is_set()
    assert worker.sent[1].kind == "grant"


def test_tls_permission_requires_two_dns_steps_and_is_granted_once(monkeypatch):
    def scenario(worker, frame):
        initial = worker.sent[0]
        if isinstance(frame, Start):
            worker.inbox.put(step(initial))
        elif frame.sequence == 1:
            worker.inbox.put(step(initial, seq=2))
        elif frame.sequence == 2:
            worker.inbox.put(step(initial, seq=3, phase="tls"))
        else:
            assert frame.phase == "tls"
            observation = TlsObservation(
                operation="tls_check",
                protocol="TLSv1.3",
                certificate_not_after_utc=datetime(2030, 1, 2, tzinfo=UTC),
            )
            envelope = output(initial)
            worker.inbox.put(
                envelope.model_copy(
                    update={
                        "result": envelope.result.model_copy(
                            update={"code": "observed", "observation": observation}
                        ),
                    }
                )
            )
            worker.inbox.put(None)

    driver, session, worker = ready(monkeypatch, scenario)
    assert (
        json.loads(driver.collect(driver.admit(REQUEST, session)))["code"] == "observed"
    )
    assert [frame.phase for frame in worker.sent[1:]] == ["dns", "dns", "tls"]
    assert driver.shutdown()
    assert driver.admit(REQUEST, session) == "disabled"


def test_shutdown_cancels_active_work_and_waits_for_cleanup(monkeypatch):
    launched = Event()
    driver, session, worker = ready(monkeypatch, lambda *_: launched.set())
    ticket = driver.admit(REQUEST, session)
    assert launched.wait(2)
    assert driver.shutdown() and worker.closed.is_set()
    assert driver.collect(ticket) is None
    assert driver.admit(REQUEST, session) == "disabled"


def test_unconfirmed_cleanup_never_releases_capacity(monkeypatch):
    cleanup = Event()

    def scenario(worker, frame):
        worker.inbox.put(output(frame))
        worker.inbox.put(None)

    driver, session, worker = ready(monkeypatch, scenario)

    def close(**_):
        cleanup.set()
        raise supervisor.CleanupUnconfirmed("unconfirmed cleanup")

    worker.close = close
    ticket = driver.admit(REQUEST, session)
    assert cleanup.wait(2)
    assert driver.collect(ticket) is None
    driver.cancel(ticket)
    driver.replace_catalog(POLICY)
    assert driver.admit(REQUEST, session) == "busy"
    assert not driver.shutdown()


def test_startup_cleanup_failure_also_retains_capacity(monkeypatch):
    driver, session, _ = ready(monkeypatch, lambda *_: None)

    def broken(_):
        raise supervisor.CleanupUnconfirmed("partial startup cleanup")

    monkeypatch.setattr(supervisor, "launch_worker", broken)
    ticket = driver.admit(REQUEST, session)
    assert driver.collect(ticket) is None
    assert driver.admit(REQUEST, session) == "busy"
    assert not driver.shutdown()


def test_confirmed_cancellation_recovers_for_next_request(monkeypatch):
    waiting = Event()
    first = FakeWorker(lambda *_: waiting.set())

    def complete(worker, frame):
        worker.inbox.put(output(frame))
        worker.inbox.put(None)

    driver, session, second = ready(monkeypatch, complete)
    workers = iter((first, second))
    monkeypatch.setattr(supervisor, "launch_worker", lambda _: next(workers))
    ticket = driver.admit(REQUEST, session)
    assert waiting.wait(2)
    call = driver._active
    driver.cancel(ticket)
    assert call.done.wait(2) and first.closed.is_set()
    assert driver.collect(ticket) is None
    assert (
        json.loads(driver.collect(driver.admit(REQUEST, session)))["code"]
        == "no_record"
    )


@pytest.mark.parametrize("blocked", [None, "process", "reader", "writer"])
def test_cleanup_shares_one_bounded_process_and_pipe_budget(monkeypatch, blocked):
    clock = [20.0]
    waits, joins, kills = [], [], []
    monkeypatch.setattr(supervisor, "monotonic", lambda: clock[0])

    class Process:
        def __init__(self):
            self.stdin = BytesIO()
            self.stdout = BytesIO()
            self.returncode = None

        def wait(self, *, timeout):
            waits.append(timeout)
            if len(waits) == 1 or blocked == "process":
                clock[0] += timeout
                raise subprocess.TimeoutExpired("fixture", timeout)
            clock[0] += 0.25
            self.returncode = -1

        def poll(self):
            return self.returncode

        def kill(self):
            kills.append(True)

    class Pump:
        ident = 1

        def __init__(self, name):
            self.name = name
            self.alive = True

        def join(self, *, timeout):
            joins.append((self.name, timeout))
            clock[0] += timeout if blocked == self.name else min(0.125, timeout)
            self.alive = blocked == self.name

        def is_alive(self):
            return self.alive

    worker = object.__new__(supervisor.WorkerPipes)
    worker.process = Process()
    worker.closing = Event()
    worker.reader, worker.writer = Pump("reader"), Pump("writer")
    if blocked is None:
        assert not worker.close(graceful=True)
    else:
        with pytest.raises(supervisor.CleanupUnconfirmed):
            worker.close(graceful=True)
    assert worker.closing.is_set() and kills == [True]
    assert waits == pytest.approx([0.025, 0.975])
    if blocked == "process":
        assert not joins and worker.process.returncode is None
    else:
        assert [name for name, _ in joins] == ["reader", "writer"]
        assert [timeout for _, timeout in joins] == pytest.approx(
            [0.725, 0.0 if blocked == "reader" else 0.6]
        )
        assert worker.process.returncode == -1
    assert clock[0] <= 21.0
    assert (
        worker.process.stdin.closed == worker.process.stdout.closed == (blocked is None)
    )


def test_partial_pump_startup_reaps_child_without_joining_unstarted_thread(monkeypatch):
    actions = []
    monkeypatch.setattr(supervisor, "monotonic", lambda: 20.0)

    class Pump:
        ident = None

        def __init__(self, *, target, daemon):
            self.name = target.__name__

        def start(self):
            if self.name == "_write":
                raise RuntimeError("fixture: writer failed to start")
            self.ident = 1

        def join(self, *, timeout):
            assert self.ident is not None
            actions.append((self.name, timeout))
            self.ident = None

        def is_alive(self):
            return self.ident is not None

    monkeypatch.setattr(supervisor, "Thread", Pump)
    process = SimpleNamespace(
        stdin=BytesIO(),
        stdout=BytesIO(),
        poll=lambda: None,
        kill=lambda: actions.append("kill"),
        wait=lambda *, timeout: actions.append(("wait", timeout)),
    )
    with pytest.raises(RuntimeError, match="writer failed to start"):
        supervisor.WorkerPipes(process, Event())
    assert actions == ["kill", ("wait", 1.0), ("_read", 1.0)]
    assert process.stdin.closed and process.stdout.closed


@pytest.mark.parametrize("phase", ["catalog", "logout", "scope", "cancel", "expire"])
def test_policy_changes_revoke_before_permission_and_block_until_cleanup(
    monkeypatch, phase
):
    entered, close_entered, allow_close = Event(), Event(), Event()
    real_clock = monotonic
    elapsed = [0]
    monkeypatch.setattr(supervisor, "monotonic", lambda: real_clock() + elapsed[0])

    def scenario(worker, frame):
        if isinstance(frame, Start):
            entered.set()
        else:
            pytest.fail("revoked request received a grant")

    driver, session, worker = ready(monkeypatch, scenario)

    def close(*, graceful):
        assert not graceful
        close_entered.set()
        assert allow_close.wait(2)
        worker.closed.set()
        return False

    worker.close = close
    ticket = driver.admit(REQUEST, session)
    assert entered.wait(2)
    if phase == "catalog":
        driver.replace_catalog(POLICY)
    elif phase == "logout":
        driver.set_owner(None)
        driver.set_owner(session)
    elif phase == "scope":
        driver.set_owner(
            OwnerBinding(session.session_id, 1, session.expires_at, frozenset())
        )
        driver.set_owner(session)
    elif phase == "cancel":
        driver.cancel(ticket)
    else:
        elapsed[0] = 6
    worker.inbox.put(step(worker.sent[0]))
    try:
        assert driver.collect(ticket) is None
        assert close_entered.wait(2)
        assert driver.admit(REQUEST, session) == "busy"
        assert len(worker.sent) == 1
    finally:
        allow_close.set()
    assert worker.closed.wait(2)


@pytest.mark.parametrize(
    "phase",
    ["foreign", "duplicate", "early_tls", "bad_sequence", "empty", "bad_exit", "pipe"],
)
def test_worker_failures_are_redacted_and_fail_closed(monkeypatch, phase):
    def scenario(worker, start_frame):
        frame = output(start_frame)
        if phase == "foreign":
            frame = frame.model_copy(update={"call_id": uuid4()})
        if phase == "early_tls":
            frame = step(start_frame, phase="tls")
        elif phase == "bad_sequence":
            frame = step(start_frame, seq=2)
        if phase != "empty":
            worker.inbox.put(frame)
        if phase == "duplicate":
            worker.inbox.put(frame)
        if phase == "pipe":
            worker.failed.set()
        worker.inbox.put(None)

    driver, session, worker = ready(monkeypatch, scenario)
    if phase == "bad_exit":
        worker.close = lambda **_: False
    ticket = driver.admit(REQUEST, session)
    assert json.loads(driver.collect(ticket))["code"] == "protocol_error"


def test_generation_change_withdraws_result_while_worker_exits(monkeypatch):
    closing, finish = Event(), Event()

    def scenario(worker, frame):
        worker.inbox.put(output(frame))
        worker.inbox.put(None)

    driver, session, worker = ready(monkeypatch, scenario)

    def close(*, graceful):
        assert graceful
        closing.set()
        return finish.wait(2)

    worker.close = close
    ticket = driver.admit(REQUEST, session)
    assert closing.wait(2)
    driver.replace_catalog(POLICY)
    try:
        assert driver.collect(ticket) is None
        assert driver.admit(REQUEST, session) == "busy"
    finally:
        finish.set()


def test_supervisor_emits_no_raw_worker_error_on_spawn_failure(monkeypatch):
    driver, session, _ = ready(monkeypatch, lambda *_: None)

    def broken(_):
        raise OSError("private example that must not escape")

    monkeypatch.setattr(supervisor, "launch_worker", broken)
    assert (
        json.loads(driver.collect(driver.admit(REQUEST, session)))["code"]
        == "protocol_error"
    )


def test_real_child_empty_input_exits_without_network_and_is_reaped():
    worker = supervisor.launch_worker(Event())
    worker.process.stdin.close()
    assert worker.inbox.get(timeout=5) is None
    assert not worker.close(graceful=True)
    assert worker.process.returncode == 1
    assert not worker.reader.is_alive() and not worker.writer.is_alive()


def test_real_stalled_child_is_terminated_and_pipes_are_drained():
    process = subprocess.Popen(
        [sys.executable, "-I", "-B", "-c", "import time; time.sleep(30)"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        bufsize=0,
    )
    worker = supervisor.WorkerPipes(process, Event())
    worker.send(start())
    assert not worker.close(graceful=False)
    assert process.poll() is not None
    assert not worker.reader.is_alive() and not worker.writer.is_alive()


def test_worker_rejects_missing_or_invalid_start_before_access(monkeypatch):
    now = 60.000000002
    monkeypatch.setattr(diagnostic_worker, "monotonic", lambda: now)
    data = BytesIO()
    write_frame(
        data,
        start().model_copy(
            update={"resolver": "127.0.0.1", "started": now, "deadline": now + 5}
        ),
        CONTROL_BYTES,
    )
    data.seek(0)
    with pytest.raises(ValueError, match="outside the public destination policy"):
        diagnostic_worker.serve(data, BytesIO())
    with pytest.raises(ProtocolError):
        diagnostic_worker.serve(BytesIO(), BytesIO())


def test_worker_deadline_boundaries(monkeypatch):
    now = 60.000000002
    limit = now + 5
    excessive = nextafter(limit, inf)
    monkeypatch.setattr(diagnostic_worker, "monotonic", lambda: now)
    monkeypatch.setattr(diagnostic_transport, "monotonic", lambda: now)
    assert limit - now > 5
    assert diagnostic_transport.remaining(limit) == 5
    assert diagnostic_transport.remaining(now + 1) == 1
    for deadline in (now - 1, now, excessive):
        with pytest.raises(diagnostic_transport.ProbeFailure, match="timeout"):
            diagnostic_transport.remaining(deadline)

    def serve(started, deadline):
        source, sink = BytesIO(), BytesIO()
        frame = start().model_copy(update={"started": started, "deadline": deadline})
        write_frame(source, frame, CONTROL_BYTES)
        source.seek(0)
        diagnostic_worker.serve(source, sink)
        sink.seek(0)
        return read_frame(sink, REPLY_BYTES)

    for started, deadline in (
        (now, now),
        (now, now - 1),
        (now, excessive),
        (now + 1, now + 2),
    ):
        with pytest.raises(ProtocolError, match="invalid start"):
            serve(started, deadline)
    expired = serve(now - 1, now)
    assert isinstance(expired, Result)
    assert expired.result.code == "timeout"
