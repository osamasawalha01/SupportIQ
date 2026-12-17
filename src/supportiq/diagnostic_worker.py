"""One-shot, private DNS/TLS worker. No browser, CLI arguments, or MCP."""

import sys
from datetime import UTC, datetime
from time import monotonic
from typing import BinaryIO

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
from supportiq.diagnostic_policy import DiagnosticPolicy, encode_result
from supportiq.diagnostic_transport import ProbeFailure, remaining
from supportiq.schemas.diagnostics import (
    DEADLINE_SECONDS,
    DiagnosticResult,
    DnsObservation,
)


def serve(reader: BinaryIO, writer: BinaryIO) -> None:
    start = read_frame(reader, CONTROL_BYTES)
    if (
        not isinstance(start, Start)
        or start.target.target_id != start.request.target_id
        or start.request.operation not in start.target.operations
        or not start.started < start.deadline <= start.started + DEADLINE_SECONDS
        or monotonic() < start.started
    ):
        raise ProtocolError("invalid start")
    DiagnosticPolicy(
        schema_version=1,
        live_enabled=True,
        resolver_address=start.resolver,
        targets=(start.target,),
    )
    sequence = 0

    def permit(phase):
        nonlocal sequence
        remaining(start.deadline)
        sequence += 1
        step = Step(
            kind="step",
            call_id=start.call_id,
            generation=start.generation,
            sequence=sequence,
            phase=phase,
        )
        write_frame(writer, step, CONTROL_BYTES)
        grant = read_frame(reader, CONTROL_BYTES)
        if grant != step.model_copy(update={"kind": "grant"}):
            raise ProtocolError("invalid permission")
        remaining(start.deadline)

    observation = None
    try:
        remaining(start.deadline)
        from supportiq.diagnostic_dns import DnsFailure, DnsProbe, select_peer

        dns = DnsProbe(start.resolver, start.deadline, lambda: permit("dns"))
        if start.request.record_type is not None:
            answer = dns.lookup(start.target, start.request.record_type)
            if isinstance(answer, DnsFailure):
                raise ProbeFailure(answer.code)
            if answer.outcome != "positive":
                raise ProbeFailure(
                    "name_not_found" if answer.outcome == "nxdomain" else "no_record"
                )
            observation = DnsObservation(
                operation="dns_lookup",
                record_type=answer.record_type,
                records=answer.records,
            )
        else:
            from supportiq.diagnostic_tls import handshake

            ipv4 = dns.lookup(start.target, "A")
            ipv6 = dns.lookup(start.target, "AAAA")
            peer = select_peer(ipv4, ipv6)
            observation = handshake(
                peer, start.target.hostname, start.deadline, lambda: permit("tls")
            )
        code = "observed"
    except ProbeFailure as failure:
        code = failure.code
    except ImportError:
        code = "protocol_error"
    result = DiagnosticResult(
        schema_version=1,
        target_id=start.request.target_id,
        operation=start.request.operation,
        code=code,
        observation=observation if code == "observed" else None,
        measured_at_utc=datetime.now(UTC),
        duration_ms=min(
            DEADLINE_SECONDS * 1000, int((monotonic() - start.started) * 1000)
        ),
    )
    encode_result(start.request, result)
    write_frame(
        writer,
        Result(call_id=start.call_id, generation=start.generation, result=result),
        REPLY_BYTES,
    )


def main() -> int:
    try:
        serve(sys.stdin.buffer, sys.stdout.buffer)
    except (OSError, ProtocolError, ValueError):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
