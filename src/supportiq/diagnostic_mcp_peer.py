"""Private, one-call MCP subprocess. The supervisor is the sole probe authority."""

import os
import sys
from pathlib import Path
from time import monotonic
from uuid import UUID

from pydantic import Field, ValidationError

from supportiq.diagnostic_mcp_protocol import (
    TOOLS,
    McpRejected,
    stdio_streams,
    tool_schemas,
)
from supportiq.diagnostic_policy import DiagnosticPolicy, OwnerBinding
from supportiq.diagnostic_supervisor import DiagnosticSupervisor
from supportiq.schemas._common import Contract
from supportiq.schemas.diagnostics import DiagnosticRequest, DiagnosticResult

LEASE_ENV = "SUPPORTIQ_DIAGNOSTIC_LEASE"
POLL_SECONDS = 0.025


class Lease(Contract):
    call: UUID
    revision: int = Field(ge=1)
    expires: float = Field(allow_inf_nan=False)
    deadline: float = Field(allow_inf_nan=False)
    cancellation: str
    catalog: DiagnosticPolicy
    request: DiagnosticRequest


async def serve(lease: Lease, receive, send):
    import anyio
    from mcp.server.lowlevel import Server
    from mcp.shared.exceptions import MCPError
    from mcp_types import CallToolResult, ListToolsResult, Tool

    supervisor = DiagnosticSupervisor()
    supervisor.replace_catalog(lease.catalog)
    binding = OwnerBinding(
        lease.call, lease.revision, lease.expires, frozenset({lease.request.target_id})
    )
    supervisor.set_owner(binding)
    stop = Path(lease.cancellation)

    def revoked() -> bool:
        try:
            return monotonic() >= min(lease.expires, lease.deadline) or stop.exists()
        except OSError:
            return True

    async def watch():
        while not revoked():
            await anyio.sleep(POLL_SECONDS)
        supervisor.set_owner(None)

    async def list_tools(_context, _params):
        schemas, output = tool_schemas()
        return ListToolsResult(
            tools=[
                Tool(
                    name=name,
                    input_schema=schemas[name],
                    output_schema=output,
                )
                for name in sorted(TOOLS)
            ]
        )

    async def call_tool(_context, params):
        args = params.arguments or {}
        expected = (
            {"target_id", "record_type"}
            if params.name == "dns_lookup"
            else {"target_id"}
        )
        if params.name not in TOOLS or args.keys() != expected:
            raise MCPError(code=-32602, message="invalid diagnostic arguments")
        try:
            request = DiagnosticRequest.model_validate(
                {"schema_version": 1, "operation": params.name, **args}, strict=True
            )
        except ValidationError:
            raise MCPError(
                code=-32602, message="invalid diagnostic arguments"
            ) from None
        if request != lease.request or revoked():
            raise MCPError(code=-32602, message="ineligible diagnostic")
        ticket = supervisor.admit(request, binding, deadline=lease.deadline)
        if not isinstance(ticket, UUID):
            raise MCPError(code=-32000, message="diagnostic unavailable")
        try:
            wire = await anyio.to_thread.run_sync(
                supervisor.collect, ticket, abandon_on_cancel=True
            )
        finally:
            supervisor.cancel(ticket)
        if wire is None or revoked():
            raise MCPError(code=-32000, message="diagnostic cancelled")
        result = DiagnosticResult.model_validate_json(wire, strict=True)
        return CallToolResult(
            content=[],
            structured_content=result.model_dump(mode="json", exclude_none=True),
        )

    server = Server(
        "supportiq-diagnostics", on_list_tools=list_tools, on_call_tool=call_tool
    )
    try:
        async with anyio.create_task_group() as group:
            group.start_soon(watch)
            async with stdio_streams(receive, send, server=True) as streams:
                await server.run(
                    *streams,
                    server.create_initialization_options(),
                    raise_exceptions=True,
                )
            group.cancel_scope.cancel()
    finally:
        if not supervisor.shutdown():
            raise McpRejected("probe teardown unconfirmed")


def main():
    import anyio

    async def receive():
        return await anyio.to_thread.run_sync(
            sys.stdin.buffer.read1, 4096, abandon_on_cancel=True
        )

    def write(wire):
        sys.stdout.buffer.write(wire)
        sys.stdout.buffer.flush()

    async def send(wire):
        await anyio.to_thread.run_sync(write, wire, abandon_on_cancel=True)

    try:
        raw = os.environ.pop(LEASE_ENV)
        if len(raw.encode()) > 32 * 1024:
            return 1
        lease = Lease.model_validate_json(raw, strict=True)
        anyio.run(serve, lease, receive, send)
    except Exception:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
