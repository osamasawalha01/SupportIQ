import json
from collections import Counter
from pathlib import Path
from unittest.mock import Mock

import pytest

from supportiq.data.chunk_models import ChunkRecord
from supportiq.generation import (
    ContextPassage,
    DraftClaim,
    GenerationRequest,
    InvalidModelResponse,
)
from supportiq.ollama_diagnostic import (
    SELECTION_ADAPTER,
    DiagnosticGenerator,
    DiagnosticVerifier,
    excerpt_catalog,
    excerpt_segments,
    resolve_selections,
)
from supportiq.rag_evidence import EvidenceViolation, assess_support


def chunk(text):
    return ChunkRecord.model_construct(text=text)


def selection(*verdicts, relevance="responsive", completeness="complete"):
    return SELECTION_ADAPTER.validate_python(
        {
            "relevance": relevance,
            "completeness": completeness,
            "verdicts": list(verdicts),
        },
        strict=True,
    )


def verdict(ident, *ids, outcome="entailed"):
    return {"claim_id": ident, "outcome": outcome, "supporting_ids": list(ids)}


def test_fixture_quotas_and_per_category_languages():
    fixtures = json.loads(Path("tests/fixtures/stage_3_2_components.json").read_bytes())
    cases = fixtures["cases"]
    expected = {"en", "msa", "ar_jo", "ar_en_mixed"}
    assert len({case["id"] for case in cases}) == 16
    categories = Counter(case["category"] for case in cases)
    assert categories == dict.fromkeys(
        ("answerable", "clarification", "unsupported_in_domain", "out_of_domain"), 4
    )
    for category in categories:
        assert {
            case["language"] for case in cases if case["category"] == category
        } == expected
    assert all(set(case["evidence"]) <= fixtures["sources"].keys() for case in cases)


def test_excerpt_segments_preserve_technical_text_and_exact_owner():
    text = "## DNS\r\n\r\n" + "a" * 170 + "\n» " + "IPv6 address " * 20 + "\n"
    segments = list(excerpt_segments(text))
    assert "".join(segments) == text and max(map(len, segments)) <= 160
    passages, catalog = excerpt_catalog({"e1": chunk(text)})
    assert "".join(value["text"] for value in passages["e1"]) == text
    assert passages["e1"][1]["id"] is None
    assert catalog["e1-s3"].reference == "e1"
    assert catalog["e1-s3"].excerpt == "a" * 160


def test_excerpt_ids_cannot_escape_claim_citations():
    evidence = {
        "e1": chunk("IPv4 records use A."),
        "e2": chunk("IPv6 records use AAAA."),
    }
    _, catalog = excerpt_catalog(evidence)
    claims = (DraftClaim(text="IPv4 records use A.", references=["e1"]),)
    valid = resolve_selections(selection(verdict("c1", "e1-s1")), catalog)
    assert valid.verdicts[0].supporting_excerpts[0].excerpt == evidence["e1"].text
    assert assess_support(valid, claims, evidence) is None
    for ids in (("e2-s1",), ("e1-s1", "e1-s1")):
        result = resolve_selections(selection(verdict("c1", *ids)), catalog)
        with pytest.raises(EvidenceViolation, match="claim's issued citations"):
            assess_support(result, claims, evidence)
    with pytest.raises(EvidenceViolation, match="unissued excerpt"):
        resolve_selections(selection(verdict("c1", "e1-s9")), catalog)


def test_valid_selection_cannot_override_relevance_completeness_or_entailment():
    evidence = {"e1": chunk("IPv4 records use A.")}
    _, catalog = excerpt_catalog(evidence)
    claims = (DraftClaim(text="IPv4 records use A.", references=["e1"]),)
    judgements = (
        (
            selection(verdict("c1", "e1-s1"), relevance="not_responsive"),
            "irrelevant_answer",
        ),
        (
            selection(verdict("c1", "e1-s1"), completeness="missing_part"),
            "incomplete_answer",
        ),
        (selection(verdict("c1", outcome="contradicted")), "unsupported_claim"),
    )
    for assessed, reason in judgements:
        assert (
            assess_support(resolve_selections(assessed, catalog), claims, evidence)
            == reason
        )


def test_excerpt_verifier_only_receives_cited_sources_and_validates_shape():
    model = Mock()
    model.pin.deadline_seconds = 90
    body = {
        "done": True,
        "done_reason": "stop",
        "message": {
            "role": "assistant",
            "content": selection(verdict("c1", "e1-s1")).model_dump_json(),
        },
    }
    model.complete.return_value = (body, 150, 20, 0.1)
    verifier = DiagnosticVerifier(model)
    evidence = {
        "e1": chunk("IPv4 records use A."),
        "e2": chunk("Uncited diagnostic evidence."),
    }
    claims = (DraftClaim(text="IPv4 records use A.", references=["e1"]),)
    assert (
        verifier.verify("Which type for IPv4?", claims, evidence).verdicts[0].outcome
        == "entailed"
    )
    chat, _ = model.request_payload.call_args.args
    data = json.loads(chat[1]["content"])
    assert data["question"] == "Which type for IPv4?"
    assert list(data["passages"]) == ["e1"]
    assert data["passages"]["e1"][0]["id"] == "e1-s1"
    model.complete.assert_called_once()
    body["message"]["content"] = (
        '{"relevance":"responsive","completeness":"complete","verdicts":[{"claim_id":"c1","outcome":"entailed","supporting_ids":[]}]}'
    )
    with pytest.raises(InvalidModelResponse, match="strict schema"):
        verifier.verify("Which type for IPv4?", claims, evidence)


def test_diagnostic_draft_reuses_structured_contract_and_adds_hint_only_on_retry():
    model = DiagnosticGenerator.__new__(DiagnosticGenerator)
    model.request_payload = Mock(return_value={})
    evidence = ContextPassage(
        reference="e1", text="IPv4 records use A.", answer_eligible=True
    )
    request = GenerationRequest(query="Which type for IPv4?", evidence=(evidence,))
    model._request(request)
    first, shape = model.request_payload.call_args.args
    model._request(request, retry=True)
    second, retry_shape = model.request_payload.call_args.args
    assert first[0]["content"] in second[0]["content"]
    assert first[0]["content"] != second[0]["content"]
    assert first[1] == second[1]
    assert shape is retry_shape
