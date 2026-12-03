import runpy
from pathlib import Path
from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from supportiq.generation import DraftClaim, GenerationRequest
from supportiq.rag_evidence import EvidenceViolation


@pytest.fixture
def diagnostic(monkeypatch):
    scripts = Path(__file__).resolve().parents[1] / "scripts"
    monkeypatch.syspath_prepend(str(scripts))
    return runpy.run_path(str(scripts / "diagnose_separated_grounding.py"))


@pytest.mark.parametrize(
    ("query", "fact", "expected"),
    (
        (
            "Which observation is needed?",
            "presence and value of the response header",
            "Could you share this detail: presence and value of the response header?",
        ),
        (
            "شو لازم أبعث؟",
            "**قِيمة `CF-Cache-Status`**",
            "هل يمكنك تزويدي بهذه المعلومة: قِيمة CF-Cache-Status؟",
        ),
    ),
)
def test_renders_one_language_matched_question(diagnostic, query, fact, expected):
    route = diagnostic["ClarifyRoute"](action="clarify", missing_fact=fact)
    assert diagnostic["render_question"](route, query) == expected


@pytest.mark.parametrize(
    "fact",
    ["Open https://example.com?", "**[label](https://example.com)**", "Header? Value?"],
)
def test_clarification_requires_a_plain_fact(diagnostic, fact):
    adapter = diagnostic["ROUTE_ADAPTER"]
    with pytest.raises(ValidationError):
        adapter.validate_python({"action": "clarify"})
    route = adapter.validate_python({"action": "clarify", "missing_fact": fact})
    with pytest.raises(EvidenceViolation, match="plain label"):
        diagnostic["render_question"](route, "What's missing?")


def test_clarification_skips_drafting_and_verification(diagnostic):
    calls = Mock()
    calls.call.return_value = diagnostic["ClarifyRoute"](
        action="clarify", missing_fact="exact error code"
    )
    result = diagnostic["run_case"](
        calls,
        GenerationRequest(query="Which value is needed?", evidence=()),
        {},
        "release",
    )
    assert result["outcome"] == "clarify"
    calls.call.assert_called_once()
    calls.verify.assert_not_called()


@pytest.mark.parametrize("rejection", [None, "unsupported_claim", "irrelevant_answer"])
def test_answer_path_requires_the_separate_verifier(diagnostic, rejection):
    calls = Mock()
    claims = [DraftClaim(text="The record is publicly resolved.", references=["e1"])]
    calls.call.side_effect = [
        diagnostic["AnswerRoute"](action="answer"),
        diagnostic["ClaimDraft"](claims=claims),
    ]
    calls.verify.return_value = {"rejection": rejection}
    request = GenerationRequest(query="Does the record resolve?", evidence=())
    result = diagnostic["run_case"](calls, request, {}, "release")
    assert result["outcome"] == ("abstain" if rejection else "answer")
    calls.verify.assert_called_once_with(request.query, tuple(claims), {}, "release")


@pytest.mark.parametrize("action", ["answer", "abstain", "clarify"])
def test_oracle_supplies_only_the_action(monkeypatch, action):
    scripts = Path(__file__).resolve().parents[1] / "scripts"
    monkeypatch.syspath_prepend(str(scripts))
    runner = runpy.run_path(str(scripts / "diagnose_qwen8b_development.py"))
    base_call = Mock(return_value=Mock(action=action))
    monkeypatch.setattr(runner["DiagnosticCalls"], "call", base_call)
    oracle = runner["OracleCalls"](Mock(), action)
    input_data = {"query": "What is missing?", "evidence": []}
    route = oracle.call(
        "route", "route instruction", input_data, runner["ROUTE_ADAPTER"]
    )
    assert route.action == action
    if action == "clarify":
        phase, prompt, payload, adapter = base_call.call_args.args
        assert phase == "oracle_missing_fact"
        assert "action is fixed to clarify" in prompt
        assert payload == input_data
        assert adapter is runner["CLARIFY"]
    else:
        base_call.assert_not_called()
