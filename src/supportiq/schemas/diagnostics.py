"""Version-one diagnostic request and observation contracts."""

import re
from datetime import UTC
from ipaddress import IPv4Address, IPv6Address
from typing import Annotated, Literal, Self

from pydantic import (
    AwareDatetime,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from supportiq.schemas._common import Contract, VersionedRecord

DEADLINE_SECONDS = 5
RESULT_LIMIT_BYTES = 32 * 1024
MEMORY_LIMIT_MIB = 192
MAX_RECORDS = 16
MAX_CNAME_HOPS = 4
_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
_SPECIAL_DOMAIN_SUFFIXES = {
    "alt",
    "arpa",
    "example",
    "example.com",
    "example.net",
    "example.org",
    "internal",
    "invalid",
    "local",
    "localhost",
    "onion",
    "test",
}


def canonical_hostname(value: str) -> str:
    """Return an absolute ASCII hostname for operator configuration and DNS data."""
    host = value.removesuffix(".").lower()
    labels = host.split(".")
    if (
        not value.isascii()
        or len(host) > 253
        or len(labels) < 2
        or not all(_LABEL.fullmatch(label) for label in labels)
        or not labels[-1][0].isalpha()
        or any(
            ".".join(labels[index:]) in _SPECIAL_DOMAIN_SUFFIXES
            for index in range(len(labels))
        )
    ):
        raise ValueError("hostname must be an unambiguous public DNS name")
    return f"{host}."


type TargetId = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_-]{0,31}$")]
type Operation = Literal["dns_lookup", "tls_check", "https_check"]
type RecordType = Literal["A", "AAAA", "CNAME"]
type ResultCode = Literal[
    "observed",
    "denied",
    "disabled",
    "busy",
    "cancelled",
    "timeout",
    "no_record",
    "name_not_found",
    "resolver_error",
    "destination_blocked",
    "certificate_unverified",
    "connection_error",
    "protocol_error",
]


class DiagnosticRequest(VersionedRecord):
    model_config = ConfigDict(strict=True)

    target_id: TargetId
    operation: Operation
    record_type: RecordType | None = None

    @model_validator(mode="after")
    def matches_operation(self) -> Self:
        if self.operation == "dns_lookup":
            if self.record_type is None:
                raise ValueError("DNS lookup requires a record type")
        elif "record_type" in self.model_fields_set:
            raise ValueError("record_type is exclusive to DNS lookup")
        return self


class DnsRecord(Contract):
    model_config = ConfigDict(strict=True)

    value: Annotated[str, StringConstraints(min_length=1, max_length=254)]
    ttl_seconds: int | None = Field(ge=0, le=2**31 - 1)


class DnsObservation(Contract):
    model_config = ConfigDict(strict=True)

    operation: Literal["dns_lookup"]
    record_type: RecordType
    records: tuple[DnsRecord, ...] = Field(min_length=1, max_length=MAX_RECORDS)

    @model_validator(mode="after")
    def validate_records(self) -> Self:
        address_type = {"A": IPv4Address, "AAAA": IPv6Address}.get(self.record_type)
        if address_type is None and len(self.records) != 1:
            raise ValueError("CNAME observation requires one direct alias")
        values = []
        for record in self.records:
            canonical = (
                canonical_hostname(record.value)
                if address_type is None
                else str(address_type(record.value))
            )
            if record.value != canonical or "%" in record.value:
                raise ValueError("DNS record value must be canonical and unscoped")
            values.append(canonical)
        if values != sorted(set(values)):
            raise ValueError("DNS record values must be sorted and unique")
        return self


class TlsObservation(Contract):
    model_config = ConfigDict(strict=True)

    operation: Literal["tls_check"]
    protocol: Literal["TLSv1.2", "TLSv1.3"]
    certificate_not_after_utc: AwareDatetime

    @field_validator("certificate_not_after_utc")
    @classmethod
    def require_utc(cls, value: AwareDatetime) -> AwareDatetime:
        if value.utcoffset() != UTC.utcoffset(None):
            raise ValueError("certificate timestamp must be UTC")
        return value


class HttpsObservation(Contract):
    model_config = ConfigDict(strict=True)

    operation: Literal["https_check"]
    status: int = Field(ge=200, le=599)


type Observation = Annotated[
    DnsObservation | TlsObservation | HttpsObservation,
    Field(discriminator="operation"),
]

_OPERATION_ERRORS = {
    "certificate_unverified": {"tls_check", "https_check"},
}


class DiagnosticResult(VersionedRecord):
    model_config = ConfigDict(strict=True)

    target_id: TargetId
    operation: Operation
    code: ResultCode
    measured_at_utc: AwareDatetime
    duration_ms: int = Field(ge=0, le=DEADLINE_SECONDS * 1000)
    observation: Observation | None = None

    @model_validator(mode="after")
    def matches_result(self) -> Self:
        if self.measured_at_utc.utcoffset() != UTC.utcoffset(None):
            raise ValueError("measurement timestamp must be UTC")
        if (self.code == "observed") != (self.observation is not None):
            raise ValueError("only observed results carry an observation")
        if (
            self.observation is not None
            and self.observation.operation != self.operation
        ):
            raise ValueError("observation does not match the operation")
        if (
            self.code in _OPERATION_ERRORS
            and self.operation not in _OPERATION_ERRORS[self.code]
        ):
            raise ValueError("outcome does not match the operation")
        return self
