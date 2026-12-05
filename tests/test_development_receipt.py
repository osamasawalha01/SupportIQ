import json
import sys
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import pytest

from supportiq.data.development_receipt import Observation, observe_ranked, summarize
from supportiq.data.retrieval_evaluation import EvidencePlan
from supportiq.retrieval import SearchHit
from supportiq.schemas.benchmark import PromptVariants
from supportiq.schemas.benchmark_v2 import AnswerRubric, ScenarioType

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from stage42_evaluation import PROMOTION, RECEIPT, verify_promotion  # noqa: E402
from stage42_review_packet import PRIORITIES, case_material  # noqa: E402


def test_replay_scores_only_eligible_packed_evidence():
    first = SimpleNamespace(
        chunk_id="first",
        estimated_tokens=600,
        evidence=SimpleNamespace(requires_additional_evidence=True),
    )
    second = SimpleNamespace(
        chunk_id="second",
        estimated_tokens=500,
        evidence=SimpleNamespace(requires_additional_evidence=False),
    )
    scope = {chunk.chunk_id: chunk for chunk in (first, second)}
    hits = [SearchHit(first, 2), SearchHit(second, 1)]
    plan = EvidencePlan({"p": ("second",)}, ((("p",),),), {}, None)
    args = ("case", "en", ScenarioType.STRAIGHTFORWARD, hits, scope)
    assert observe_ranked(*args, plan, 1000) == Observation(
        "case", "en", ScenarioType.STRAIGHTFORWARD, (), False
    )
    assert observe_ranked(*args, plan, 1100).complete_evidence is True
    assert observe_ranked(*args, None, 1100).issued_ids == ("second",)
    assert observe_ranked(*args, None, 1100).complete_evidence is None


@pytest.fixture
def observations():
    rows = (
        Observation("a", "en", ScenarioType.MULTI_DOCUMENT, ("second",), True),
        Observation("a", "msa", ScenarioType.MULTI_DOCUMENT, (), False),
        Observation("b", "en", ScenarioType.UNSUPPORTED_IN_DOMAIN, ("first",), None),
    )
    return rows, {(row.scenario_id, row.language): row.scenario_type for row in rows}


def test_deterministic_accounting_keeps_nonanswerable_evidence_out_of_denominator(
    observations,
):
    rows, expected = observations
    result = summarize(rows, expected)
    assert result == summarize(rows[::-1], expected)
    assert result["overall"] == {
        "formulations": 3,
        "evidence_found": 2,
        "no_eligible_evidence": 1,
        "complete_evidence": {"numerator": 1, "denominator": 2},
    }
    assert (
        result["by_scenario_type"]["unsupported_in_domain"]["complete_evidence"][
            "denominator"
        ]
        == 0
    )
    assert result["by_language"]["msa"]["complete_evidence"] == {
        "numerator": 0,
        "denominator": 1,
    }


def test_replay_rejects_missing_duplicates_and_invalid_frozen_labels(observations):
    rows, expected = observations
    for malformed in (rows[1:], (*rows, rows[0])):
        with pytest.raises(ValueError, match="exactly once"):
            summarize(malformed, expected)
    for change in (
        {"scenario_type": ScenarioType.STRAIGHTFORWARD},
        {"complete_evidence": None},
    ):
        with pytest.raises(ValueError, match="frozen rubric"):
            summarize((replace(rows[0], **change), *rows[1:]), expected)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("retrieval_config_sha256", "a" * 64),
        ("split", "held_out"),
        ("release_id", "cf-" + "a" * 64),
    ],
)
def test_promotion_comparison_rejects_identity_drift(key, value):
    receipt = json.loads(Path(RECEIPT).read_bytes())
    promotion = json.loads(Path(PROMOTION).read_bytes())
    verify_promotion(receipt, promotion)
    receipt["evaluation"][key] = value
    with pytest.raises(ValueError, match="accepted promotion"):
        verify_promotion(receipt, promotion)


def test_review_material_is_blind_and_checks_raw_evidence(tmp_path):
    source = b"intro\nOriginal evidence.\n"
    path = tmp_path / "source.mdx"
    path.write_bytes(source)
    rubric = AnswerRubric.model_validate(
        {
            "scenario_type": "straightforward",
            "expected_action": "answer",
            "passages": [
                {
                    "passage_id": "p1",
                    "document_id": "article",
                    "canonical_url": "https://developers.cloudflare.com/dns/",
                    "source_span": {
                        "source": {
                            "path": "source.mdx",
                            "commit": "a" * 40,
                            "sha256": sha256(source).hexdigest(),
                        },
                        "start_line": 2,
                        "end_line": 2,
                    },
                    "excerpt": "Prepared evidence.",
                }
            ],
            "facts": [
                {
                    "fact_id": "f1",
                    "statement": "Explain the behavior.",
                    "alternatives": [{"passage_ids": ["p1"]}],
                }
            ],
        }
    )
    prompts = PromptVariants(
        en="English", msa="العربية", ar_jo="أردني", ar_en_mixed="DNS مختلط"
    )
    case = SimpleNamespace(
        scenario_id="fixture",
        rubric=rubric,
        variants=prompts,
        previous_model_grades="MUST NOT APPEAR",
    )
    doc, form = case_material(case, "Review the fact.", tmp_path)
    packet = "\n".join(doc)
    for expected in (
        *prompts.model_dump().values(),
        "Original evidence.",
        "Prepared evidence.",
        "Explain the behavior.",
    ):
        assert expected in packet
    assert "MUST NOT APPEAR" not in packet
    assert form["status"] == "pending"
    assert all(value["equivalent"] is None for value in form["language"].values())
    assert len({ident for ident, _ in PRIORITIES}) == 7
    path.write_bytes(b"changed")
    with pytest.raises(ValueError, match="pinned checksum"):
        case_material(case, "Review the fact.", tmp_path)
