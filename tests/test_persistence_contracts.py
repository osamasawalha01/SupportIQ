from uuid import uuid4

import pytest
from pydantic import ValidationError

from supportiq.schemas.persistence import EvaluationRecord, Feedback, Observation


def observation(**overrides):
    return Observation(
        **(
            {
                "observation_id": uuid4(),
                "release_id": f"cf-{'a' * 64}",
                "profile_sha256": "b" * 64,
                "language": "ar-jo",
                "latency_ms": 100,
                "citations": ("doc.section-0", "doc.section-1"),
            }
            | overrides
        )
    )


@pytest.mark.parametrize(
    "overrides",
    [
        {"citations": ()},
        {"unanswered_reason": "empty_candidates"},
        {"citations": ("same", "same")},
        {"citations": ("../wrong",)},
        {"latency_ms": -1},
        {"language": "arbitrary"},
        {"query": "synthetic private input"},
        {"release_id": "unverified"},
    ],
)
def test_observation_rejects_unpersistable_input(overrides):
    with pytest.raises(ValidationError):
        observation(**overrides)


def test_minimized_records_do_not_accept_original_content():
    item = observation(citations=(), unanswered_reason="no_eligible_evidence")
    assert item.unanswered_reason == "no_eligible_evidence"
    with pytest.raises(ValidationError, match="extra_forbidden"):
        Feedback(
            feedback_id=uuid4(),
            observation_id=item.observation_id,
            code="useful",
            note="x",
        )
    with pytest.raises(ValidationError, match="literal_error"):
        Feedback(
            feedback_id=uuid4(), observation_id=item.observation_id, code="unsupported"
        )
    with pytest.raises(ValidationError, match="mlflow_run_id"):
        EvaluationRecord(
            receipt_sha256="a" * 64,
            benchmark_sha256="b" * 64,
            release_id=item.release_id,
            profile_sha256=item.profile_sha256,
            scorer_sha256="c" * 64,
            mlflow_run_id="file:///local/path",
        )
