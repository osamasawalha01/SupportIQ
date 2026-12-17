"""Exercise the private worker with scripted DNS outcomes and no network."""

from datetime import UTC, datetime
from io import BytesIO
from uuid import uuid4

import pytest

from supportiq import diagnostic_dns as dns
from supportiq import diagnostic_tls as tls
from supportiq import diagnostic_transport as transport
from supportiq import diagnostic_worker as worker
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
from supportiq.diagnostic_policy import DiagnosticTarget
from supportiq.schemas.diagnostics import DiagnosticRequest, DnsRecord, TlsObservation


@pytest.mark.parametrize(
    "scenario", ["dns", "nodata", "dns_failure", "tls", "split_timeout", "bad_grant"]
)
def test_worker_script_keeps_gates_and_typed_outcomes(monkeypatch, scenario):
    target = DiagnosticTarget(
        schema_version=1,
        target_id="edge",
        hostname="edge.supportiq-fixture.org.",
        operations=("dns_lookup", "tls_check"),
    )
    request = (
        DiagnosticRequest(schema_version=1, target_id="edge", operation="tls_check")
        if scenario in ("tls", "split_timeout")
        else DiagnosticRequest(
            schema_version=1, target_id="edge", operation="dns_lookup", record_type="A"
        )
    )
    now = 60.000000002  # (now + 5) - now rounds above five.
    monkeypatch.setattr(worker, "monotonic", lambda: now)
    monkeypatch.setattr(transport, "monotonic", lambda: now)
    start = Start(
        call_id=uuid4(),
        generation=1,
        request=request,
        target=target,
        resolver="8.8.8.8",
        started=now,
        deadline=now + 5,
    )
    source, sink = BytesIO(), BytesIO()
    write_frame(source, start, CONTROL_BYTES)
    phases = (
        ["dns", "dns", "tls"]
        if scenario == "tls"
        else (["dns", "dns"] if scenario == "split_timeout" else ["dns"])
    )
    for seq, phase in enumerate(phases, 1):
        write_frame(
            source,
            Step(
                kind="grant",
                call_id=start.call_id,
                generation=2 if scenario == "bad_grant" else 1,
                sequence=seq,
                phase=phase,
            ),
            CONTROL_BYTES,
        )
    source.seek(0)
    queries = []

    def lookup(self, configured, kind):
        assert configured == target
        self.permit()
        queries.append(kind)
        if scenario == "dns_failure" or (
            scenario == "split_timeout" and kind == "AAAA"
        ):
            return dns.DnsFailure(kind, "timeout")
        if scenario == "nodata" or kind == "AAAA":
            return dns.DnsAnswer(kind, "nodata", ())
        return dns.DnsAnswer(
            kind, "positive", (), (DnsRecord(value="8.8.4.4", ttl_seconds=30),)
        )

    def handshake(peer, hostname, deadline, permit):
        assert scenario == "tls" and str(peer) == "8.8.4.4"
        assert hostname == target.hostname and deadline == start.deadline
        permit()
        return TlsObservation(
            operation="tls_check",
            protocol="TLSv1.3",
            certificate_not_after_utc=datetime(2030, 1, 1, tzinfo=UTC),
        )

    monkeypatch.setattr(dns.DnsProbe, "lookup", lookup)
    monkeypatch.setattr(tls, "handshake", handshake)
    if scenario == "bad_grant":
        with pytest.raises(ProtocolError, match="invalid permission"):
            worker.serve(source, sink)
        assert not queries
        return
    worker.serve(source, sink)
    sink.seek(0)
    for seq, phase in enumerate(phases, 1):
        assert read_frame(sink, REPLY_BYTES) == Step(
            kind="step", call_id=start.call_id, generation=1, sequence=seq, phase=phase
        )
    frame = read_frame(sink, REPLY_BYTES)
    assert isinstance(frame, Result)
    assert frame.result.code == {
        "nodata": "no_record",
        "dns_failure": "timeout",
        "split_timeout": "timeout",
    }.get(scenario, "observed")
    assert queries == (["A", "AAAA"] if request.operation == "tls_check" else ["A"])
    assert read_frame(sink, REPLY_BYTES) is None
