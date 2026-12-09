"""Explicit DNS I/O and complete address snapshots for the optional worker."""

import socket
from dataclasses import dataclass
from typing import Callable, Literal

from dns import exception, flags, message, opcode, rcode, rdataclass, rdatatype

from supportiq.diagnostic_policy import (
    MAX_DNS_QUERIES,
    MAX_DNS_REPLY_BYTES,
    Address,
    DiagnosticTarget,
    public_address,
    validate_cname_chain,
    validated_addresses,
)
from supportiq.diagnostic_transport import (
    ProbeFailure,
    connect,
    receive_exact,
    remaining,
)
from supportiq.schemas.diagnostics import (
    MAX_RECORDS,
    DnsRecord,
    RecordType,
    ResultCode,
    canonical_hostname,
)

type Outcome = Literal["positive", "nodata", "nxdomain"]
type Chain = tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class DnsAnswer:
    # A parsed negative outcome is returned only with a relevant SOA.
    record_type: RecordType
    outcome: Outcome
    chain: Chain
    records: tuple[DnsRecord, ...] = ()


@dataclass(frozen=True)
class DnsFailure:
    record_type: RecordType
    code: ResultCode


def matched_reply(wire: bytes, query: message.Message) -> message.Message | None:
    if not 12 <= len(wire) <= MAX_DNS_REPLY_BYTES:
        raise ProbeFailure("protocol_error")
    # Count on the wire before the parser can merge records or singleton RRsets.
    if (
        int.from_bytes(wire[4:6]) != 1
        or sum(int.from_bytes(wire[i : i + 2]) for i in (6, 8, 10)) > MAX_RECORDS
    ):
        raise ProbeFailure("protocol_error")
    header = message.from_wire(wire, question_only=True)
    if (
        not header.flags & flags.QR
        or header.opcode() != opcode.QUERY
        or header.id != query.id
        or header.question != query.question
    ):
        raise ProbeFailure("protocol_error")
    if header.flags & flags.TC:
        return None
    return message.from_wire(wire, one_rr_per_rrset=True)


def interpret(
    reply: message.Message, target: DiagnosticTarget, record_type: RecordType
) -> DnsAnswer:
    status = reply.rcode()
    if status not in (rcode.NOERROR, rcode.NXDOMAIN):
        raise ProbeFailure("resolver_error")
    aliases = {}
    data = {}
    for rrset in reply.answer:
        owner = canonical_hostname(rrset.name.to_text())
        if rrset.rdclass != rdataclass.IN or not rrset:
            raise ProbeFailure("protocol_error")
        if rrset.rdtype == rdatatype.CNAME and len(rrset) == 1 and owner not in aliases:
            item = next(iter(rrset))
            alias = canonical_hostname(item.target.to_text())
            aliases[owner] = (alias, rrset.ttl)
        elif (
            rrset.rdtype == rdatatype.from_text(record_type) and record_type != "CNAME"
        ):
            records = data.setdefault(owner, {})
            for item in rrset:
                records[item.address] = min(
                    rrset.ttl, records.get(item.address, rrset.ttl)
                )
        else:
            raise ProbeFailure("protocol_error")

    if record_type == "CNAME" and aliases:
        if set(aliases) != {target.hostname} or status != rcode.NOERROR:
            raise ProbeFailure("protocol_error")
        alias, ttl = aliases[target.hostname]
        if alias == target.hostname:
            raise ProbeFailure("protocol_error")
        return DnsAnswer(
            "CNAME", "positive", (), (DnsRecord(value=alias, ttl_seconds=ttl),)
        )

    # Trace only the answer's chain. Do not query aliases separately.
    hops = []
    terminal = target.hostname
    while terminal in aliases:
        alias, _ = aliases.pop(terminal)
        hops.append((terminal, alias))
        terminal = alias
    if aliases or set(data) - {terminal}:
        raise ProbeFailure("protocol_error")
    chain = tuple(hops)
    try:
        validate_cname_chain(target, chain)
    except ValueError:
        raise ProbeFailure("destination_blocked") from None
    if terminal in data:
        if status != rcode.NOERROR:
            raise ProbeFailure("protocol_error")
        records = tuple(
            DnsRecord(value=value, ttl_seconds=ttl)
            for value, ttl in sorted(data[terminal].items())
        )
        return DnsAnswer(record_type, "positive", chain, records)

    # A recursive referral or a bare empty reply does not confirm no data.
    terminal_name = message.make_query(terminal, record_type).question[0].name
    soas = [
        rrset
        for rrset in reply.authority
        if rrset.rdtype == rdatatype.SOA
        and rrset.rdclass == rdataclass.IN
        and len(rrset) == 1
        and terminal_name.is_subdomain(rrset.name)
    ]
    if len(soas) != 1:
        raise ProbeFailure("resolver_error")
    return DnsAnswer(
        record_type, "nxdomain" if status == rcode.NXDOMAIN else "nodata", chain
    )


def select_peer(ipv4: DnsAnswer | DnsFailure, ipv6: DnsAnswer | DnsFailure) -> Address:
    if (ipv4.record_type, ipv6.record_type) != ("A", "AAAA"):
        raise ProbeFailure("resolver_error")
    for answer in (ipv4, ipv6):
        if isinstance(answer, DnsFailure):
            raise ProbeFailure(answer.code)
    if ipv4.chain != ipv6.chain:
        raise ProbeFailure("resolver_error")
    statuses = (ipv4.outcome, ipv6.outcome)
    if any(
        (answer.outcome == "positive") != bool(answer.records)
        for answer in (ipv4, ipv6)
    ):
        raise ProbeFailure("resolver_error")
    if statuses == ("nxdomain", "nxdomain"):
        raise ProbeFailure("name_not_found")
    if "nxdomain" in statuses:
        raise ProbeFailure("resolver_error")
    if statuses == ("nodata", "nodata"):
        raise ProbeFailure("no_record")
    try:
        return validated_addresses(
            tuple(item.value for item in ipv4.records),
            tuple(item.value for item in ipv6.records),
        )[0]
    except ValueError:
        raise ProbeFailure("destination_blocked") from None


class DnsProbe:
    def __init__(self, resolver: str, deadline: float, permit: Callable[[], None]):
        self.resolver = public_address(resolver)
        self.deadline = deadline
        self.permit = permit
        self.exchanges = 0

    def exchange(self, query: bytes, *, tcp: bool) -> bytes:
        if self.exchanges >= MAX_DNS_QUERIES:
            raise ProbeFailure("resolver_error")
        self.permit()
        self.exchanges += 1
        family = socket.AF_INET if self.resolver.version == 4 else socket.AF_INET6
        kind = socket.SOCK_STREAM if tcp else socket.SOCK_DGRAM
        with socket.socket(family, kind) as sock:
            connect(sock, self.resolver, 53, self.deadline)
            sock.settimeout(remaining(self.deadline))
            if not tcp:
                if sock.send(query) != len(query):
                    raise ProbeFailure("protocol_error")
                sock.settimeout(remaining(self.deadline))
                # An oversize datagram either returns the extra byte or fails the read.
                return sock.recv(MAX_DNS_REPLY_BYTES + 1)
            sock.sendall(len(query).to_bytes(2) + query)
            size = int.from_bytes(receive_exact(sock, 2, self.deadline))
            if not 12 <= size <= MAX_DNS_REPLY_BYTES:
                raise ProbeFailure("protocol_error")
            return receive_exact(sock, size, self.deadline)

    def lookup(
        self, target: DiagnosticTarget, record_type: RecordType
    ) -> DnsAnswer | DnsFailure:
        query = message.make_query(
            target.hostname, record_type, use_edns=0, payload=1232
        )
        try:
            remaining(self.deadline)
            reply = matched_reply(self.exchange(query.to_wire(), tcp=False), query)
            if reply is None:
                reply = matched_reply(self.exchange(query.to_wire(), tcp=True), query)
                if reply is None:
                    raise ProbeFailure("protocol_error")
            result = interpret(reply, target, record_type)
            remaining(self.deadline)
        except ProbeFailure as error:
            return DnsFailure(record_type, error.code)
        except TimeoutError:
            return DnsFailure(record_type, "timeout")
        except OSError:
            return DnsFailure(record_type, "resolver_error")
        except (exception.DNSException, ValueError):
            return DnsFailure(record_type, "protocol_error")
        return result
