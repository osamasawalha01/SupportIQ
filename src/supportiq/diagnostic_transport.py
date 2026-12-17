"""Shared bounds for the diagnostic worker's network operations."""

import socket
from ipaddress import ip_address
from time import monotonic

from supportiq.diagnostic_policy import Address, public_address
from supportiq.schemas.diagnostics import DEADLINE_SECONDS, ResultCode


class ProbeFailure(Exception):
    def __init__(self, code: ResultCode):
        super().__init__(code)
        self.code = code


def remaining(deadline: float) -> float:
    now = monotonic()
    if not now < deadline <= now + DEADLINE_SECONDS:
        raise ProbeFailure("timeout")
    # Subtracting the timestamps can round a valid full budget above the cap.
    return min(deadline - now, DEADLINE_SECONDS)


def connect(sock: socket.socket, address: Address, port: int, deadline: float) -> None:
    """Use the already validated literal and confirm the OS-reported peer."""
    text = str(public_address(str(address)))
    tail = () if address.version == 4 else (0, 0)
    sock.settimeout(remaining(deadline))
    sock.connect((text, port, *tail))
    peer = sock.getpeername()
    if peer != (text, port, *tail):
        # Platforms can present a different but equivalent IPv6 spelling.
        if peer[1:] != (port, *tail) or ip_address(peer[0]) != address:
            raise ProbeFailure("destination_blocked")
    remaining(deadline)


def receive_exact(sock: socket.socket, size: int, deadline: float) -> bytes:
    output = bytearray()
    while len(output) < size:
        sock.settimeout(remaining(deadline))
        part = sock.recv(size - len(output))
        if not part:
            raise ProbeFailure("protocol_error")
        output.extend(part)
    return bytes(output)
