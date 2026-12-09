"""Synthetic DNS wire and verified TLS boundary tests. No external sockets."""

import socket
import ssl
from datetime import UTC, datetime
from ipaddress import ip_address
from time import monotonic

import pytest
from dns import flags, message, rcode, rrset

from supportiq import diagnostic_dns as dns
from supportiq import diagnostic_tls as tls
from supportiq import diagnostic_transport as transport
from supportiq.diagnostic_policy import DiagnosticTarget
from supportiq.diagnostic_transport import ProbeFailure
from supportiq.schemas.diagnostics import DnsRecord

TARGET = DiagnosticTarget(
    schema_version=1,
    target_id="edge",
    hostname="edge.supportiq-fixture.org.",
    aliases=("cdn.supportiq-fixture.org.",),
    operations=("dns_lookup", "tls_check"),
)
HOST = TARGET.hostname
ALIAS = TARGET.aliases[0]
SOA = rrset.from_text(
    "supportiq-fixture.org.",
    60,
    "IN",
    "SOA",
    "ns.supportiq-fixture.org. admin.supportiq-fixture.org. 1 60 60 60 60",
)


def reply(kind="A", *, rows=(), negative=False, code=rcode.NOERROR):
    result = message.make_response(message.make_query(HOST, kind))
    result.set_rcode(code)
    for owner, record_type, *values in rows:
        result.answer.append(rrset.from_text(owner, 60, "IN", record_type, *values))
    if negative:
        result.authority.append(SOA)
    return result


def answer(value, kind="A", *, owner=HOST):
    return (owner, kind, value)


def check_error(code, fn, *args):
    with pytest.raises(ProbeFailure) as error:
        fn(*args)
    assert error.value.code == code


def test_dns_wire_requires_correlated_question_and_preparse_limits():
    response = reply(rows=(answer("8.8.8.8"),))
    query = message.make_query(HOST, "A", id=response.id)
    wire = response.to_wire()
    assert dns.matched_reply(wire, query).answer
    for unrelated in (
        message.make_query(HOST, "AAAA", id=response.id),
        message.make_query(HOST, "A", id=(response.id + 1) % 65536),
        message.make_query(ALIAS, "A", id=response.id),
    ):
        check_error("protocol_error", dns.matched_reply, wire, unrelated)
    check_error("protocol_error", dns.matched_reply, query.to_wire(), query)
    response.flags |= flags.TC
    assert dns.matched_reply(response.to_wire(), query) is None
    check_error("protocol_error", dns.matched_reply, bytes(8193), query)
    check_error("protocol_error", dns.matched_reply, bytes(11), query)
    oversized = wire[:6] + (17).to_bytes(2) + wire[8:]
    check_error("protocol_error", dns.matched_reply, oversized, query)
    with pytest.raises(Exception, match="junk"):
        dns.matched_reply(wire + b"junk", query)


@pytest.mark.parametrize(
    ("response", "kind", "expected"),
    [
        (reply(), "A", "resolver_error"),
        (reply(code=rcode.NXDOMAIN), "A", "resolver_error"),
        (reply(code=rcode.SERVFAIL), "A", "resolver_error"),
        (reply(rows=(answer("8.8.8.8"),), code=rcode.NXDOMAIN), "A", "protocol_error"),
        (reply(rows=(answer("::1", "AAAA"),)), "A", "protocol_error"),
        (reply(rows=(answer("8.8.8.8", owner=ALIAS),)), "A", "protocol_error"),
        (
            reply(rows=(answer(ALIAS, "CNAME"), answer(HOST, "CNAME", owner=ALIAS))),
            "A",
            "destination_blocked",
        ),
        (
            reply(rows=(answer("unexpected.supportiq-fixture.org.", "CNAME"),)),
            "A",
            "destination_blocked",
        ),
        (reply("CNAME", rows=(answer(HOST, "CNAME"),)), "CNAME", "protocol_error"),
        (
            reply("CNAME", rows=(answer(HOST, "CNAME", owner=ALIAS),)),
            "CNAME",
            "protocol_error",
        ),
        (
            reply(
                "CNAME",
                rows=(
                    answer(ALIAS, "CNAME"),
                    answer("other.supportiq-fixture.org.", "CNAME"),
                ),
            ),
            "CNAME",
            "protocol_error",
        ),
    ],
)
def test_interpret_rejects_incomplete_or_conflicting_replies(response, kind, expected):
    check_error(expected, dns.interpret, response, TARGET, kind)


def test_confirmed_nodata_and_alias_chain_are_distinct():
    cname = answer(ALIAS, "CNAME")
    ipv4 = dns.interpret(
        reply(rows=(cname, answer("8.8.4.4", owner=ALIAS))), TARGET, "A"
    )
    ipv6 = dns.interpret(reply("AAAA", rows=(cname,), negative=True), TARGET, "AAAA")
    assert ipv6.outcome == "nodata" and ipv6.chain == ((HOST, ALIAS),)
    assert dns.select_peer(ipv4, ipv6) == ip_address("8.8.4.4")
    assert dns.interpret(reply("CNAME", rows=(cname,)), TARGET, "CNAME").records == (
        DnsRecord(value=ALIAS, ttl_seconds=60),
    )
    assert (
        dns.interpret(reply(code=rcode.NXDOMAIN, negative=True), TARGET, "A").outcome
        == "nxdomain"
    )
    check_error(
        "resolver_error", dns.select_peer, ipv4, dns.DnsAnswer("AAAA", "nodata", ())
    )


def test_dns_wire_parser_does_not_hide_conflicting_singleton_records():
    response = reply("CNAME", rows=(answer(ALIAS, "CNAME"), answer(HOST, "CNAME")))
    query = message.make_query(HOST, "CNAME", id=response.id)
    parsed = dns.matched_reply(response.to_wire(), query)
    check_error("protocol_error", dns.interpret, parsed, TARGET, "CNAME")


@pytest.mark.parametrize(
    ("a_status", "aaaa_status", "v6", "expected"),
    [
        ("nodata", "positive", "2001:4860::1", "2001:4860::1"),
        ("positive", "positive", "2001:4860::1", "8.8.8.8"),
        ("positive", "positive", "::ffff:8.8.4.4", "destination_blocked"),
        ("nodata", "nodata", None, "no_record"),
        ("nxdomain", "nxdomain", None, "name_not_found"),
        ("nxdomain", "nodata", None, "resolver_error"),
        ("positive", "nodata", "2001:4860::1", "resolver_error"),
    ],
)
def test_select_peer_checks_both_families(a_status, aaaa_status, v6, expected):
    a, aaaa = [
        dns.DnsAnswer(
            kind, status, (), (DnsRecord(value=value, ttl_seconds=60),) if value else ()
        )
        for kind, status, value in (
            ("A", a_status, "8.8.8.8" if a_status == "positive" else None),
            ("AAAA", aaaa_status, v6),
        )
    ]
    if ":" in expected or "." in expected:
        assert str(dns.select_peer(a, aaaa)) == expected
    else:
        check_error(expected, dns.select_peer, a, aaaa)
    check_error("resolver_error", dns.select_peer, aaaa, a)
    check_error("timeout", dns.select_peer, a, dns.DnsFailure("AAAA", "timeout"))


@pytest.mark.parametrize(
    "mode",
    ["positive", "double_tc", "timeout", "os_error", "malformed", "oversized", "stop"],
)
def test_probe_only_falls_back_on_matching_truncation(monkeypatch, mode):
    probe = dns.DnsProbe("8.8.8.8", monotonic() + 1, lambda: None)
    calls = []

    def exchange(wire, *, tcp):
        calls.append(tcp)
        if mode == "timeout":
            raise TimeoutError
        if mode == "os_error":
            raise OSError
        if mode == "stop":
            raise ProbeFailure("destination_blocked")
        if mode == "malformed":
            return bytes(12)
        if mode == "oversized":
            return bytes(8193)
        response = message.make_response(message.from_wire(wire))
        if not tcp or mode == "double_tc":
            response.flags |= flags.TC
        else:
            response.answer.append(rrset.from_text(HOST, 60, "IN", "A", "8.8.4.4"))
        return response.to_wire()

    monkeypatch.setattr(probe, "exchange", exchange)
    outcome = probe.lookup(TARGET, "A")
    assert calls == ([False, True] if mode in ("positive", "double_tc") else [False])
    if mode == "positive":
        assert outcome.records[0].value == "8.8.4.4"
    else:
        assert (
            outcome.code
            == {
                "double_tc": "protocol_error",
                "timeout": "timeout",
                "os_error": "resolver_error",
                "malformed": "protocol_error",
                "oversized": "protocol_error",
                "stop": "destination_blocked",
            }[mode]
        )


class FakeSocket:
    def __init__(self, buffers=(), *, peer=None, short_send=False):
        self.buffers = list(buffers)
        self.peer = peer
        self.short_send = short_send
        self.connected = None
        self.closed = False
        self.writes = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.closed = True

    def settimeout(self, seconds):
        assert 0 < seconds <= 5

    def connect(self, peer):
        self.connected = peer

    def getpeername(self):
        return self.peer or self.connected

    def send(self, data):
        self.writes.append(data)
        return 0 if self.short_send else len(data)

    def sendall(self, data):
        self.writes.append(data)

    def recv(self, count):
        piece = self.buffers.pop(0)
        assert len(piece) <= count
        return piece


@pytest.mark.parametrize(
    "mode", ["udp", "tcp", "bad_size", "short_read", "short_send", "wrong_peer"]
)
def test_socket_io_has_exact_peer_port_read_and_exchange_bounds(monkeypatch, mode):
    buffers = {
        "udp": [b"reply"],
        "tcp": [b"\x00", b"\x0c", b"123456", b"789012"],
        "bad_size": [b"\x20\x01"],
        "short_read": [b"\x00\x0c", b""],
    }.get(mode, [])
    sock = FakeSocket(
        buffers,
        peer=("8.8.8.8", 54) if mode == "wrong_peer" else None,
        short_send=mode == "short_send",
    )
    opened = []
    monkeypatch.setattr(socket, "socket", lambda *args: opened.append(args) or sock)
    permits = []
    probe = dns.DnsProbe("2001:4860::1", monotonic() + 1, lambda: permits.append(True))
    tcp = mode in ("tcp", "bad_size", "short_read")
    if mode in ("udp", "tcp"):
        assert probe.exchange(b"query", tcp=tcp) == (
            b"123456789012" if tcp else b"reply"
        )
        assert sock.writes == [b"\x00\x05query" if tcp else b"query"]
    else:
        with pytest.raises(ProbeFailure) as exc:
            probe.exchange(b"query", tcp=tcp)
        assert exc.value.code == (
            "destination_blocked" if mode == "wrong_peer" else "protocol_error"
        )
    assert sock.closed and sock.connected == ("2001:4860::1", 53, 0, 0)
    assert len(permits) == 1
    assert opened == [
        (socket.AF_INET6, socket.SOCK_STREAM if tcp else socket.SOCK_DGRAM)
    ]
    probe.exchanges = 12
    with pytest.raises(ProbeFailure, match="resolver_error"):
        probe.exchange(b"query", tcp=False)
    assert len(permits) == 1


def test_address_equivalence_and_deadline(monkeypatch):
    equivalent = FakeSocket(peer=("2001:4860:0:0:0:0:0:1", 443, 0, 0))
    transport.connect(equivalent, ip_address("2001:4860::1"), 443, monotonic() + 1)
    monkeypatch.setattr(transport, "monotonic", lambda: 10)
    for invalid in (9, 10, 15.01, float("nan")):
        check_error("timeout", transport.remaining, invalid)
    assert transport.remaining(15) == 5


def test_tls_context_disables_keylog_and_cn(monkeypatch, tmp_path):
    keylog = tmp_path / "unused"
    monkeypatch.setenv("SSLKEYLOGFILE", str(keylog))
    context = tls.verified_context()
    assert context.check_hostname and context.verify_mode == ssl.CERT_REQUIRED
    assert not context.hostname_checks_common_name and context.keylog_filename is None
    assert context.minimum_version == ssl.TLSVersion.TLSv1_2
    assert context.maximum_version == ssl.TLSVersion.TLSv1_3
    assert not keylog.exists()


@pytest.mark.parametrize(
    ("problem", "code"),
    [
        ("", None),
        ("cert", "certificate_unverified"),
        ("timeout", "timeout"),
        ("connection", "connection_error"),
        ("no_san", "certificate_unverified"),
        ("no_cert", "certificate_unverified"),
        ("protocol", "protocol_error"),
        ("expiry", "protocol_error"),
    ],
)
def test_tls_connects_once_and_validates_observation(monkeypatch, problem, code):
    sock, stream = FakeSocket(), FakeSocket()
    calls = []

    def perform():
        reason = {
            "cert": ssl.SSLCertVerificationError,
            "timeout": TimeoutError,
            "connection": OSError,
        }.get(problem)
        if reason:
            raise reason

    stream.do_handshake = perform
    stream.version = lambda: "TLSv1" if problem == "protocol" else "TLSv1.3"
    stream.getpeercert = lambda: (
        None
        if problem == "no_cert"
        else {
            "notAfter": "invalid"
            if problem == "expiry"
            else "Dec 10 00:00:00 2030 GMT",
            "subjectAltName": () if problem == "no_san" else (("DNS", HOST[:-1]),),
        }
    )

    class Context:
        def wrap_socket(self, raw, **settings):
            assert raw is sock
            calls.append(settings)
            return stream

    monkeypatch.setattr(tls, "verified_context", Context)
    monkeypatch.setattr(socket, "socket", lambda family, kind: sock)
    permits = []
    args = ip_address("8.8.4.4"), HOST, monotonic() + 1, lambda: permits.append(True)
    if code:
        check_error(code, tls.handshake, *args)
    else:
        assert tls.handshake(*args).certificate_not_after_utc == datetime(
            2030, 12, 10, tzinfo=UTC
        )
    assert sock.connected == ("8.8.4.4", 443) and sock.closed and stream.closed
    assert permits == [True]
    assert calls == [{"server_hostname": HOST[:-1], "do_handshake_on_connect": False}]
