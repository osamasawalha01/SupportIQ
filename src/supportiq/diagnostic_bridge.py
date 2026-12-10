"""Owner-side MCP launch, independent cancellation, and process-tree containment."""

import asyncio
import json
import os
import signal
import stat
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from importlib.util import find_spec
from pathlib import Path
from time import monotonic
from uuid import UUID

from supportiq.diagnostic_mcp_peer import LEASE_ENV, POLL_SECONDS, Lease
from supportiq.diagnostic_mcp_protocol import (
    MCP_REVISION,
    McpRejected,
    stdio_streams,
    tool_schemas,
)
from supportiq.diagnostic_policy import DiagnosticPolicy, encode_result
from supportiq.schemas.diagnostics import DiagnosticRequest, DiagnosticResult

CLEANUP_SECONDS = 1.0
MAX_CATALOG_BYTES = 32 * 1024


def read_catalog(path: Path) -> bytes:
    if not stat.S_ISREG(path.lstat().st_mode):
        raise McpRejected("catalog is not a regular file")
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0))
    with os.fdopen(fd, "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise McpRejected("catalog is not a regular file")
        wire = stream.read(MAX_CATALOG_BYTES + 1)
    if len(wire) > MAX_CATALOG_BYTES:
        raise McpRejected("catalog too large")
    return wire


class ProcessTree:
    """Contain the MCP peer and its only descendants before writing any input."""

    def __init__(self, pid: int):
        self.pid = pid
        self.job = None
        if sys.platform == "win32":
            import win32api
            import win32con
            import win32job

            job = win32job.CreateJobObject(None, "")
            try:
                limits = win32job.QueryInformationJobObject(
                    job, win32job.JobObjectExtendedLimitInformation
                )
                limits["BasicLimitInformation"]["LimitFlags"] |= (
                    win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
                )
                win32job.SetInformationJobObject(
                    job, win32job.JobObjectExtendedLimitInformation, limits
                )
                handle = win32api.OpenProcess(
                    win32con.PROCESS_SET_QUOTA | win32con.PROCESS_TERMINATE, False, pid
                )
                try:
                    win32job.AssignProcessToJobObject(job, handle)
                finally:
                    handle.Close()
            except Exception:
                job.Close()
                raise
            self.job = job

    def alive(self) -> bool:
        if self.job is not None:
            import win32job

            data = win32job.QueryInformationJobObject(
                self.job, win32job.JobObjectBasicAccountingInformation
            )
            return data["ActiveProcesses"] != 0
        try:
            os.killpg(self.pid, 0)
        except ProcessLookupError:
            return False
        return True

    def kill(self):
        if self.job is not None:
            import win32job

            win32job.TerminateJobObject(self.job, 1)
        else:
            try:
                os.killpg(self.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass

    def close(self):
        if self.job is not None:
            self.job.Close()


@dataclass
class Invocation:
    lease: Lease
    request: DiagnosticRequest
    directory: tempfile.TemporaryDirectory
    cancelled: bool = False
    cleaned: bool = False

    def cancel(self):
        self.cancelled = True
        self.signal_stop()

    def signal_stop(self):
        try:
            Path(self.lease.cancellation).touch(exist_ok=True)
        except OSError:
            # Parent teardown still terminates the contained tree.
            pass


class DiagnosticBridge:
    """Own one gateway slot until the peer and any probe descendants are gone."""

    def __init__(self, catalog_path: Path):
        self.path = catalog_path
        self.wire = read_catalog(catalog_path)
        self.policy = DiagnosticPolicy.model_validate_json(self.wire, strict=True)
        self.active: Invocation | None = None
        self.latched = False
        self.revoked = False

    def available(self) -> bool:
        if not self.revoked:
            try:
                self.revoked = read_catalog(self.path) != self.wire
            except (OSError, ValueError):
                self.revoked = True
        if self.revoked and self.active:
            self.active.cancel()
        return (
            not self.revoked
            and not self.latched
            and self.policy.live_enabled
            and (find_spec("mcp") is not None and find_spec("dns") is not None)
        )

    def acquire(
        self,
        request: DiagnosticRequest,
        *,
        call: UUID,
        revision: int,
        expires: float,
        deadline: float,
    ) -> Invocation | str:
        if not self.available():
            return "unavailable"
        if self.active is not None:
            return "busy"
        target = next(
            (
                item
                for item in self.policy.targets
                if item.target_id == request.target_id
            ),
            None,
        )
        if target is None or request.operation not in target.operations:
            return "denied"
        if monotonic() >= min(deadline, expires):
            return "timeout"
        catalog = self.policy.model_copy(update={"targets": (target,)})
        directory = tempfile.TemporaryDirectory(prefix="supportiq-diagnostics-")
        lease = Lease(
            call=call,
            revision=revision,
            expires=expires,
            deadline=min(deadline, expires),
            cancellation=str(Path(directory.name) / "revoked"),
            catalog=catalog,
            request=request,
        )
        self.active = Invocation(lease, request, directory)
        return self.active

    async def execute(self, invocation: Invocation) -> DiagnosticResult | None:
        import anyio

        process = tree = None
        result = None
        try:
            remaining = invocation.lease.deadline - monotonic()
            if remaining > 0 and not invocation.cancelled:
                with anyio.fail_after(remaining):
                    # Do not lose the handle if cancellation arrives during process creation.
                    with anyio.CancelScope(shield=True):
                        env = {
                            key: os.environ[key]
                            for key in ("SYSTEMROOT", "WINDIR")
                            if key in os.environ
                        }
                        env[LEASE_ENV] = invocation.lease.model_dump_json(
                            exclude_unset=True
                        )
                        executable = sys.executable
                        if sys.platform == "win32":
                            # Start the interpreter directly so the venv redirector
                            # cannot create the peer before we attach the job.
                            executable = sys._base_executable
                            env["__PYVENV_LAUNCHER__"] = sys.executable
                        process = await anyio.open_process(
                            [
                                executable,
                                "-I",
                                "-B",
                                "-m",
                                "supportiq.diagnostic_mcp_peer",
                            ],
                            stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL,
                            env=env,
                            start_new_session=sys.platform != "win32",
                        )
                        tree = ProcessTree(process.pid)
                    async with anyio.create_task_group() as group:

                        async def watch():
                            while not invocation.cancelled:
                                await anyio.sleep(POLL_SECONDS)
                            group.cancel_scope.cancel()

                        group.start_soon(watch)
                        if not invocation.cancelled:
                            result = await exchange(process, invocation)
                        group.cancel_scope.cancel()
        except Exception:
            result = None
        finally:
            if result is None:
                invocation.signal_stop()
            with anyio.CancelScope(shield=True):
                try:
                    await close_peer(process, tree)
                    invocation.cleaned = True
                except Exception:
                    self.latched = True
                if invocation.cleaned:
                    try:
                        invocation.directory.cleanup()
                    except OSError:
                        pass
        return result if invocation.cleaned and not invocation.cancelled else None

    def release(self, invocation: Invocation):
        if self.active is invocation and invocation.cleaned:
            self.active = None

    async def shutdown(self) -> bool:
        self.revoked = True
        call = self.active
        if call is None:
            return True
        call.cancel()
        deadline = monotonic() + CLEANUP_SECONDS + 2 * POLL_SECONDS
        while not call.cleaned and not self.latched and monotonic() < deadline:
            await asyncio.sleep(POLL_SECONDS)
        return call.cleaned


async def exchange(process, invocation: Invocation) -> DiagnosticResult:
    import anyio
    from mcp.client.session import ClientSession

    async def receive():
        try:
            return await process.stdout.receive(4096)
        except anyio.EndOfStream:
            return b""

    async with stdio_streams(receive, process.stdin.send, server=False) as streams:
        async with ClientSession(*streams) as client:
            initialized = await client.initialize()
            if initialized.protocol_version != MCP_REVISION:
                raise McpRejected("revision mismatch")
            listing = await client.list_tools()
            schemas, output = tool_schemas()
            if (
                listing.next_cursor is not None
                or len(listing.tools) != len(schemas)
                or {tool.name for tool in listing.tools} != set(schemas)
                or any(
                    tool.input_schema != schemas[tool.name]
                    or tool.output_schema != output
                    for tool in listing.tools
                )
            ):
                raise McpRejected("unexpected tool registry")
            arguments = invocation.request.model_dump(
                exclude={"schema_version", "operation"}, exclude_none=True
            )
            response = await client.call_tool(invocation.request.operation, arguments)
            if (
                response.is_error
                or response.content
                or response.structured_content is None
            ):
                raise McpRejected("invalid tool result")
            result = DiagnosticResult.model_validate_json(
                json.dumps(
                    response.structured_content,
                    ensure_ascii=False,
                    separators=(",", ":"),
                ),
                strict=True,
            )
            encode_result(invocation.request, result)
            return result


async def close_peer(process, tree):
    """Reap the leader and confirm the Windows job or POSIX group is empty."""
    import anyio

    if process is None:
        return
    deadline = monotonic() + CLEANUP_SECONDS
    try:
        with anyio.move_on_after(0.1):
            await process.stdin.aclose()
            await process.wait()
        if tree is not None and tree.alive():
            tree.kill()
        elif process.returncode is None:
            process.kill()  # No bytes were sent if containment setup failed.
        with anyio.fail_after(max(0, deadline - monotonic())):
            await process.wait()
            while tree is not None and tree.alive():
                await anyio.sleep(POLL_SECONDS)
            await process.aclose()
    finally:
        if tree is not None:
            tree.close()
