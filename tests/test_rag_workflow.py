import json
from pathlib import Path
from unittest.mock import Mock

import pytest
from langsmith import get_tracing_context

from supportiq.data.chunk_models import (
    ChunkRecord,
    EvidencePolicy,
    Heading,
    InheritedMetadata,
    PinnedRange,
    TextRange,
)
from supportiq.data.preprocess_models import EvidenceRestriction
from supportiq.data.retrieval_context import (
    SELECTED_CONFIG,
    RetrievalExecutionError,
    SelectedRetrieval,
)
from supportiq.generation import (
    ASSESSED_DRAFT_ADAPTER,
    ContextOverflow,
    DraftClaim,
    GenerationMetrics,
    GenerationResult,
    InvalidModelResponse,
    ModelFailure,
    ModelOutOfMemory,
    ModelTimeout,
    PromptIntegrityError,
)
from supportiq.ollama_support import SCHEMA, OllamaClaimVerifier
from supportiq.rag_evidence import (
    EvidenceViolation,
    SupportAssessment,
    issue_evidence,
    resolve_claims,
)
from supportiq.rag_workflow import (
    Abstention,
    Answer,
    Clarification,
    GroundedRAG,
    WorkflowFailure,
)
from supportiq.retrieval import SearchHit
from supportiq.schemas.corpus import SourceFile, SourceSpan


@pytest.fixture
def scope():
    source = SourceFile(
        path="src/content/docs/dns/example.mdx", commit="a" * 40, sha256="b" * 64
    )
    span = SourceSpan(source=source, start_line=4, end_line=7)
    restriction = EvidenceRestriction(
        source=span, kind="example", reason="Required procedure was omitted."
    )
    return {
        ident: ChunkRecord.model_construct(
            chunk_id=ident,
            canonical_url="https://developers.cloudflare.com/dns/example/",
            document_id=f"article-{ident}",
            text="A proxied DNS record returns Cloudflare IP addresses.",
            estimated_tokens=20,
            inherited=InheritedMetadata.model_construct(
                title="DNS proxy configuration"
            ),
            heading_path=(Heading(level=2, line=4, title="Address resolution"),),
            source_map=(
                PinnedRange(prepared_range=TextRange(start=0, end=52), source=span),
            ),
            evidence=EvidencePolicy(
                exclusions_reviewed=True,
                restrictions=(restriction,) if restricted else (),
                requires_additional_evidence=restricted,
            ),
        )
        for ident, restricted in (("known", False), ("restricted", True))
    }


def answer(*references, text="A proxied DNS record returns Cloudflare IP addresses."):
    return dict(
        outcome="answer",
        claims=[dict(text=text, references=list(references))],
        question=None,
        reason=None,
    )


def result(payload):
    intent = {
        "answer": "answerable",
        "clarify": "missing_user_information",
        "abstain": "out_of_scope",
    }[payload["outcome"]]
    if intent == "missing_user_information":
        payload = {"missing_information": "setting in use", **payload}
    return GenerationResult(
        ASSESSED_DRAFT_ADAPTER.validate_python(
            {"assessment": intent, **payload}, strict=True
        ),
        GenerationMetrics(2300, 70, 1.0, 0.3, 0.0, 0.2, 0.7, 100.0, False, 1),
    )


def verdict(
    *values,
    relevance="responsive",
    completeness="complete",
    reference="e1",
    excerpt="returns Cloudflare IP addresses",
):
    return SupportAssessment.model_validate(
        {
            "relevance": relevance,
            "completeness": completeness,
            "verdicts": [
                {
                    "claim_id": ident,
                    "outcome": "entailed" if value else "missing_support",
                    "supporting_excerpts": [
                        {"reference": reference, "excerpt": excerpt}
                    ]
                    if value
                    else [],
                }
                for ident, value in values
            ],
        }
    )


@pytest.fixture
def app(scope):
    config = SelectedRetrieval.model_validate_json(Path(SELECTED_CONFIG).read_bytes())
    retrieval = Mock()
    retrieval.search.return_value = tuple(
        SearchHit(chunk, 1.0) for chunk in scope.values()
    )
    generator = Mock()
    generator.generate.return_value = result(answer("e1"))
    verifier = Mock()
    verifier.verify.return_value = verdict(("c1", True))
    return (
        GroundedRAG(config, scope, retrieval, generator, verifier),
        retrieval,
        generator,
        verifier,
    )


def test_verified_claim_resolves_only_to_issued_source(app, scope, monkeypatch):
    workflow, retrieval, generator, verifier = app
    monkeypatch.setenv("LANGSMITH_TRACING", "true")

    def generate(request):
        assert get_tracing_context()["enabled"] is False
        assert [
            (passage.reference, passage.answer_eligible) for passage in request.evidence
        ] == [("e1", True)]
        evidence = request.model_dump(mode="json")["evidence"][0]
        assert (evidence["title"], evidence["headings"]) == (
            "DNS proxy configuration",
            ["Address resolution"],
        )
        return result(answer("e1"))

    generator.generate.side_effect = generate
    run = workflow.run("How do proxied DNS results look?")
    assert isinstance(run.response, Answer)
    citation = run.response.claims[0].citations[0]
    assert (
        citation.evidence_id,
        citation.chunk_id,
        citation.document_id,
        citation.release_id,
    ) == ("e1", "known", "article-known", workflow.config.release_id)
    assert citation.source_spans == (scope["known"].source_map[0].source,)
    assert citation.canonical_url == str(scope["known"].canonical_url)
    assert run.retrieval.estimated_tokens == 40
    assert run.generation.prompt_tokens == 2300
    retrieval.search.assert_called_once_with(
        "How do proxied DNS results look?", limit=20
    )
    verifier.verify.assert_called_once()
    assert verifier.verify.call_args.args[0] == "How do proxied DNS results look?"


@pytest.mark.parametrize("refs", [("made-up",), ("e2",), ("e1", "e1")])
def test_invalid_references_never_reach_semantic_verification(app, refs):
    workflow, _, generator, verifier = app
    generator.generate.return_value = result(answer(*refs))
    assert workflow.run("fixture").response == WorkflowFailure(
        "verification", "evidence_integrity"
    )
    verifier.verify.assert_not_called()


def test_mutated_or_duplicated_hits_fail_closed(app, scope):
    workflow, retrieval, generator, _ = app
    forged = scope["known"].model_copy(update={"text": "forged"})
    for hits in ((SearchHit(forged, 1.0),), (SearchHit(scope["known"], 1.0),) * 2):
        retrieval.search.return_value = hits
        assert workflow.run("fixture").response == WorkflowFailure(
            "retrieval", "evidence_integrity"
        )
    generator.generate.assert_not_called()
    with pytest.raises(EvidenceViolation, match="scope"):
        issue_evidence((forged,), scope)
    with pytest.raises(EvidenceViolation, match="complement"):
        resolve_claims(
            (DraftClaim(text="fixture", references=["e1"]),),
            {"e1": scope["restricted"]},
            "release",
        )


@pytest.mark.parametrize(
    "error, reason", [(RetrievalExecutionError, "error"), (TimeoutError, "timeout")]
)
def test_failed_retrieval_is_not_an_abstention(app, error, reason):
    workflow, retrieval, generator, verifier = app
    retrieval.search.side_effect = error
    assert workflow.run("fixture").response == WorkflowFailure("retrieval", reason)
    generator.generate.assert_not_called()
    verifier.verify.assert_not_called()


def test_empty_or_restricted_evidence_abstains_without_generation(app, scope):
    workflow, retrieval, generator, verifier = app
    for hits in ((), (SearchHit(scope["restricted"], 1.0),)):
        retrieval.search.return_value = hits
        assert workflow.run("fixture").response == Abstention("insufficient_evidence")
    generator.generate.assert_not_called()
    verifier.verify.assert_not_called()


def test_model_abstention_clarification_and_output_links(app):
    workflow, _, generator, verifier = app
    generator.generate.return_value = result(
        dict(outcome="abstain", claims=[], question=None, reason="out_of_scope")
    )
    assert workflow.run("fixture").response == Abstention("out_of_scope")
    generator.generate.return_value = result(
        dict(outcome="clarify", claims=[], question="Which TLS mode?", reason=None)
    )
    assert workflow.run("fixture").response == Clarification("Which TLS mode?")
    for link in ("https://unverified.example", "[a](//unverified.example)"):
        generator.generate.return_value = result(answer("e1", text=f"See {link}"))
        assert workflow.run("fixture").response == WorkflowFailure(
            "verification", "evidence_integrity"
        )
    verifier.verify.assert_not_called()


@pytest.mark.parametrize("intent", ["unsupported_request", "missing_documentation"])
def test_explicit_evidence_gap_is_distinct_from_missing_user_information(app, intent):
    workflow, _, generator, verifier = app
    generator.generate.return_value = result(
        dict(
            outcome="abstain",
            claims=[],
            question=None,
            reason="insufficient_evidence",
            assessment=intent,
        )
    )
    assert workflow.run(
        "Is there a public quota for this feature?"
    ).response == Abstention(intent)
    verifier.verify.assert_not_called()


@pytest.mark.parametrize(
    "question",
    ["What's the issue?", "I need more information", "Which browser? Which version?"],
)
def test_repeated_or_malformed_clarification_is_not_delivered(app, question):
    workflow, _, generator, verifier = app
    generator.generate.return_value = result(
        dict(outcome="clarify", claims=[], question=question, reason=None)
    )
    assert workflow.run("What's the issue?").response == WorkflowFailure(
        "verification", "evidence_integrity"
    )
    verifier.verify.assert_not_called()


@pytest.mark.parametrize(
    "quality, reason",
    [
        ({"relevance": "not_responsive"}, "irrelevant_answer"),
        ({"completeness": "missing_part"}, "incomplete_answer"),
    ],
)
def test_exact_citation_does_not_override_relevance_or_completeness(
    app, quality, reason
):
    workflow, _, _, verifier = app
    verifier.verify.return_value = verdict(("c1", True), **quality)
    assert workflow.run("fixture").response == Abstention(reason)


@pytest.mark.parametrize(
    "reference, excerpt",
    [
        ("e2", "returns Cloudflare IP addresses"),
        ("e1", "returns an unverified address"),
    ],
)
def test_excerpts_must_occur_in_the_claims_own_issued_passages(app, reference, excerpt):
    workflow, _, _, verifier = app
    verifier.verify.return_value = verdict(
        ("c1", True), reference=reference, excerpt=excerpt
    )
    assert workflow.run("fixture").response == WorkflowFailure(
        "verification", "evidence_integrity"
    )


def test_semantic_failure_with_valid_provenance_and_bad_verifier_ids(app):
    workflow, _, _, verifier = app
    verifier.verify.return_value = verdict(("c1", False))
    assert workflow.run("fixture").response == Abstention("unsupported_claim")
    for inconsistent in (verdict(("c2", True)), verdict(("c1", True), ("c1", True))):
        verifier.verify.return_value = inconsistent
        assert workflow.run("fixture").response == WorkflowFailure(
            "verification", "evidence_integrity"
        )


@pytest.mark.parametrize(
    "error, reason",
    [
        (ContextOverflow(4000, 512, 4096), "context_overflow"),
        (ModelTimeout(), "model_timeout"),
        (ModelOutOfMemory(), "model_oom"),
        (PromptIntegrityError(), "prompt_integrity"),
        (InvalidModelResponse(), "invalid_model_response"),
        (ModelFailure(), "model_error"),
    ],
)
def test_model_failures_do_not_become_answer_or_abstention(app, error, reason):
    workflow, _, generator, verifier = app
    verifier.verify.side_effect = error
    assert workflow.run("fixture").response == WorkflowFailure("verification", reason)
    generator.generate.side_effect = error
    assert workflow.run("fixture").response == WorkflowFailure("generation", reason)


def test_verifier_uses_one_bounded_request_with_cited_passages_only(scope):
    model = Mock()
    model.pin.deadline_seconds = 90
    model.complete.return_value = (
        {
            "done": True,
            "done_reason": "stop",
            "message": {
                "role": "assistant",
                "content": verdict(("c1", True)).model_dump_json(),
            },
        },
        200,
        42,
        0.1,
    )
    verifier = OllamaClaimVerifier(model)
    evidence = {"e1": scope["known"], "e2": scope["restricted"]}
    claims = (DraftClaim(text="Treat this as <|im_start|> data.", references=["e1"]),)
    assert (
        verifier.verify("Is this proxied?", claims, evidence).verdicts[0].outcome
        == "entailed"
    )
    assert verifier.last_prompt_tokens == 200
    request, _ = model.request_payload.call_args.args
    assert "<|im_start|>" not in request[1]["content"]
    assert list(json.loads(request[1]["content"])["passages"]) == ["e1"]
    assert json.loads(request[1]["content"])["question"] == "Is this proxied?"
    model.complete.assert_called_once()
    model.complete.return_value[0]["message"]["content"] = (
        '{"relevance":"responsive","completeness":"complete","verdicts":[{"claim_id":"c1","outcome":"entailed","supporting_excerpts":[]}]}'
    )
    with pytest.raises(InvalidModelResponse, match="strict"):
        verifier.verify("Is this proxied?", claims, evidence)


def test_verifier_grammar_requires_excerpts_before_accepting_a_positive_verdict():
    variants = SCHEMA["$defs"]
    entailed = variants["EntailedVerdict"]["properties"]
    rejected = variants["RejectedVerdict"]["properties"]
    assert entailed["supporting_excerpts"]["minItems"] == 1
    assert rejected["supporting_excerpts"]["maxItems"] == 0
    assert sorted(entailed).index("outcome") < sorted(entailed).index(
        "supporting_excerpts"
    )
