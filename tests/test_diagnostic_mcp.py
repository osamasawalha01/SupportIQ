"""Deterministic MCP, owner boundary, and native inert process tests."""

import asyncio
import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from queue import Queue
from threading import Event
from time import monotonic
from types import SimpleNamespace
from uuid import uuid4

import anyio
import pytest
from fastapi.testclient import TestClient

from supportiq import diagnostic_bridge as bridge
from supportiq import diagnostic_mcp_peer as peer
from supportiq import diagnostic_supervisor as supervisor
from supportiq.diagnostic_mcp_protocol import (
    FRAME_BYTES,
    MCP_REVISION,
    Conversation,
    McpRejected,
    StdioFrames,
)
from supportiq.diagnostic_policy import DiagnosticPolicy
from supportiq.owner_web import PREFIX, create_owner_app
from supportiq.schemas.dashboard import DashboardStatus, SessionGrant
from supportiq.schemas.diagnostics import DiagnosticRequest, DiagnosticResult

ORIGIN = "https://localhost:8443"
HEADERS = {
    "Origin": ORIGIN,
    "X-SupportIQ": "dashboard",
    "Sec-Fetch-Site": "same-origin",
}
DNS = DiagnosticRequest(
    schema_version=1, target_id="edge", operation="dns_lookup", record_type="A"
)
POLICY = DiagnosticPolicy.model_validate_json(
    json.dumps(
        {
            "schema_version": 1,
            "live_enabled": True,
            "resolver_address": "8.8.8.8",
            "targets": [
                {
                    "schema_version": 1,
                    "target_id": "edge",
                    "hostname": "edge.supportiq-fixture.org",
                    "operations": ["dns_lookup", "tls_check"],
                }
            ],
        }
    )
)


def payload(**kwargs):
    return json.dumps({"jsonrpc": "2.0", **kwargs}).encode()


def observation():
    return DiagnosticResult(
        schema_version=1,
        target_id="edge",
        operation="dns_lookup",
        code="no_record",
        measured_at_utc=datetime(2030, 1, 1, tzinfo=UTC),
        duration_ms=1,
    )


def negotiate(conversation):
    conversation.check(
        payload(
            id=0,
            method="initialize",
            params={
                "protocolVersion": MCP_REVISION,
                "capabilities": {},
                "clientInfo": {},
            },
        ),
        from_client=True,
    )
    conversation.check(
        payload(
            id=0,
            result={
                "protocolVersion": MCP_REVISION,
                "capabilities": {"tools": {"listChanged": False}},
            },
        ),
        from_client=False,
    )
    conversation.check(payload(method="notifications/initialized"), from_client=True)


def test_frame_limit_and_partial_input():
    frames = StdioFrames()
    assert list(frames.feed(b"ab")) == []
    assert list(frames.feed(b"c\ndef\n")) == [b"abc", b"def"]
    assert list(frames.feed(b" " * FRAME_BYTES)) == []
    assert list(frames.feed(b"\n")) == [b" " * FRAME_BYTES]
    with pytest.raises(McpRejected, match="too large"):
        list(frames.feed(b" " * (FRAME_BYTES + 1)))
    list(frames.feed(b"x"))
    with pytest.raises(McpRejected, match="partial"):
        frames.finish()
    with pytest.raises(McpRejected, match="empty"):
        list(StdioFrames().feed(b"\n"))


@pytest.mark.parametrize(
    "wire",
    [
        b"\xff",
        b"[]",
        b'{"nested":{"x":1,"x":2}}',
        b'{"extra":Infinity}',
        b'{"jsonrpc":"1.0"}',
    ],
)
def test_strict_frame_rejects_ambiguous_json(wire):
    with pytest.raises(McpRejected):
        Conversation().check(wire, from_client=True)


def test_protocol_gate_correlation_bounds_and_single_use():
    conversation = Conversation()
    call = payload(
        id=2, method="tools/call", params={"name": "dns_lookup", "arguments": {}}
    )
    for wire in (
        call,
        payload(id=0, method="initialize", params={}),
        payload(id=True, method="ping"),
    ):
        with pytest.raises(McpRejected):
            conversation.check(wire, from_client=True)
    negotiate(conversation)
    with pytest.raises(McpRejected):
        conversation.check(call, from_client=True)
    conversation.check(payload(id=1, method="tools/list"), from_client=True)
    conversation.check(payload(id=1, result={"tools": []}), from_client=False)
    with pytest.raises(McpRejected):
        conversation.check(call.ljust(4097), from_client=True)
    with pytest.raises(McpRejected):
        conversation.check(
            payload(
                id=2,
                method="tools/call",
                params={"name": "https_check", "arguments": {}},
            ),
            from_client=True,
        )
    conversation.check(call.ljust(4096), from_client=True)
    with pytest.raises(McpRejected):
        conversation.check(
            payload(method="notifications/cancelled", params={"requestId": 99}),
            from_client=True,
        )
    conversation.check(
        payload(method="notifications/cancelled", params={"requestId": 2}),
        from_client=True,
    )
    with pytest.raises(McpRejected):
        conversation.check(payload(id=3, result={}), from_client=False)
    result = payload(id=2, result={})
    conversation.check(result, from_client=False)
    with pytest.raises(McpRejected):
        conversation.check(result, from_client=False)
    with pytest.raises(McpRejected):
        conversation.check(call, from_client=True)


class ScriptedWorker:
    def __init__(self, *, stall=False):
        self.inbox = Queue()
        self.failed = Event()
        self.stall = stall
        self.closed = Event()
        self.started = None

    def send(self, start):
        from supportiq.diagnostic_ipc import Result

        self.started = start.deadline
        if not self.stall:
            self.inbox.put(
                Result(
                    call_id=start.call_id,
                    generation=start.generation,
                    result=observation(),
                )
            )
            self.inbox.put(None)

    def close(self, *, graceful):
        self.closed.set()
        return graceful


@pytest.mark.parametrize("cancel", [False, True])
def test_real_sdk_endpoint_uses_original_deadline_and_independent_cancellation(
    monkeypatch, tmp_path, cancel
):
    import mcp.client.session  # noqa: F401 - load the SDK before the timed lease
    import mcp.server.lowlevel  # noqa: F401

    worker = ScriptedWorker(stall=cancel)
    monkeypatch.setattr(supervisor, "launch_worker", lambda _event: worker)
    marker = tmp_path / "revoked"
    deadline = monotonic() + 5
    lease = peer.Lease(
        call=uuid4(),
        revision=1,
        expires=deadline,
        deadline=deadline,
        cancellation=str(marker),
        catalog=POLICY,
        request=DNS,
    )

    async def exercise():
        send_client, recv_peer = anyio.create_memory_object_stream(0)
        send_peer, recv_client = anyio.create_memory_object_stream(0)

        async def read_peer():
            try:
                return await recv_peer.receive()
            except anyio.EndOfStream:
                return b""

        async with anyio.create_task_group() as group:
            group.start_soon(peer.serve, lease, read_peer, send_peer.send)
            process = SimpleNamespace(
                stdin=send_client,
                stdout=SimpleNamespace(receive=lambda _: recv_client.receive()),
            )
            if cancel:

                async def revoke():
                    while worker.started is None:
                        await anyio.sleep(0.005)
                    marker.touch()

                group.start_soon(revoke)
            result = await bridge.exchange(process, SimpleNamespace(request=DNS))
            assert result.code == "no_record"
            await send_client.aclose()

    if cancel:
        with pytest.raises(BaseExceptionGroup):
            asyncio.run(exercise())
    else:
        asyncio.run(exercise())
    assert worker.started == deadline and worker.closed.is_set()


def test_native_tree_cleanup_removes_inert_grandchild():
    async def exercise():
        env = {k: os.environ[k] for k in ("SYSTEMROOT", "WINDIR") if k in os.environ}
        program = (
            "import subprocess,sys,time; sys.stdin.buffer.read(1); "
            "p=subprocess.Popen([sys.executable,'-I','-c','import time; time.sleep(30)'],"
            "stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL); "
            "print(p.pid,flush=True); "
            + (
                "time.sleep(30)"
                if sys.platform == "win32"
                else "sys.stdin.buffer.read(); p.terminate(); p.wait(timeout=1)"
            )
        )
        process = await anyio.open_process(
            [sys._base_executable, "-I", "-c", program],
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            start_new_session=sys.platform != "win32",
        )
        tree = None
        try:
            tree = bridge.ProcessTree(process.pid)
            await process.stdin.send(b"1")
            with anyio.fail_after(3):
                assert int(await process.stdout.receive(64)) > 0
            assert tree.alive()
            await bridge.close_peer(process, tree)
            assert process.returncode is not None
        finally:
            if process.returncode is None:
                await bridge.close_peer(process, tree)

    asyncio.run(exercise())


def test_native_mcp_launch_negotiates_and_denies_disabled_lease(monkeypatch, tmp_path):
    path = tmp_path / "catalog.json"
    path.write_text(POLICY.model_dump_json(), encoding="utf-8")
    transport = bridge.DiagnosticBridge(path)
    monkeypatch.setattr(
        bridge.tempfile,
        "TemporaryDirectory",
        lambda **_: SimpleNamespace(name=str(tmp_path), cleanup=lambda: None),
    )
    now = monotonic()
    call = transport.acquire(
        DNS, call=uuid4(), revision=1, expires=now + 5, deadline=now + 5
    )
    assert not isinstance(call, str)
    disabled = POLICY.model_copy(update={"live_enabled": False})
    call.lease = call.lease.model_copy(update={"catalog": disabled})
    verified = []
    exchange = bridge.exchange

    async def capture(process, invocation):
        # The explicit server rejection proves the full SDK handshake succeeded.
        try:
            return await exchange(process, invocation)
        except Exception as error:
            leaves = (error,)
            while len(leaves) == 1 and isinstance(leaves[0], BaseExceptionGroup):
                leaves = leaves[0].exceptions
            verified.extend(str(leaf) for leaf in leaves)
            raise

    monkeypatch.setattr(bridge, "exchange", capture)
    assert asyncio.run(transport.execute(call)) is None
    assert any("diagnostic unavailable" in error for error in verified), verified
    assert call.cleaned and not call.cancelled
    transport.release(call)
    assert transport.active is None


def test_catalog_size_and_independent_revocation(monkeypatch, tmp_path):
    with pytest.raises(bridge.McpRejected, match="regular file"):
        bridge.read_catalog(tmp_path)
    path = tmp_path / "catalog.json"
    path.write_bytes(b" " * (bridge.MAX_CATALOG_BYTES + 1))
    with pytest.raises(bridge.McpRejected, match="too large"):
        bridge.read_catalog(path)
    path.write_text(POLICY.model_dump_json(), encoding="utf-8")
    transport = bridge.DiagnosticBridge(path)
    assert (
        transport.acquire(
            DNS.model_copy(update={"target_id": "other"}),
            call=uuid4(),
            revision=1,
            expires=monotonic() + 5,
            deadline=monotonic() + 5,
        )
        == "denied"
    )
    assert (
        transport.acquire(
            DNS,
            call=uuid4(),
            revision=1,
            expires=monotonic() + 5,
            deadline=monotonic() - 1,
        )
        == "timeout"
    )
    monkeypatch.setattr(bridge, "find_spec", lambda _: None)
    assert not transport.available()
    assert asyncio.run(transport.shutdown())


def test_bridge_catalog_revocation_and_failed_cleanup_retains_slot(
    monkeypatch, tmp_path
):
    catalog = tmp_path / "catalog.json"
    catalog.write_text(POLICY.model_dump_json(), encoding="utf-8")
    transport = bridge.DiagnosticBridge(catalog)
    now = monotonic()
    monkeypatch.setattr(
        bridge.tempfile,
        "TemporaryDirectory",
        lambda **_: SimpleNamespace(name=str(tmp_path), cleanup=lambda: None),
    )
    call = transport.acquire(
        DNS, call=uuid4(), revision=1, expires=now + 4, deadline=now + 3
    )
    assert not isinstance(call, str)
    assert (
        transport.acquire(
            DNS, call=uuid4(), revision=1, expires=now + 4, deadline=now + 3
        )
        == "busy"
    )
    catalog.unlink()
    assert (
        not transport.available()
        and call.cancelled
        and Path(call.lease.cancellation).is_file()
    )

    async def unconfirmed(*_):
        raise TimeoutError

    monkeypatch.setattr(bridge, "close_peer", unconfirmed)
    assert asyncio.run(transport.execute(call)) is None
    transport.release(call)
    assert transport.latched and transport.active is call
    assert not asyncio.run(transport.shutdown())


def test_gateway_diagnostic_requires_owner_origin_csrf_and_one_use_ticket(
    monkeypatch, tmp_path
):
    path = tmp_path / "catalog.json"
    path.write_text(POLICY.model_dump_json(), encoding="utf-8")
    transport = bridge.DiagnosticBridge(path)
    monkeypatch.setattr(
        bridge.tempfile,
        "TemporaryDirectory",
        lambda **_: SimpleNamespace(name=str(tmp_path), cleanup=lambda: None),
    )
    seen = []

    async def execute(call):
        seen.append(call)
        call.cleaned = True
        return observation()

    monkeypatch.setattr(transport, "execute", execute)
    service = SimpleNamespace(
        sign_in=lambda _: SessionGrant(
            schema_version=1, token="siq-dashboard." + "A" * 43
        ),
        status=lambda *_, **__: DashboardStatus(
            schema_version=1, status="ready", persistence="disabled"
        ),
        evaluation=lambda _: None,
        operations=lambda _: None,
        sign_out=lambda _: None,
    )
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<main>Fixture</main>", encoding="utf-8")
    app = create_owner_app(tmp_path, 8443, client=service, diagnostics=transport)
    with TestClient(app, base_url=ORIGIN) as client:
        endpoint = f"{PREFIX}/diagnostics"
        assert client.get(endpoint, headers=HEADERS).status_code == 401
        login = client.post(
            f"{PREFIX}/login", headers=HEADERS, json={"secret": "owner-test"}
        ).json()
        headers = {**HEADERS, "X-CSRF-Token": login["csrf"]}
        catalog = client.get(endpoint, headers=HEADERS)
        assert catalog.headers["Cache-Control"] == "no-store"
        ticket = catalog.json()["ticket"]
        request = {**DNS.model_dump(mode="json"), "ticket": ticket}
        assert (
            client.post(endpoint + "/run", headers=HEADERS, json=request).status_code
            == 403
        )
        assert (
            client.post(
                endpoint + "/run",
                headers={**headers, "Origin": "https://different.invalid"},
                json=request,
            ).status_code
            == 403
        )
        assert (
            client.post(
                endpoint + "/cancel",
                headers={**headers, "Content-Type": "application/json"},
                content='{"ticket":1,"ticket":2}',
            ).status_code
            == 400
        )
        result = client.post(endpoint + "/run", headers=headers, json=request)
        assert result.json()["result"]["code"] == "no_record"
        assert len(seen) == 1
        assert (
            client.post(endpoint + "/run", headers=headers, json=request).status_code
            == 403
        )


@pytest.mark.parametrize("pending", [False, True], ids=["unused", "authorizing"])
def test_cancelled_gateway_ticket_cannot_dispatch(monkeypatch, tmp_path, pending):
    import httpx2

    path = tmp_path / "catalog.json"
    path.write_text(POLICY.model_dump_json(), encoding="utf-8")
    transport = bridge.DiagnosticBridge(path)
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<main>Fixture</main>", encoding="utf-8")
    admitted = []

    def acquire(_request, *, call, **_lease):
        admitted.append(str(call))
        return "unavailable"

    monkeypatch.setattr(transport, "acquire", acquire)
    held, entered, resume = Event(), Event(), Event()

    def status(*_args, **_kwargs):
        if held.is_set():
            entered.set()
            assert resume.wait(4), "test did not release authorization"
        return DashboardStatus(schema_version=1, persistence="disabled")

    service = SimpleNamespace(
        sign_in=lambda _: SessionGrant(
            schema_version=1, token="siq-dashboard." + "A" * 43
        ),
        status=status,
        evaluation=lambda _: None,
        operations=lambda _: None,
        sign_out=lambda _: None,
    )
    app = create_owner_app(tmp_path, 8443, client=service, diagnostics=transport)

    async def exercise():
        async with httpx2.AsyncClient(
            transport=httpx2.ASGITransport(app=app), base_url=ORIGIN
        ) as client:
            login = await client.post(
                f"{PREFIX}/login", headers=HEADERS, json={"secret": "fixture"}
            )
            headers = {**HEADERS, "X-CSRF-Token": login.json()["csrf"]}
            endpoint = f"{PREFIX}/diagnostics"
            ticket = (await client.get(endpoint, headers=HEADERS)).json()["ticket"]
            request = DNS.model_dump(mode="json")

            async def run(ticket):
                return await client.post(
                    endpoint + "/run",
                    headers=headers,
                    json={**request, "ticket": ticket},
                )

            task = None
            try:
                if pending:
                    held.set()
                    task = asyncio.create_task(run(ticket))
                    assert await asyncio.to_thread(entered.wait, 3)
                    assert (await run(ticket)).status_code == 403
                cancel = await client.post(
                    endpoint + "/cancel", headers=headers, json={"ticket": ticket}
                )
                assert cancel.json() == {"code": "cancelled"}
            finally:
                resume.set()
            if task is not None:
                assert (await asyncio.wait_for(task, 3)).json() == {"code": "cancelled"}
            assert (await run(ticket)).status_code == 403
            assert admitted == []
            fresh = (await client.get(endpoint, headers=HEADERS)).json()["ticket"]
            assert (await run(fresh)).json() == {"code": "unavailable"}
            assert admitted == [fresh]

    asyncio.run(exercise())


@pytest.mark.parametrize(
    "trigger", ["cancel", "logout", "expiry", "catalog", "disconnect"]
)
def test_gateway_revokes_during_run_independently_of_mcp(
    monkeypatch, tmp_path, trigger
):
    import httpx2

    path = tmp_path / "catalog.json"
    path.write_text(POLICY.model_dump_json(), encoding="utf-8")
    transport = bridge.DiagnosticBridge(path)
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<main>Fixture</main>", encoding="utf-8")
    status = DashboardStatus(schema_version=1, persistence="disabled")
    service = SimpleNamespace(
        sign_in=lambda _: SessionGrant(
            schema_version=1, token="siq-dashboard." + "A" * 43
        ),
        status=lambda *_, **__: status,
        evaluation=lambda _: None,
        operations=lambda _: None,
        sign_out=lambda _: None,
    )
    now = [monotonic()]
    app = create_owner_app(
        tmp_path, 8443, client=service, clock=lambda: now[0], diagnostics=transport
    )
    monkeypatch.setattr(
        bridge.tempfile,
        "TemporaryDirectory",
        lambda **_: SimpleNamespace(name=str(tmp_path), cleanup=lambda: None),
    )

    async def exercise():
        started, closed, disconnected = (
            asyncio.Event(),
            asyncio.Event(),
            asyncio.Event(),
        )
        seen = []

        async def execute(call):
            seen.append(call)
            started.set()
            while not call.cancelled:
                await asyncio.sleep(0.005)
            call.cleaned = True
            closed.set()
            return observation()  # Stale response after revocation.

        monkeypatch.setattr(transport, "execute", execute)
        async with httpx2.AsyncClient(
            transport=httpx2.ASGITransport(app=app), base_url=ORIGIN
        ) as client:
            login = await client.post(
                f"{PREFIX}/login", headers=HEADERS, json={"secret": "fixture"}
            )
            headers = {**HEADERS, "X-CSRF-Token": login.json()["csrf"]}
            endpoint = f"{PREFIX}/diagnostics"
            ticket = (await client.get(endpoint, headers=HEADERS)).json()["ticket"]
            payload = {**DNS.model_dump(mode="json"), "ticket": ticket}
            messages = []

            async def asgi():
                calls = iter(
                    ({"type": "http.request", "body": json.dumps(payload).encode()},)
                )

                async def receive():
                    msg = next(calls, None)
                    if msg is not None:
                        return msg
                    await disconnected.wait()
                    return {"type": "http.disconnect"}

                async def send(message):
                    messages.append(message)

                await app(
                    {
                        "type": "http",
                        "asgi": {"version": "3.0"},
                        "http_version": "1.1",
                        "scheme": "https",
                        "method": "POST",
                        "path": endpoint + "/run",
                        "query_string": b"",
                        "root_path": "",
                        "client": ("127.0.0.1", 9000),
                        "server": ("localhost", 8443),
                        "headers": [
                            (key.lower().encode(), value.encode())
                            for key, value in {
                                **headers,
                                "Host": "localhost:8443",
                                "Content-Type": "application/json",
                                "Cookie": login.headers["set-cookie"].split(";", 1)[0],
                            }.items()
                        ],
                    },
                    receive,
                    send,
                )

            task = asyncio.create_task(
                asgi()
                if trigger == "disconnect"
                else client.post(endpoint + "/run", headers=headers, json=payload)
            )
            await asyncio.wait_for(started.wait(), 2)
            if trigger == "cancel":
                assert (
                    await client.post(
                        endpoint + "/cancel", headers=headers, json={"ticket": ticket}
                    )
                ).json()["code"] == "cancelled"
            elif trigger == "logout":
                assert (
                    await client.post(f"{PREFIX}/logout", headers=headers)
                ).status_code == 204
            elif trigger == "expiry":
                now[0] += 301
            elif trigger == "catalog":
                path.unlink()
            else:
                disconnected.set()
            response = await asyncio.wait_for(task, 2)
            await asyncio.wait_for(closed.wait(), 2)
            if response is not None:
                assert "result" not in response.json()
            assert not any(b'"result"' in m.get("body", b"") for m in messages)
            assert Path(seen[0].lease.cancellation).exists()

    asyncio.run(exercise())
