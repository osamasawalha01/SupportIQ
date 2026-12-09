"""Deterministic Phase 6 diagnostic decisions. No network or transport imports."""

from dataclasses import dataclass
from ipaddress import IPv4Address, IPv6Address, ip_address, ip_network
from math import isfinite
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import (
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from supportiq.schemas._common import VersionedRecord
from supportiq.schemas.diagnostics import (
    MAX_CNAME_HOPS,
    MAX_RECORDS,
    RESULT_LIMIT_BYTES,
    DiagnosticRequest,
    DiagnosticResult,
    DnsObservation,
    TargetId,
    canonical_hostname,
)

# Conservative snapshot of IANA special-purpose blocks, plus multicast.
_IPV4_BLOCKED = tuple(
    map(
        ip_network,
        (
            "0.0.0.0/8",
            "10.0.0.0/8",
            "100.64.0.0/10",
            "127.0.0.0/8",
            "169.254.0.0/16",
            "172.16.0.0/12",
            "192.0.0.0/24",
            "192.0.2.0/24",
            "192.31.196.0/24",
            "192.52.193.0/24",
            "192.88.99.0/24",
            "192.168.0.0/16",
            "192.175.48.0/24",
            "198.18.0.0/15",
            "198.51.100.0/24",
            "203.0.113.0/24",
            "224.0.0.0/4",
            "240.0.0.0/4",
        ),
    )
)
_IPV6_PUBLIC_ENVELOPE = ip_network("2000::/3")
_IPV6_BLOCKED = tuple(
    map(
        ip_network,
        (
            "2001::/23",
            "2001:db8::/32",
            "2002::/16",
            "2620:4f:8000::/48",
            "3fff::/20",
        ),
    )
)

type Address = IPv4Address | IPv6Address
type EnabledOperation = Literal["dns_lookup", "tls_check"]
type Denial = Literal["denied", "disabled", "cancelled"]
type HostnameText = Annotated[str, StringConstraints(max_length=254)]
type AddressText = Annotated[str, StringConstraints(max_length=45)]
MAX_DNS_QUERIES = 12
MAX_DNS_REPLY_BYTES = 8192


class DiagnosticTarget(VersionedRecord):
    """Operator-owned configuration, never a tool argument."""

    model_config = ConfigDict(strict=True)

    target_id: TargetId
    hostname: HostnameText
    operations: tuple[EnabledOperation, ...] = Field(min_length=1, max_length=2)
    aliases: tuple[HostnameText, ...] = Field(default=(), max_length=MAX_CNAME_HOPS)

    @field_validator("hostname")
    @classmethod
    def normalize_hostname(cls, value: str) -> str:
        return canonical_hostname(value)

    @model_validator(mode="after")
    def unique_operations(self) -> Self:
        if len(set(self.operations)) != len(self.operations):
            raise ValueError("duplicate target operation")
        if self.hostname in self.aliases or len(set(self.aliases)) != len(self.aliases):
            raise ValueError("duplicate target hostname or alias")
        return self

    @field_validator("aliases")
    @classmethod
    def normalize_aliases(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        return tuple(canonical_hostname(value) for value in values)


class DiagnosticPolicy(VersionedRecord):
    model_config = ConfigDict(strict=True)

    live_enabled: bool = False
    resolver_address: AddressText | None = None
    targets: tuple[DiagnosticTarget, ...] = Field(max_length=32)

    @model_validator(mode="after")
    def unique_target_ids(self) -> Self:
        if len({entry.target_id for entry in self.targets}) != len(self.targets):
            raise ValueError("duplicate diagnostic target identifier")
        if self.live_enabled and (self.resolver_address is None or not self.targets):
            raise ValueError(
                "live diagnostics requires one resolver and approved targets"
            )
        if (
            self.resolver_address is not None
            and str(public_address(self.resolver_address)) != self.resolver_address
        ):
            raise ValueError("resolver address must be canonical")
        return self


@dataclass(frozen=True)
class OwnerBinding:
    """Trusted server state. Never accept this record from an API or MCP caller."""

    session_id: UUID
    revision: int
    expires_at: float
    target_ids: frozenset[str]


def active_binding(initial: OwnerBinding, current: OwnerBinding, now: float) -> bool:
    return (
        current.session_id == initial.session_id
        and current.revision == initial.revision
        and all(map(isfinite, (now, initial.expires_at, current.expires_at)))
        and 0 <= now < min(initial.expires_at, current.expires_at)
    )


@dataclass(frozen=True)
class AuthorizedCheck:
    request: DiagnosticRequest
    target: DiagnosticTarget
    binding: OwnerBinding


def authorize(
    policy: DiagnosticPolicy,
    request: DiagnosticRequest,
    initial: OwnerBinding | None,
    current: OwnerBinding | None,
    *,
    now: float,
    cancelled: bool = False,
) -> AuthorizedCheck | Denial:
    if initial is None or current is None or not active_binding(initial, current, now):
        return "denied"
    if cancelled:
        return "cancelled"
    target = next(
        (item for item in policy.targets if item.target_id == request.target_id), None
    )
    if (
        target is None
        or target.target_id not in initial.target_ids & current.target_ids
        or request.operation not in target.operations
    ):
        return "denied"
    if not policy.live_enabled:
        return "disabled"
    return AuthorizedCheck(request=request, target=target, binding=initial)


def may_deliver(
    check: AuthorizedCheck,
    current: OwnerBinding | None,
    *,
    now: float,
    deadline: float,
    cancelled: bool,
) -> bool:
    return (
        not cancelled
        and isfinite(deadline)
        and now < deadline
        and current is not None
        and active_binding(check.binding, current, now)
        and check.target.target_id in current.target_ids
    )


def public_address(value: str) -> Address:
    address = ip_address(value)
    if isinstance(address, IPv4Address):
        permitted = not any(address in block for block in _IPV4_BLOCKED)
    else:
        permitted = (
            address.scope_id is None
            and address in _IPV6_PUBLIC_ENVELOPE
            and not any(address in block for block in _IPV6_BLOCKED)
        )
    if not permitted:
        raise ValueError("address is outside the public destination policy")
    return address


def validate_cname_chain(
    target: DiagnosticTarget, hops: tuple[tuple[str, str], ...]
) -> str:
    expected = target.hostname
    seen = {expected}
    if len(hops) > MAX_CNAME_HOPS:
        raise ValueError("CNAME hop limit exceeded")
    for owner, alias in hops:
        canonical = canonical_hostname(alias)
        if canonical_hostname(owner) != expected or canonical in seen:
            raise ValueError("CNAME chain is discontinuous or looping")
        if canonical not in target.aliases:
            raise ValueError("CNAME destination is outside the target alias policy")
        seen.add(canonical)
        expected = canonical
    return expected


def validated_addresses(
    ipv4: tuple[str, ...],
    ipv6: tuple[str, ...],
) -> tuple[Address, ...]:
    """Validate the whole terminal A and AAAA snapshot before selecting any peer."""
    count = len(ipv4) + len(ipv6)
    if not 1 <= count <= MAX_RECORDS:
        raise ValueError("address answer count is outside policy")
    addresses = set()
    for family, answers in ((4, ipv4), (6, ipv6)):
        for value in answers:
            address = public_address(value)
            if address.version != family:
                raise ValueError("answer address does not match its record family")
            addresses.add(address)
    return tuple(sorted(addresses, key=lambda address: (address.version, int(address))))


def encode_result(request: DiagnosticRequest, result: DiagnosticResult) -> bytes:
    if (
        result.target_id != request.target_id
        or result.operation != request.operation
        or (
            isinstance(result.observation, DnsObservation)
            and result.observation.record_type != request.record_type
        )
    ):
        raise ValueError(
            "diagnostic result does not match the requested operation and target"
        )
    payload = result.model_dump_json(exclude_none=True).encode("utf-8")
    if len(payload) > RESULT_LIMIT_BYTES:
        raise ValueError("diagnostic result exceeds its byte budget")
    return payload
