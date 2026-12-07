from datetime import UTC, datetime, timedelta
from pathlib import Path
from random import Random
from uuid import UUID

import pytest

from supportiq.knowledge_gap import incident_suggestions, review_buckets
from supportiq.schemas.knowledge_gap import OwnerReviewContext, ReviewWindow
from supportiq.schemas.knowledge_gap_evaluation import FixtureSignals


@pytest.fixture
def data():
    path = Path(__file__).parent / "fixtures/stage44/signals.json"
    signals = FixtureSignals.model_validate_json(path.read_bytes()).observations
    first = next(
        s for s in signals if s.selected_section and s.feedback.code == "citation_issue"
    )
    owner = OwnerReviewContext(
        schema_version=1, owner_id=UUID(int=1), review_domain_id=first.review_domain_id
    )
    window = ReviewWindow(
        schema_version=1,
        review_domain_id=owner.review_domain_id,
        start_inclusive=datetime(2026, 10, 1, tzinfo=UTC),
        end_exclusive=datetime(2026, 11, 20, tzinfo=UTC),
    )
    return owner, window, first, signals


def second(signal, **changes):
    oid = UUID(int=2)
    return signal.model_copy(
        update={
            "observation": signal.observation.model_copy(
                update={"observation_id": oid}
            ),
            "observation_scope": UUID(int=3),
            "feedback": signal.feedback.model_copy(
                update={"observation_id": oid, "feedback_id": UUID(int=4)}
            ),
            **changes,
        }
    )


def test_snapshot_recomputation_is_stable_and_propagates_deletion(data):
    owner, window, first, signals = data
    expected = review_buckets(owner, window, signals)
    suggestions = incident_suggestions(owner, window, signals)
    shuffled = list(signals) + list(signals)
    Random(93).shuffle(shuffled)
    assert review_buckets(owner, window, shuffled) == expected
    assert incident_suggestions(owner, window, shuffled) == suggestions
    linked = second(first)
    assert review_buckets(owner, window, [first, linked])[0].observation_count == 2
    assert len(incident_suggestions(owner, window, [first, linked])[0]) == 1
    # The live snapshot excludes deleted observations. Unlinked or deleted feedback
    # cannot carry its old citation forward even when the observation remains.
    assert review_buckets(owner, window, [linked])[0].observation_count == 1
    unlinked = first.model_copy(
        update={"feedback": None, "feedback_at": None, "selected_section": None}
    )
    assert review_buckets(owner, window, [unlinked, linked])[0].observation_count == 1
    assert incident_suggestions(owner, window, [unlinked, linked]) == ((), {})


def test_authorization_release_profile_and_retention_boundaries(data):
    owner, window, first, _ = data
    foreign = second(first, review_domain_id=UUID(int=99))
    assert review_buckets(owner, window, [foreign]) == ()
    assert incident_suggestions(owner, window, [first, foreign]) == ((), {})
    with pytest.raises(PermissionError):
        review_buckets(
            owner, window.model_copy(update={"review_domain_id": UUID(int=99)}), [first]
        )
    for change in ({"release_id": "cf-" + "a" * 64}, {"profile_sha256": "b" * 64}):
        other = second(first)
        other = other.model_copy(
            update={"observation": other.observation.model_copy(update=change)}
        )
        assert len(review_buckets(owner, window, [first, other])) == 2
        assert incident_suggestions(owner, window, [first, other]) == ((), {})
    boundary = window.end_exclusive - timedelta(days=30)
    for observed in (
        boundary,
        window.end_exclusive,
        window.start_inclusive - timedelta(seconds=1),
    ):
        expired = first.model_copy(update={"observed_at": observed})
        assert review_buckets(owner, window, [expired]) == ()
    assert (
        review_buckets(
            owner,
            window,
            [first.model_copy(update={"feedback_at": window.end_exclusive})],
        )
        == ()
    )


def test_conflicting_identities_fail_closed(data):
    owner, window, first, _ = data
    with pytest.raises(ValueError, match="observation identity"):
        review_buckets(
            owner,
            window,
            [first, first.model_copy(update={"observation_scope": UUID(int=5)})],
        )
    other = second(first)
    other = other.model_copy(
        update={
            "feedback": other.feedback.model_copy(
                update={
                    "feedback_id": first.feedback.feedback_id,
                }
            )
        }
    )
    with pytest.raises(ValueError, match="feedback identity"):
        review_buckets(owner, window, [first, other])


def test_candidate_abstains_when_context_does_not_agree(data):
    owner, window, first, _ = data
    for change, expected in (
        (
            {
                "selected_section": first.selected_section.model_copy(
                    update={"section_id": "different"}
                )
            },
            "different_sections",
        ),
        (
            {
                "feedback": second(first).feedback.model_copy(
                    update={"code": "wrong_language"}
                )
            },
            "incompatible_feedback",
        ),
        (
            {
                "observation": second(first).observation.model_copy(
                    update={
                        "citations": (*first.observation.citations, "extra-context"),
                    }
                )
            },
            "different_delivered_context",
        ),
    ):
        proposals, skipped = incident_suggestions(
            owner, window, [first, second(first, **change)]
        )
        assert proposals == ()
        assert list(skipped.values()) == [expected]
