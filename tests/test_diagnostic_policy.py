import json
import socket
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock
from uuid import UUID

import pytest
from pydantic import ValidationError

from supportiq import diagnostic_policy as policy
from supportiq.schemas.diagnostics import (
    DiagnosticRequest,
    DiagnosticResult,
    canonical_hostname,
)

FIXTURE = json.loads(
    (Path(__file__).parent / "fixtures/diagnostics/policy-v1.json").read_bytes()
)
CONFIG = FIXTURE["policy"]
OWNER = policy.OwnerBinding(
    UUID(int=1), revision=1, expires_at=20.0, target_ids=frozenset({"edge-test"})
)
REQUEST = {"schema_version": 1, "target_id": "edge-test", "operation": "tls_check"}
TIMESTAMP = "2026-12-09T11:00:00Z"


def request(**updates):
    return DiagnosticRequest.model_validate({**REQUEST, **updates})


def config(**updates):
    return policy.DiagnosticPolicy.model_validate_json(
        json.dumps({**CONFIG, **updates})
    )


@pytest.mark.parametrize(
    "name",
    [
        "localhost",
        "host",
        "edge.local",
        "edge.home.arpa",
        "X.Example.COM.",
        "edge.test",
        "edge.internal",
        "edge.onion",
        "1.2.3.4",
        "0x7f.0.0.0x1",
        "https://edge.foo.net",
        "edge.foo.net:443",
        "edge.foo.net/path",
        "u@edge.foo.net",
        "edge.foo.net..",
        "edge..net",
        "edge-.foo.net",
        "edge_1.foo.net",
        "edge.foo.net\n",
        "éc.example.net",
        "x" * 64 + ".net",
        ".".join(["a" * 63] * 5),
    ],
)
def test_rejects_ambiguous_and_special_use_hostnames(name):
    with pytest.raises(ValueError, match="unambiguous public DNS name"):
        canonical_hostname(name)
    assert (
        canonical_hostname("EdGe.SupportIQ-Fixture.net")
        == "edge.supportiq-fixture.net."
    )


@pytest.mark.parametrize("value", FIXTURE["allowed_addresses"])
def test_public_native_destinations(value):
    assert str(policy.public_address(value)) == value


@pytest.mark.parametrize("value", FIXTURE["denied_addresses"] + ["0177.0.0.1", "127.1"])
def test_rejects_special_and_noncanonical_destinations(value):
    with pytest.raises(ValueError):
        policy.public_address(value)


@pytest.mark.parametrize(
    "update",
    [
        {"targets": [CONFIG["targets"][0]] * 2},
        {"resolver_address": None},
        {"targets": []},
        {"resolver_address": "127.0.0.1"},
        {"resolver_address": "2606:4700:0:0:0:0:0:1111"},
    ],
)
def test_operator_catalog_rejects_incomplete_or_ambiguous_configuration(update):
    with pytest.raises(ValidationError):
        config(**update)


@pytest.mark.parametrize(
    "update",
    [
        {"operations": ["dns_lookup"] * 2},
        {"operations": ["https_check"]},
        {"aliases": ["edge.supportiq-fixture.net"]},
        {"aliases": ["alias.supportiq-fixture.net", "Alias.SupportIQ-Fixture.net."]},
    ],
)
def test_catalog_target_rejects_duplicates_and_unreleased_operations(update):
    with pytest.raises(ValidationError):
        config(targets=[{**CONFIG["targets"][0], **update}])


@pytest.mark.parametrize(
    ("initial", "current", "now", "cancelled", "changes", "policy_changes", "expected"),
    [
        (None, OWNER, 1, False, {}, {}, "denied"),
        (OWNER, None, 1, False, {}, {}, "denied"),
        (OWNER, replace(OWNER, session_id=UUID(int=2)), 1, False, {}, {}, "denied"),
        (OWNER, replace(OWNER, revision=2), 1, False, {}, {}, "denied"),
        (OWNER, OWNER, 20, False, {}, {}, "denied"),
        (OWNER, replace(OWNER, expires_at=2), 2, False, {}, {}, "denied"),
        (OWNER, replace(OWNER, expires_at=float("nan")), 1, False, {}, {}, "denied"),
        (OWNER, OWNER, float("inf"), False, {}, {}, "denied"),
        (OWNER, OWNER, -1, False, {}, {}, "denied"),
        (OWNER, OWNER, 1, True, {}, {}, "cancelled"),
        (OWNER, OWNER, 1, False, {"target_id": "other"}, {}, "denied"),
        (OWNER, replace(OWNER, target_ids=frozenset()), 1, False, {}, {}, "denied"),
        (OWNER, OWNER, 1, False, {"operation": "https_check"}, {}, "denied"),
        (OWNER, OWNER, 1, False, {}, {"live_enabled": False}, "disabled"),
    ],
)
def test_denial_precedes_even_a_fixture_resolver_or_connector(
    monkeypatch,
    initial,
    current,
    now,
    cancelled,
    changes,
    policy_changes,
    expected,
):
    resolve = Mock(side_effect=AssertionError("attempted DNS"))
    connect = Mock(side_effect=AssertionError("attempted socket"))
    monkeypatch.setattr(socket, "getaddrinfo", resolve)
    monkeypatch.setattr(socket, "create_connection", connect)

    # This fixture represents the future adapter call boundary. The policy is pure.
    decision = policy.authorize(
        config(**policy_changes),
        request(**changes),
        initial,
        current,
        now=now,
        cancelled=cancelled,
    )
    if isinstance(decision, policy.AuthorizedCheck):
        resolve(decision.target.hostname)
        connect(("8.8.4.4", 443))
    assert decision == expected
    resolve.assert_not_called()
    connect.assert_not_called()


def test_authorized_plan_pins_host_and_result_delivery_rechecks_session():
    decision = policy.authorize(config(), request(), OWNER, OWNER, now=1)
    assert isinstance(decision, policy.AuthorizedCheck)
    assert decision.target.hostname == "edge.supportiq-fixture.net."
    assert policy.may_deliver(decision, OWNER, now=5.999, deadline=6, cancelled=False)
    cases = [
        (OWNER, 6, 6, False),
        (OWNER, 2, 6, True),
        (None, 2, 6, False),
        (replace(OWNER, revision=2), 2, 6, False),
        (replace(OWNER, target_ids=frozenset()), 2, 6, False),
        (OWNER, 20, 25, False),
        (OWNER, 2, float("inf"), False),
    ]
    for current, now, deadline, cancelled in cases:
        assert not policy.may_deliver(
            decision, current, now=now, deadline=deadline, cancelled=cancelled
        )


def test_address_snapshot_is_stable_and_mixed_answers_fail_before_connect():
    v4 = ("93.184.216.34", "8.8.4.4", "93.184.216.34")
    v6 = ("2606:4700::1111",)
    addresses = policy.validated_addresses(v4, v6)
    assert tuple(map(str, addresses)) == tuple(FIXTURE["allowed_addresses"])
    assert policy.validated_addresses(v4[::-1], v6) == addresses
    connect = Mock()
    with pytest.raises(ValueError, match="public destination policy"):
        connect(policy.validated_addresses(v4, (*v6, "::ffff:127.0.0.1"))[0])
    connect.assert_not_called()
    with pytest.raises(ValueError, match="record family"):
        policy.validated_addresses(v6, v4)
    for answers in ((), v4 * 6):
        with pytest.raises(ValueError, match="count"):
            policy.validated_addresses(answers, ())


def test_cname_chain_is_absolute_bounded_and_explicitly_authorized():
    target = config().targets[0]
    assert policy.validate_cname_chain(target, ()) == target.hostname
    alias = "alias.supportiq-fixture.net."
    hop = (target.hostname[:-1], alias.upper())
    assert policy.validate_cname_chain(target, (hop,)) == alias
    with pytest.raises(ValueError, match="hop limit"):
        policy.validate_cname_chain(target, (hop,) * 5)
    for bad in (((alias, target.hostname),), (hop, (alias, target.hostname))):
        with pytest.raises(ValueError, match="discontinuous or looping"):
            policy.validate_cname_chain(target, bad)
    with pytest.raises(ValueError, match="alias policy"):
        policy.validate_cname_chain(
            target, ((target.hostname, "other.supportiq-fixture.net"),)
        )


@pytest.mark.parametrize(
    "update",
    [
        {"schema_version": 2},
        {"schema_version": True},
        {"target_id": "edge.foo.net"},
        {"hostname": "edge.foo.net"},
        {"port": 443},
        {"url": "https://edge.foo.net"},
        {"fixture_mode": True},
        {"resolver": "8.8.4.4"},
        {"operation": "shell"},
        {"operation": "dns_lookup"},
        {"operation": "dns_lookup", "record_type": "ANY"},
        {"record_type": None},
        {"record_type": "A"},
    ],
)
def test_request_contract_rejects_unversioned_or_unapproved_inputs(update):
    with pytest.raises(ValidationError):
        request(**update)


def result(**updates):
    body = {
        **REQUEST,
        "measured_at_utc": TIMESTAMP,
        "duration_ms": 100,
        "code": "observed",
        "observation": {
            "operation": "tls_check",
            "protocol": "TLSv1.3",
            "certificate_not_after_utc": TIMESTAMP,
        },
        **updates,
    }
    return DiagnosticResult.model_validate_json(json.dumps(body))


@pytest.mark.parametrize(
    "update",
    [
        {"citation": "chunk-1"},
        {"duration_ms": True},
        {"duration_ms": 5001},
        {"measured_at_utc": "2026-12-09T14:00:00+03:00"},
        {"observation": None},
        {"code": "timeout"},
        {"operation": "dns_lookup"},
        {
            "operation": "dns_lookup",
            "code": "certificate_unverified",
            "observation": None,
        },
        {
            "observation": {
                "operation": "tls_check",
                "protocol": "TLSv1.1",
                "certificate_not_after_utc": TIMESTAMP,
            }
        },
        {
            "observation": {
                "operation": "tls_check",
                "protocol": "TLSv1.3",
                "certificate_not_after_utc": "2026-12-09T14:00:00+03:00",
            }
        },
    ],
)
def test_rejects_inconsistent_results_and_extra_payloads(update):
    with pytest.raises(ValidationError):
        result(**update)


def dns_result(record_type, values):
    return result(
        operation="dns_lookup",
        observation={
            "operation": "dns_lookup",
            "record_type": record_type,
            "records": [{"value": value, "ttl_seconds": 60} for value in values],
        },
    )


@pytest.mark.parametrize(
    ("record_type", "values"),
    [
        ("A", ["::1"]),
        ("A", ["8.8.4.4", "8.8.4.4"]),
        ("A", ["93.184.216.34", "8.8.4.4"]),
        ("AAAA", ["2606:4700:0:0:0:0:0:1111"]),
        ("AAAA", ["fe80::1%1"]),
        ("CNAME", ["ALIAS.SupportIQ-fixture.net."]),
        ("CNAME", ["a.supportiq-fixture.net.", "b.supportiq-fixture.net."]),
    ],
)
def test_dns_results_require_canonical_single_family_records(record_type, values):
    with pytest.raises(ValidationError):
        dns_result(record_type, values)


def test_byte_bounded_deterministic_results_bind_to_the_original_request(monkeypatch):
    tls = result()
    payload = policy.encode_result(request(), tls)
    assert payload == policy.encode_result(request(), result())
    assert DiagnosticResult.model_validate_json(payload) == tls
    assert (
        json.loads(
            policy.encode_result(request(), result(code="timeout", observation=None))
        )["code"]
        == "timeout"
    )
    dns = dns_result("AAAA", ["2606:4700::1111"])
    with pytest.raises(ValueError, match="does not match"):
        policy.encode_result(request(operation="dns_lookup", record_type="A"), dns)
    with pytest.raises(ValueError, match="does not match"):
        policy.encode_result(request(target_id="other"), tls)
    allowed = request(operation="dns_lookup", record_type="AAAA")
    assert policy.encode_result(allowed, dns) == policy.encode_result(allowed, dns)
    monkeypatch.setattr(policy, "RESULT_LIMIT_BYTES", len(payload) - 1)
    with pytest.raises(ValueError, match="byte budget"):
        policy.encode_result(request(), tls)
