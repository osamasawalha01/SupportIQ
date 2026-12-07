from uuid import UUID

import pytest
from pydantic import ValidationError

from supportiq.review import (
    ManualMerge,
    ReviewConflict,
    ReviewUpdate,
    validate_transition,
)


def test_manual_merge_requires_exact_affirmative_authorization():
    payload = dict(
        schema_version=1,
        surviving_case=UUID(int=1),
        absorbed_case=UUID(int=2),
        surviving_revision=1,
        absorbed_revision=1,
    )
    assert ManualMerge(**payload, authorized=True).authorized is True
    for value in (False, 1, "true", None):
        with pytest.raises(ValidationError, match="explicit owner authorization"):
            ManualMerge(**payload, authorized=value)
    with pytest.raises(ValidationError):
        ManualMerge(**payload)


@pytest.mark.parametrize(
    ("before", "after", "disposition"),
    [
        ("new", "investigating", None),
        ("investigating", "confirmed", "corpus_gap"),
        ("investigating", "dismissed", "ambiguous_request"),
        ("confirmed", "resolved", "corpus_gap"),
        ("dismissed", "reopened", None),
        ("resolved", "reopened", None),
        ("reopened", "investigating", None),
    ],
)
def test_review_lifecycle_accepts_only_documented_edges(before, after, disposition):
    validate_transition(
        before,
        ReviewUpdate(
            schema_version=1, lifecycle=after, disposition=disposition, severity="low"
        ),
    )


@pytest.mark.parametrize(
    ("before", "after", "disposition"),
    [
        ("new", "resolved", "corpus_gap"),
        ("investigating", "confirmed", None),
        ("investigating", "dismissed", "corpus_gap"),
    ],
)
def test_review_lifecycle_rejects_unsupported_edges_and_outcomes(
    before, after, disposition
):
    with pytest.raises(ReviewConflict):
        validate_transition(
            before,
            ReviewUpdate(
                schema_version=1,
                lifecycle=after,
                disposition=disposition,
                severity="low",
            ),
        )
