"""One verified TLS handshake to an approved numeric endpoint."""

import socket
import ssl
from datetime import UTC, datetime
from typing import Callable

from supportiq.diagnostic_policy import Address, public_address
from supportiq.diagnostic_transport import ProbeFailure, connect, remaining
from supportiq.schemas.diagnostics import TlsObservation, canonical_hostname


def verified_context() -> ssl.SSLContext:
    # Unlike create_default_context, the explicit context does not consult SSLKEYLOGFILE.
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.load_default_certs(ssl.Purpose.SERVER_AUTH)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.maximum_version = ssl.TLSVersion.TLSv1_3
    context.hostname_checks_common_name = False
    if context.hostname_checks_common_name or context.keylog_filename is not None:
        raise ProbeFailure("protocol_error")
    return context


def handshake(
    peer: Address, hostname: str, deadline: float, permit: Callable[[], None]
) -> TlsObservation:
    try:
        peer = public_address(str(peer))
    except ValueError:
        raise ProbeFailure("destination_blocked") from None
    context = verified_context()
    family = socket.AF_INET if peer.version == 4 else socket.AF_INET6
    server_name = canonical_hostname(hostname).removesuffix(".")
    permit()
    try:
        with socket.socket(family, socket.SOCK_STREAM) as raw:
            connect(raw, peer, 443, deadline)
            with context.wrap_socket(
                raw, server_hostname=server_name, do_handshake_on_connect=False
            ) as stream:
                stream.settimeout(remaining(deadline))
                stream.do_handshake()
                identity = stream.getpeercert()
                protocol = stream.version()
        remaining(deadline)
    except TimeoutError:
        raise ProbeFailure("timeout") from None
    except ssl.SSLCertVerificationError:
        raise ProbeFailure("certificate_unverified") from None
    except OSError:
        raise ProbeFailure("connection_error") from None
    if not identity or not any(
        kind == "DNS" for kind, _ in identity.get("subjectAltName", ())
    ):
        raise ProbeFailure("certificate_unverified")
    if protocol not in ("TLSv1.2", "TLSv1.3"):
        raise ProbeFailure("protocol_error")
    try:
        expiry = datetime.fromtimestamp(
            ssl.cert_time_to_seconds(identity["notAfter"]), UTC
        )
    except (KeyError, ValueError, OSError, OverflowError):
        raise ProbeFailure("protocol_error") from None
    return TlsObservation(
        operation="tls_check", protocol=protocol, certificate_not_after_utc=expiry
    )
