"""Private, length-prefixed IPC for one supervised diagnostic."""

import json
from typing import Annotated, BinaryIO, Literal
from uuid import UUID

from pydantic import Field, TypeAdapter, ValidationError

from supportiq.diagnostic_policy import AddressText, DiagnosticTarget
from supportiq.schemas._common import Contract
from supportiq.schemas.diagnostics import (
    RESULT_LIMIT_BYTES,
    DiagnosticRequest,
    DiagnosticResult,
)

CONTROL_BYTES = 4096
REPLY_BYTES = RESULT_LIMIT_BYTES + 512


class ProtocolError(Exception):
    """Invalid or incomplete private IPC."""


class Envelope(Contract):
    version: int = Field(default=1, strict=True, ge=1, le=1)
    call_id: UUID
    generation: int = Field(ge=0)


class Start(Envelope):
    kind: Literal["start"] = "start"
    request: DiagnosticRequest
    target: DiagnosticTarget
    resolver: AddressText
    started: float = Field(ge=0, allow_inf_nan=False)
    deadline: float = Field(ge=0, allow_inf_nan=False)


class Step(Envelope):
    kind: Literal["step", "grant"]
    sequence: int = Field(ge=1, le=13)
    phase: Literal["dns", "tls"]


class Result(Envelope):
    kind: Literal["result"] = "result"
    result: DiagnosticResult


FRAME = TypeAdapter(Annotated[Start | Step | Result, Field(discriminator="kind")])


def unique_object(pairs):
    value = dict(pairs)
    if len(value) != len(pairs):
        raise ProtocolError("duplicate key")
    return value


def reject_constant(_value):
    raise ProtocolError("invalid JSON constant")


def read_frame(stream: BinaryIO, maximum: int) -> Start | Step | Result | None:
    header = read_bytes(stream, 4, eof_allowed=True)
    if not header:
        return None
    size = int.from_bytes(header)
    if not 1 <= size <= min(maximum, REPLY_BYTES):
        raise ProtocolError("invalid frame length")
    try:
        wire = read_bytes(stream, size)
        text = wire.decode("utf-8")
        decoded = json.loads(
            text, object_pairs_hook=unique_object, parse_constant=reject_constant
        )
        if size > CONTROL_BYTES and (
            not isinstance(decoded, dict) or decoded.get("kind") != "result"
        ):
            raise ProtocolError("control frame exceeds byte budget")
        model = FRAME.validate_json(wire, strict=True)
        if "version" not in model.model_fields_set:
            raise ProtocolError("missing protocol version")
        return model
    except (ValueError, RecursionError, ValidationError):
        raise ProtocolError("invalid frame") from None


def read_bytes(stream: BinaryIO, size: int, *, eof_allowed: bool = False) -> bytes:
    data = bytearray()
    while len(data) != size:
        piece = stream.read(size - len(data))
        if not piece:
            if not data and eof_allowed:
                return b""
            raise ProtocolError("partial frame")
        data.extend(piece)
    return bytes(data)


def write_frame(stream: BinaryIO, item: Envelope, maximum: int) -> None:
    # The public request distinguishes an omitted record type from an explicit null.
    exclude = None
    if isinstance(item, Start) and "record_type" not in item.request.model_fields_set:
        exclude = {"request": {"record_type"}}
    wire = item.model_dump_json(exclude=exclude).encode("utf-8")
    envelope_limit = REPLY_BYTES if isinstance(item, Result) else CONTROL_BYTES
    if len(wire) > min(maximum, envelope_limit):
        raise ProtocolError("frame exceeds byte budget")
    remaining = memoryview(len(wire).to_bytes(4) + wire)
    while remaining:
        count = stream.write(remaining)
        if not count:
            raise ProtocolError("partial write")
        remaining = remaining[count:]
    stream.flush()
