"""Offline integrity and contract checks for the frozen Stage 4.4 fixtures."""

import hashlib
from collections import Counter, defaultdict
from datetime import UTC, datetime, timedelta
from itertools import combinations
from pathlib import Path

import pytest
from pydantic import ValidationError

from supportiq.schemas.knowledge_gap import (
    DashboardAggregate,
    IncidentMergeSuggestion,
    ObservationSignal,
    ReviewBucket,
    ReviewDecision,
    ReviewWindow,
)
from supportiq.schemas.knowledge_gap_evaluation import (
    EvaluationFreeze,
    FixtureReferences,
    FixtureSignals,
)

FIXTURES = Path(__file__).parent / "fixtures" / "stage44"
EVALUATION = FIXTURES / "evaluation-only"
NOW = datetime(2026, 11, 30, tzinfo=UTC)


@pytest.fixture(scope="module")
def fixtures():
    signals = (FIXTURES / "signals.json").read_bytes()
    references = (EVALUATION / "reference-labels.json").read_bytes()
    manifest = EvaluationFreeze.model_validate_json(
        (EVALUATION / "freeze.json").read_bytes()
    )
    assert hashlib.sha256(signals).hexdigest() == manifest.signals_sha256
    assert hashlib.sha256(references).hexdigest() == manifest.references_sha256
    return (
        FixtureSignals.model_validate_json(signals).observations,
        FixtureReferences.model_validate_json(references).labels,
        manifest,
    )


def test_frozen_dataset_and_family_split(fixtures):
    signals, labels, manifest = fixtures
    by_id = {s.observation.observation_id: s for s in signals}
    assert len(by_id) == len({s.observation_scope for s in signals}) == 120
    assert len({label.observation_id for label in labels}) == 120
    assert by_id.keys() == {label.observation_id for label in labels}
    assert Counter((label.split, label.stratum) for label in labels) == {
        ("development", "incident_variant"): 16,
        ("development", "hard_negative"): 16,
        ("development", "abstention_control"): 8,
        ("acceptance", "incident_variant"): 32,
        ("acceptance", "hard_negative"): 32,
        ("acceptance", "abstention_control"): 16,
    }
    families = {
        entry.family_id: (entry.split, entry.stratum) for entry in manifest.family_split
    }
    assert len(families) == len(manifest.family_split) == 30
    assert set(families) == {label.family_id for label in labels}
    for name, (split, stratum) in families.items():
        if stratum == "incident_variant":
            assert families[f"{name}-confounders"] == (split, "hard_negative")
    variants = defaultdict(set)
    incidents = defaultdict(list)
    for label in labels:
        assert families[label.family_id] == (label.split, label.stratum)
        assert label.provenance == "ai_assisted_pending_human_review"
        assert label.merge_eligible == (label.incident_id is not None)
        assert label.merge_eligible == (label.stratum == "incident_variant")
        assert (label.formulation_text is not None) == label.merge_eligible
        if label.formulation_text is not None:
            has_arabic = any(
                "\u0600" <= char <= "\u06ff" for char in label.formulation_text
            )
            assert has_arabic == (label.formulation != "en")
        variants[label.family_id].add(label.formulation)
        assert (
            by_id[label.observation_id].observation.language
            == {
                "en": "en",
                "msa": "ar",
                "jordanian_arabic": "ar",
                "mixed": "mixed",
            }[label.formulation]
        )
        if label.merge_eligible:
            incidents[label.incident_id].append(label)
    assert all(
        v == {"en", "msa", "jordanian_arabic", "mixed"} for v in variants.values()
    )
    assert len(incidents) == 12
    reference_pairs = Counter()
    for rows in incidents.values():
        assert len(rows) == 4 and len({r.split for r in rows}) == 1
        for first, second in combinations(rows, 2):
            left, right = by_id[first.observation_id], by_id[second.observation_id]
            assert left.review_domain_id == right.review_domain_id
            assert left.observation.release_id == right.observation.release_id
            assert left.observation.profile_sha256 == right.observation.profile_sha256
            reference_pairs[first.split] += 1
    assert reference_pairs == {"development": 24, "acceptance": 48}


@pytest.fixture
def anchored(fixtures):
    return next(s for s in fixtures[0] if s.selected_section is not None)


@pytest.mark.parametrize(
    "change",
    [
        {"feedback": None},
        {"feedback_at": None},
        {"feedback_at": datetime(2026, 1, 1, tzinfo=UTC)},
        {"description": "evaluation-only"},
        {"query": "raw user query"},
    ],
)
def test_runtime_signal_rejects_unscoped_or_private_fields(anchored, change):
    with pytest.raises(ValidationError):
        ObservationSignal.model_validate(anchored.model_dump() | change)


@pytest.mark.parametrize("field", ["observation_id", "citation", "empty_citation"])
def test_runtime_signal_requires_selected_citation_ownership(anchored, field):
    feedback = anchored.feedback.model_dump()
    if field == "observation_id":
        feedback[field] = anchored.observation_scope
    elif field == "citation":
        feedback[field] = "outside-citation"
    else:
        feedback["citation"] = None
    with pytest.raises(ValidationError):
        ObservationSignal.model_validate(anchored.model_dump() | {"feedback": feedback})


def window(anchored):
    return ReviewWindow(
        schema_version=1,
        review_domain_id=anchored.review_domain_id,
        start_inclusive=NOW - timedelta(days=7),
        end_exclusive=NOW,
    )


def test_bucket_and_merge_are_separate_contracts(anchored):
    period = window(anchored)
    with pytest.raises(ValidationError, match="positive duration"):
        ReviewWindow.model_validate(period.model_dump() | {"start_inclusive": NOW})
    pool = ReviewBucket(
        schema_version=1,
        window=period,
        rule_version="v1",
        release_id=anchored.observation.release_id,
        profile_sha256=anchored.observation.profile_sha256,
        kind="shared_source",
        section=anchored.selected_section,
        feedback_code="missing_detail",
        observation_count=2,
    )
    with pytest.raises(ValidationError, match="bucket key"):
        ReviewBucket.model_validate(pool.model_dump() | {"kind": "no_evidence"})
    suggestion = IncidentMergeSuggestion(
        schema_version=1,
        review_domain_id=anchored.review_domain_id,
        release_id=pool.release_id,
        profile_sha256=pool.profile_sha256,
        rule_version=pool.rule_version,
        observation_ids=tuple(
            sorted((anchored.observation_scope, anchored.observation.observation_id))
        ),
        matched_section=anchored.selected_section,
    )
    with pytest.raises(ValidationError, match="ascending order"):
        IncidentMergeSuggestion.model_validate(
            suggestion.model_dump()
            | {
                "observation_ids": (suggestion.observation_ids[0],) * 2,
            }
        )


def test_review_decisions_require_controlled_disposition_and_expiry(anchored):
    value = dict(
        schema_version=1,
        review_domain_id=anchored.review_domain_id,
        review_id=anchored.observation.observation_id,
        actor_id=anchored.observation_scope,
        revision=1,
        lifecycle="confirmed",
        disposition="corpus_gap",
        severity="medium",
        decided_at=NOW,
        expires_at=NOW + timedelta(days=1),
        public_reproduction_id="public-case-1",
        corpus_check="pinned_sources_checked",
    )
    ReviewDecision(**value)
    for changes in (
        {"expires_at": NOW},
        {"disposition": None},
        {"public_reproduction_id": None},
        {"corpus_check": "not_checked"},
        {"notes": "unrestricted text"},
    ):
        with pytest.raises(ValidationError):
            ReviewDecision(**(value | changes))


def test_dashboard_aggregate_suppression_and_detached_dimensions(anchored):
    value = dict(
        schema_version=1,
        window=window(anchored),
        metric="detached_feedback",
        feedback_code="missing_detail",
        denominator_unit="feedback_records",
        disclosure="visible",
        numerator=3,
        denominator=10,
        expires_at=NOW + timedelta(days=1),
    )
    DashboardAggregate(**value)
    DashboardAggregate(
        **(value | {"disclosure": "suppressed", "numerator": None, "denominator": None})
    )
    for changes in (
        {"disclosure": "suppressed"},
        {"numerator": 2},
        {"denominator": 2},
        {"numerator": None},
        {"denominator": None},
        {"language": "mixed"},
    ):
        with pytest.raises(ValidationError):
            DashboardAggregate(**(value | changes))
