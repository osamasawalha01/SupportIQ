import json
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

import pytest

from supportiq.data.chunk_models import ChunkRecord, EvidencePolicy, Heading
from supportiq.data.hybrid_evaluation import SavedRanking
from supportiq.data.hybrid_retrieval import HybridTrace
from supportiq.data.retrieval_baseline import QueryResult
from supportiq.data.retrieval_context import (
    RetrievalExecutionError,
    RetrievalObservation,
    pack_distinct_sections,
    retrieve_context,
)
from supportiq.data.retrieval_evaluation import EvidenceScore
from supportiq.data.retrieval_selection import paired, require_prefix
from supportiq.data.retrieval_tracking import (
    DENSE_SOURCE,
    REPORT,
    SOURCE,
    numeric_metrics,
    run_cards,
)
from supportiq.retrieval import SearchHit


def _hit(ident, document, line, length):
    chunk = ChunkRecord.model_construct(
        chunk_id=ident,
        document_id=document,
        heading_path=(Heading(level=1, line=line, title="Fixture"),),
        estimated_tokens=length,
        evidence=EvidencePolicy(
            exclusions_reviewed=False,
            restrictions=(),
            requires_additional_evidence=True,
        ),
    )
    return SearchHit(chunk, 0.02)


def test_pack_alternative_uses_sections_without_dropping_constraints():
    first = _hit("first", "article", 1, 12)
    repeated = _hit("repeat", "article", 1, 8)
    different = _hit("different", "article", 2, 8)
    other = _hit("other", "second", 1, 3)
    hits = (first, repeated, different, other)
    assert pack_distinct_sections(hits, budget=23) == (
        ("first", "different", "other"),
        23,
        1,
    )
    assert pack_distinct_sections(hits, budget=31) == (
        ("first", "repeat", "different", "other"),
        31,
        0,
    )


@pytest.mark.parametrize(
    ("status", "error"),
    [
        ("ok", None),
        ("empty", None),
        ("timeout", TimeoutError),
        ("error", RetrievalExecutionError),
    ],
)
def test_handoff_preserves_provenance_scope_and_operational_status(status, error):
    hit = _hit("first", "article", 1, 12)
    retriever = Mock()
    retriever.search.return_value = (hit,) if status == "ok" else ()
    retriever.search.side_effect = error
    parameters = {
        "release_id": "cf-test",
        "candidate_limit": 20,
        "context_budget": 2000,
        "scope": {"first": hit.chunk},
    }
    result = retrieve_context(retriever, "question", **parameters)
    retriever.search.assert_called_once_with("question", limit=20)
    assert result.status == status
    assert result.release_id == parameters["release_id"]
    if status == "ok":
        assert result.packed[0].evidence.requires_additional_evidence
        assert result.ranked[0].chunk is result.packed[0] is hit.chunk
    else:
        assert result.packed == result.ranked == ()

    with pytest.raises(ValueError, match="positive budgets"):
        retrieve_context(retriever, "question", **(parameters | {"context_budget": 0}))


def test_wider_window_must_keep_the_verified_prefix_and_status():
    first = _hit("first", "article", 1, 12)
    second = _hit("second", "article", 2, 8)
    saved = SavedRanking("q", "ok", (first,), None)
    empty = SavedRanking("q", "empty", (), None)
    trace = HybridTrace(
        RetrievalObservation((first, second), 0.0, "ok"),
        RetrievalObservation((), 0.0, "empty"),
        0.0,
    )
    require_prefix(trace, saved, empty, 1)
    with pytest.raises(ValueError, match="prefix"):
        require_prefix(trace, saved, saved, 1)
    with pytest.raises(ValueError, match="prefix"):
        require_prefix(
            replace(trace, lexical=replace(trace.lexical, hits=(second, first))),
            saved,
            empty,
            1,
        )


def test_paired_counts_gains_and_losses_per_language_and_workflow():
    good = EvidenceScore(1, 1, 1, 1, 1, None)
    bad = EvidenceScore(0, 1, 0, 1, 0, None)
    a = QueryResult(
        "first", "ar_jo", "multi_document", "dns", "ok", (), (), 0, 0, {"packed": good}
    )
    b = replace(a, scenario_id="second", language="msa", evidence={"packed": bad})
    c = replace(a, scenario_id="third", evidence={})
    left, right = (
        [a, b, c],
        [
            replace(a, evidence={"packed": bad}),
            replace(b, evidence={"packed": good}),
            c,
        ],
    )
    counts = paired(left, right)
    assert counts["overall"] == {"queries": 2, "gains": 1, "losses": 1}
    assert counts["multi_document"] == counts["overall"]
    assert counts["ar_jo"]["losses"] == counts["msa"]["gains"] == 1
    with pytest.raises(ValueError, match="same ordered"):
        paired(left, [right[1], right[0], c])


def _ledger_inputs():
    return tuple(
        json.loads(Path(path).read_bytes()) for path in (REPORT, SOURCE, DENSE_SOURCE)
    )


def test_report_cards_use_only_verified_aggregate_development_records():
    cards = run_cards(*_ledger_inputs())
    assert len(cards) == 8
    baseline = cards["bm25+qwen3-0.6b"]
    assert baseline["evaluation"]["formulations"] == 240
    assert baseline["result"]["committed"]["packed"]["joint_successes"] == 93
    metrics = numeric_metrics(baseline["result"])
    assert metrics["committed.packed.joint_successes"] == 93
    assert "settings.packing" not in metrics
    assert numeric_metrics(
        {"range": [1, 2], "pass": True, "missing": None, "names": ["a"]}
    ) == {"range.0": 1.0, "range.1": 2.0}
    with pytest.raises(ValueError, match="non-finite"):
        numeric_metrics({"broken": float("nan")})


@pytest.mark.parametrize(
    ("group", "key", "value", "error"),
    [
        ("evaluation", "split", "held-out", "pinned development"),
        ("baselines", "bm25", None, "configurations"),
        ("baselines", "bm25", {"committed": {}}, "metrics changed"),
        ("trials", "unrecognized", {}, "unknown selection"),
        ("selection", "index_id", "a" * 64, "stage handoff"),
    ],
)
def test_import_rejects_identity_and_metric_substitutions(group, key, value, error):
    report, hybrid, dense = _ledger_inputs()
    if value is None:
        del report[group][key]
    else:
        report[group][key] = value
    with pytest.raises(ValueError, match=error):
        run_cards(report, hybrid, dense)


def test_import_rejects_changed_rank_receipt():
    report, hybrid, dense = _ledger_inputs()
    report["baselines"]["bm25"]["rank_receipt"] = {}
    with pytest.raises(ValueError, match="ranking receipt"):
        run_cards(report, hybrid, dense)
