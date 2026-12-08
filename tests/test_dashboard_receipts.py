import json
from dataclasses import replace
from hashlib import sha256
from pathlib import Path

import pytest
from pydantic import ValidationError

from supportiq.data import dashboard_receipts as receipts
from supportiq.schemas.dashboard import (
    ArtifactUnavailable,
    DashboardReceiptViews,
    Fraction,
    OperationalCohort,
    OperationalMeasurement,
)

ROOT = Path(__file__).resolve().parents[1]


def test_checked_in_receipts_reproduce_display_values():
    views = receipts.read_dashboard_receipts(ROOT)
    retrieval = views.retrieval
    assert (retrieval.baseline_budget, retrieval.promoted_budget) == (2000, 3000)
    assert (retrieval.scenario_groups, retrieval.scenario_families) == (60, 48)
    assert {
        key: (row.baseline.numerator, row.promoted.numerator, row.promoted.denominator)
        for key, row in retrieval.coverage.items()
    } == {
        "overall": (93, 99, 120),
        "straightforward": (67, 69, 72),
        "multi_document": (26, 30, 48),
        "en": (24, 26, 30),
        "msa": (23, 24, 30),
        "ar_jo": (22, 24, 30),
        "ar_en_mixed": (24, 25, 30),
    }
    assert retrieval.promoted_evidence_availability == Fraction(
        numerator=240, denominator=240
    )
    assert (retrieval.paired_gains, retrieval.paired_losses) == (6, 0)
    assert (
        retrieval.baseline_latency.requests,
        retrieval.baseline_latency.warm_requests,
    ) == (
        30,
        29,
    )
    assert (
        retrieval.promoted_latency.requests,
        retrieval.promoted_latency.warm_requests,
    ) == (
        30,
        29,
    )
    assert retrieval.baseline_latency.warm_http_p95_ms == pytest.approx(111.162)
    assert retrieval.promoted_latency.warm_http_p95_ms == pytest.approx(158.8315)

    corpus = views.corpus
    assert corpus.verification == "manifest_only"
    assert corpus.release_id == retrieval.release_id
    assert (corpus.articles, corpus.chunks) == (152, 1243)
    assert corpus.restricted_articles == Fraction(numerator=9, denominator=152)
    assert corpus.restricted_chunks == Fraction(numerator=116, denominator=1243)

    grouping = views.grouping
    assert grouping.kind == "synthetic_evaluation"
    assert grouping.observations == 80
    assert grouping.automated_merge_status == "rejected"
    assert grouping.precision == Fraction(numerator=48, denominator=104)
    assert grouping.eligible_pair_recall == Fraction(numerator=48, denominator=48)
    assert grouping.false_merges == 56
    assert grouping.benchmark_rows == 10_000
    assert grouping.grouping_seconds == pytest.approx(0.0495575)
    assert grouping.additional_working_set_mib_upper_bound == pytest.approx(0.94921875)

    assert [
        (row.correctness.numerator, row.correctness.denominator, row.complete_arm)
        for row in views.local_generation.drafts + views.groq_generation.drafts
    ] == [(5, 16, True), (7, 16, True), (8, 16, True), (5, 9, False)]
    assert views.runtime_generation == "disabled"
    assert views.runtime_generation_metrics == "unavailable"
    assert views.independent_adjudication == "pending"
    assert views.held_out_evaluation == "deferred"
    assert DashboardReceiptViews.model_validate_json(views.model_dump_json()) == views
    assert (
        receipts.read_dashboard_receipts(ROOT).model_dump_json()
        == views.model_dump_json()
    )


@pytest.mark.parametrize(
    ("payload", "reason"),
    [
        (None, "missing"),
        (b"{", "malformed"),
        (b"\xff", "malformed"),
        (b"[]", "malformed"),
        (b"{}", "malformed"),
        (b'{"schema_version":true}', "malformed"),
        (b'{"schema_version":2}', "unsupported_version"),
        (b'{"schema_version":1}', "identity_mismatch"),
        (b" " * (256 * 1024 + 1), "malformed"),
    ],
)
def test_bad_corpus_manifest_fails_independently(tmp_path, payload, reason):
    for pin in (
        receipts._ACCEPTANCE,
        receipts._ALGORITHM_FREEZE,
        receipts._GROUPING_PERFORMANCE,
    ):
        path = tmp_path / pin.path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes((ROOT / pin.path).read_bytes())
    if payload is not None:
        path = tmp_path / receipts._MANIFEST.path
        path.parent.mkdir(parents=True)
        path.write_bytes(payload)
    views = receipts.read_dashboard_receipts(tmp_path)
    assert views.corpus == ArtifactUnavailable(reason=reason)
    assert views.grouping.false_merges == 56


def test_legacy_receipt_does_not_opt_in_to_a_different_version(tmp_path):
    path = tmp_path / receipts._GROQ_GENERATION.path
    path.parent.mkdir(parents=True)
    path.write_text('{"schema_version":null}', encoding="utf-8")
    assert receipts.read_dashboard_receipts(
        tmp_path
    ).groq_generation == ArtifactUnavailable(reason="unsupported_version")


def test_regular_file_gate_rejects_directory(tmp_path):
    (tmp_path / receipts._MANIFEST.path).mkdir(parents=True)
    assert receipts.read_dashboard_receipts(tmp_path).corpus == ArtifactUnavailable(
        reason="malformed"
    )


def test_conflicting_promotion_identity_fails_even_with_allowlisted_bytes(
    tmp_path, monkeypatch
):
    for pin in (
        receipts._RETRIEVAL,
        receipts._COMPARISON,
        receipts._BASELINE_PROFILE,
        receipts._PROMOTED_PROFILE,
    ):
        path = tmp_path / pin.path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes((ROOT / pin.path).read_bytes())
    pin = receipts._PROMOTED_PROFILE
    path = tmp_path / pin.path
    profile = json.loads(path.read_bytes())
    profile["estimated_token_budget"] = 2000
    payload = json.dumps(profile).encode()
    path.write_bytes(payload)
    monkeypatch.setattr(
        receipts, "_PROMOTED_PROFILE", replace(pin, sha256=sha256(payload).hexdigest())
    )
    assert receipts.read_dashboard_receipts(tmp_path).retrieval == ArtifactUnavailable(
        reason="identity_mismatch"
    )


def test_feedback_signal_and_no_evidence_outcome_have_separate_disclosure():
    cohort = OperationalCohort(schema_version=1, week_start_utc="2026-12-07")
    assert cohort.end_exclusive_utc.isoformat() == "2026-12-14"
    for invalid in ("2026-12-08", "9999-12-27"):
        with pytest.raises(ValidationError):
            OperationalCohort(schema_version=1, week_start_utc=invalid)
    outcome = {
        "schema_version": 1,
        "cohort": cohort,
        "metric": "no_eligible_evidence_rate",
        "state": "visible",
        "value": Fraction(numerator=3, denominator=6),
    }
    assert OperationalMeasurement(**outcome).value == outcome["value"]
    for overrides in (
        {"metric": "user_reported_missing_detail"},
        {"value": None},
        {"value": Fraction(numerator=2, denominator=10)},
        {"value": Fraction(numerator=7, denominator=9)},
        {"state": "suppressed"},
    ):
        with pytest.raises(ValidationError):
            OperationalMeasurement(**(outcome | overrides))
    for state in ("disabled", "suppressed", "unavailable"):
        assert (
            OperationalMeasurement(**(outcome | {"state": state, "value": None})).value
            is None
        )
    with pytest.raises(ValidationError):
        Fraction(numerator=2, denominator=1)
