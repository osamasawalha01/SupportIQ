"""Bounded stdio and the restricted diagnostic MCP conversation."""

import json
from contextlib import asynccontextmanager

from supportiq.diagnostic_ipc import (
    CONTROL_BYTES,
    ProtocolError,
    reject_constant,
    unique_object,
)
from supportiq.schemas.diagnostics import DiagnosticResult

MCP_REVISION = "2025-11-25"
FRAME_BYTES = 64 * 1024
TOOLS = frozenset({"dns_lookup", "tls_check"})


def tool_schemas():
    target = {"type": "string", "pattern": "^[a-z][a-z0-9_-]{0,31}$"}
    properties = {
        "dns_lookup": {
            "target_id": target,
            "record_type": {"enum": ["A", "AAAA", "CNAME"]},
        },
        "tls_check": {"target_id": target},
    }
    return {
        name: {
            "type": "object",
            "properties": fields,
            "required": list(fields),
            "additionalProperties": False,
        }
        for name, fields in properties.items()
    }, DiagnosticResult.model_json_schema()


class McpRejected(ValueError):
    """An invalid private transport or tool message."""


def strict_object(wire: bytes) -> dict:
    try:
        value = json.loads(
            wire.decode("utf-8"),
            object_pairs_hook=unique_object,
            parse_constant=reject_constant,
        )
    except (ValueError, RuntimeError, ProtocolError):
        raise McpRejected("invalid JSON") from None
    if not isinstance(value, dict):
        raise McpRejected("object required")
    return value


def request_id(value) -> bool:
    return type(value) is int and 0 <= value <= 2**31 - 1


class StdioFrames:
    def __init__(self):
        self.buffer = bytearray()

    def feed(self, data: bytes):
        # Callers read fixed 4 KiB chunks. Limit each frame before UTF-8 or JSON.
        parts = data.split(b"\n")
        for index, part in enumerate(parts):
            if len(self.buffer) + len(part) > FRAME_BYTES:
                raise McpRejected("frame too large")
            self.buffer.extend(part)
            if index < len(parts) - 1:
                if not self.buffer:
                    raise McpRejected("empty frame")
                yield bytes(self.buffer)
                self.buffer.clear()

    def finish(self):
        if self.buffer:
            raise McpRejected("partial frame")


class Conversation:
    """One initialize handshake and at most one diagnostic call per peer."""

    def __init__(self):
        self.pending = None
        self.last_id = -1
        self.negotiated = False
        self.ready = False
        self.called = False
        self.listed = False

    def check(self, wire: bytes, *, from_client: bool) -> dict:
        obj = strict_object(wire)
        if obj.get("jsonrpc") != "2.0":
            raise McpRejected("invalid JSON-RPC version")
        if from_client:
            self._request(obj, len(wire))
        else:
            self._response(obj)
        return obj

    def _request(self, obj: dict, size: int):
        method = obj.get("method")
        params = obj.get("params", {})
        if not isinstance(params, dict) or set(obj) - {
            "jsonrpc",
            "method",
            "id",
            "params",
        }:
            raise McpRejected("invalid protocol request")
        if method == "notifications/initialized":
            if "id" in obj or params or not self.negotiated or self.ready:
                raise McpRejected("unexpected initialization")
            self.ready = True
            return
        if method == "notifications/cancelled":
            if (
                "id" in obj
                or set(params) - {"requestId", "reason"}
                or not request_id(params.get("requestId"))
                or self.pending != (params["requestId"], "tools/call")
            ):
                raise McpRejected("unmatched cancellation")
            return
        identifier = obj.get("id")
        if (
            not request_id(identifier)
            or identifier <= self.last_id
            or self.pending is not None
        ):
            raise McpRejected("invalid or repeated request ID")
        if method == "initialize":
            if (
                self.negotiated
                or params.get("protocolVersion") != MCP_REVISION
                or params.get("capabilities") != {}
            ):
                raise McpRejected("unsupported negotiation")
            if set(params) != {"protocolVersion", "capabilities", "clientInfo"}:
                raise McpRejected("initialization fields")
        elif method == "tools/list":
            if not self.ready or self.called or self.listed or params:
                raise McpRejected("invalid tool list")
            self.listed = True
        elif method == "tools/call":
            if (
                not self.ready
                or not self.listed
                or self.called
                or size > CONTROL_BYTES
                or set(params) != {"name", "arguments"}
                or not isinstance(params["name"], str)
                or params["name"] not in TOOLS
                or not isinstance(params["arguments"], dict)
            ):
                raise McpRejected("invalid tool call")
            self.called = True
        else:
            raise McpRejected("unsupported method")
        self.last_id = identifier
        self.pending = identifier, method

    def _response(self, obj: dict):
        identifier = obj.get("id")
        if (
            not request_id(identifier)
            or self.pending is None
            or identifier != self.pending[0]
        ):
            raise McpRejected("unmatched response")
        method = self.pending[1]
        self.pending = None
        result = obj.get("result")
        if set(obj) == {"jsonrpc", "id", "error"} and isinstance(obj["error"], dict):
            return
        if set(obj) != {"jsonrpc", "id", "result"} or not isinstance(result, dict):
            raise McpRejected("invalid response")
        if method == "initialize":
            capabilities = result.get("capabilities")
            if result.get("protocolVersion") != MCP_REVISION or capabilities not in (
                {"tools": {"listChanged": False}},
                {"tools": {"listChanged": False}, "extensions": {}},
            ):
                raise McpRejected("unexpected server capabilities")
            self.negotiated = True


@asynccontextmanager
async def stdio_streams(receive, send, *, server: bool):
    """Use official SDK messages over bounded binary pipes in both directions."""
    import anyio
    from mcp.shared.message import SessionMessage
    from mcp_types import jsonrpc_message_adapter

    conversation = Conversation()
    received_send, received = anyio.create_memory_object_stream(0)
    outgoing, outgoing_receive = anyio.create_memory_object_stream(0)
    frames = StdioFrames()

    async def pump_read():
        async with received_send:
            while chunk := await receive():
                for wire in frames.feed(chunk):
                    conversation.check(wire, from_client=server)
                    parsed = jsonrpc_message_adapter.validate_json(wire, by_name=False)
                    await received_send.send(SessionMessage(parsed))
            frames.finish()

    async def pump_write():
        async with outgoing_receive:
            async for message in outgoing_receive:
                wire = message.message.model_dump_json(
                    by_alias=True, exclude_unset=True, exclude_none=True
                ).encode()
                if len(wire) > FRAME_BYTES:
                    raise McpRejected("frame too large")
                conversation.check(wire, from_client=not server)
                await send(wire + b"\n")

    async with anyio.create_task_group() as group:
        group.start_soon(pump_read)
        group.start_soon(pump_write)
        try:
            yield received, outgoing
        finally:
            group.cancel_scope.cancel()
