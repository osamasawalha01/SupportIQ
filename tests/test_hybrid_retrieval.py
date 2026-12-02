import json
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from supportiq.data.chunk_models import ChunkRecord, TextRange
from supportiq.data.hybrid_evaluation import (
    ReplayRetriever,
    SavedRanking,
    diagnose,
    matches_saved,
    paired_changes,
    verify_rankings,
)
from supportiq.data.hybrid_retrieval import HybridRetriever, HybridTrace, fuse
from supportiq.data.retrieval_baseline import BaselineConfig, QueryResult
from supportiq.data.retrieval_evaluation import (
    EvidencePlan,
    RetrievalObservation,
    observe,
)
from supportiq.retrieval import SearchHit
from supportiq.schemas.benchmark import PromptVariants


@pytest.fixture
def scope():
    return {
        ident: ChunkRecord.model_construct(
            chunk_id=ident,
            document_id="article",
            text=text,
            prepared_range=TextRange(start=start, end=start + len(text)),
        )
        for ident, start, text in (
            ("a", 0, "duplicate"),
            ("b", 20, "support"),
            ("c", 2, "duplicate"),
        )
    }


def _hits(scope, *ids):
    return tuple(SearchHit(scope[ident], 17.0) for ident in ids)


def _trace(scope, left, right):
    return HybridTrace(
        RetrievalObservation(_hits(scope, *left), 0.1, "ok" if left else "empty"),
        RetrievalObservation(_hits(scope, *right), 0.2, "ok" if right else "empty"),
        0.1,
    )


def test_rrf_uses_ranks_once_and_breaks_ties_by_id(scope):
    result = fuse(_hits(scope, "b", "c"), _hits(scope, "a", "c"), k=60, limit=2)
    assert [hit.chunk for hit in result] == [scope["c"], scope["a"]]
    assert [hit.score for hit in result] == pytest.approx([2 / 62, 1 / 61])
    assert fuse((), (), k=60, limit=20) == ()


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (None, "ok"),
        (TimeoutError(), "timeout"),
        (RuntimeError(), "error"),
        (OSError(), "error"),
    ],
)
def test_branch_error_and_timeout_are_distinct_from_empty(scope, error, expected):
    lexical = Mock()
    lexical.search.return_value = ()
    lexical.search.side_effect = error
    dense = Mock()
    dense.search.return_value = _hits(scope, "a")
    traces = []
    hybrid = HybridRetriever(
        lexical, dense, scope, k=60, branch_limit=20, record=traces.append
    )
    actual = observe(hybrid, "fixture", limit=20, scope=scope)
    assert actual.status == expected
    assert traces[0].lexical.status == ("empty" if error is None else expected)
    assert traces[0].dense.status == "ok"
    if error is None:
        assert traces[0].fusion_ms is not None and actual.hits[0].chunk is scope["a"]
    else:
        assert traces[0].fusion_ms is None and actual.hits == ()


def test_hybrid_rejects_duplicate_or_out_of_scope_candidates(scope):
    lexical, dense = Mock(), Mock()
    dense.search.return_value = ()
    with pytest.raises(ValueError, match="positive"):
        HybridRetriever(lexical, dense, scope, k=0, branch_limit=20)
    with pytest.raises(ValueError, match="positive"):
        HybridRetriever(lexical, dense, scope, k=60, branch_limit=0)
    hybrid = HybridRetriever(lexical, dense, scope, k=60, branch_limit=20)
    with pytest.raises(ValueError, match="positive"):
        hybrid.search("fixture", limit=0)
    assert fuse((), _hits(scope, "a"), k=60, limit=20)[0].chunk is scope["a"]
    for invalid in (_hits(scope, "a", "a"), _hits(scope, "b")):
        lexical.search.return_value = invalid
        if len(invalid) == 1:
            hybrid.scope = {"a": scope["a"]}
        with pytest.raises(ValueError, match="unverified"):
            hybrid.search("fixture", limit=20)
    lexical.search.return_value = ()
    assert hybrid.search("fixture", limit=20) == ()
    lexical.search.side_effect = TimeoutError
    with pytest.raises(TimeoutError):
        hybrid.search("fixture", limit=20)


@pytest.fixture
def archived(scope):
    config = BaselineConfig.model_validate_json(
        Path("config/retrieval/cloudflare-bm25.json").read_bytes()
    )
    variants = PromptVariants(en="a", msa="b", ar_jo="c", ar_en_mixed="d")
    partition = SimpleNamespace(
        benchmark_version="fixture",
        scenarios=[SimpleNamespace(scenario_id="one", variants=variants)],
    )
    rows = [
        {
            "scenario_id": "one",
            "language": language,
            "ranked_chunk_ids": ["a"] if index != 0 else [],
            "status": "ok" if index != 0 else "empty",
            "evidence": {"packed": {"facts_found": 1, "facts_total": 1}},
        }
        for index, language in enumerate(variants.model_dump())
    ]
    archive = {
        "evaluation_split": "development",
        "benchmark_version": "fixture",
        "config": config.model_dump(mode="json"),
        "config_sha256": "config",
        "method": "bm25",
        "manifest_sha256": "manifest",
        "queries": rows,
    }
    receipt = {
        "repeatability": {},
        "index_id": "index",
        "revision": "revision",
        "index_vectors_sha256": "vectors",
    }
    reference = {
        "evaluation": {
            "config_sha256": "config",
            "release_manifest_sha256": "manifest",
            "formulations": 4,
        },
        "method_results": {"bm25": receipt, "bge-m3": receipt},
    }

    def repin():
        receipt["repeatability"]["canonical_query_results_sha256"] = sha256(
            json.dumps(rows, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()

    repin()
    return archive, reference, partition, config, repin


def test_saved_replay_checks_input_identity_receipt_and_complete_query_order(
    archived, scope
):
    archive, reference, partition, config, repin = archived
    saved = verify_rankings(archive, reference, "bm25", partition, config, scope)
    replay = ReplayRetriever(saved, branch_limit=20)
    assert replay.search("a", limit=20) == ()
    assert replay.search("b", limit=20)[0].chunk is scope["a"]
    with pytest.raises(ValueError, match="order"):
        replay.search("d", limit=20)
    with pytest.raises(ValueError, match="order"):
        ReplayRetriever((), branch_limit=20).search("other", limit=20)
    with pytest.raises(ValueError, match="window"):
        ReplayRetriever(saved, branch_limit=20).search("a", limit=19)
    with pytest.raises(ValueError, match="development inputs"):
        verify_rankings(
            {**archive, "evaluation_split": "held_out"},
            reference,
            "bm25",
            partition,
            config,
            scope,
        )
    with pytest.raises(ValueError, match="corpus identity"):
        verify_rankings(
            {**archive, "manifest_sha256": "incorrect"},
            reference,
            "bm25",
            partition,
            config,
            scope,
        )
    archive["queries"][0]["scenario_id"] = "wrong"
    with pytest.raises(ValueError, match="receipt"):
        verify_rankings(archive, reference, "bm25", partition, config, scope)
    repin()
    with pytest.raises(ValueError, match="invalid formulation"):
        verify_rankings(archive, reference, "bm25", partition, config, scope)
    archive["queries"].pop()
    with pytest.raises(ValueError, match="missing development"):
        verify_rankings(archive, reference, "bm25", partition, config, scope)


def test_saved_dense_rankings_check_model_index_and_scope(archived, scope):
    archive, reference, partition, config, repin = archived
    archive.update(
        index_id="index",
        model_revision="revision",
        index={
            "chunk_count": config.chunks,
            "vectors_sha256": "vectors",
            "identity": {"model": "bge-m3", "release_manifest_sha256": "manifest"},
        },
    )
    assert (
        len(verify_rankings(archive, reference, "bge-m3", partition, config, scope))
        == 4
    )
    with pytest.raises(ValueError, match="model or index"):
        verify_rankings(
            {**archive, "model_revision": "incorrect"},
            reference,
            "bge-m3",
            partition,
            config,
            scope,
        )
    for ranked in (["unknown"], ["b", "b"], ["a"] * 21, []):
        archive["queries"][1]["ranked_chunk_ids"] = ranked
        repin()
        with pytest.raises(ValueError, match="scope or status"):
            verify_rankings(archive, reference, "bge-m3", partition, config, scope)


def _row(plan, ranked=(), packed=(), *, status="ok", language="en"):
    return QueryResult(
        "fixture",
        language,
        "multi_document",
        "dns",
        status,
        ranked,
        packed,
        0,
        0,
        {"packed": plan.score(packed)},
    )


def test_loss_attribution_preserves_evidence_rules_and_packing(scope):
    restricted = EvidencePlan(
        owners={"one": ("a",), "two": ("b",)},
        facts=((("one", "two"),),),
        complements={"one": [("two",)]},
        binary_qrels=None,
    )
    cases = (
        (_trace(scope, ("a",), ()), _row(restricted), "candidate_retrieval"),
        (_trace(scope, ("a",), ("b",)), _row(restricted, ("a",)), "fusion_cutoff"),
        (
            _trace(scope, ("a", "c"), ("b", "c")),
            _row(restricted, ("a", "b", "c"), ("a", "c")),
            "context_packing",
        ),
        (
            _trace(scope, ("a",), ("b",)),
            _row(restricted, ("a", "b"), ("a", "b")),
            "covered",
        ),
        (_trace(scope, (), ()), _row(restricted, status="error"), "branch_execution"),
    )
    for trace, row, expected in cases:
        assert diagnose(row, trace, restricted, scope).outcome == expected
    trace, row, _ = cases[2]
    diagnosis = diagnose(row, trace, restricted, scope)
    assert (
        diagnosis.shared_branch_candidates,
        diagnosis.duplicate_packed_texts,
        diagnosis.overlapping_packed_pairs,
    ) == (1, 1, 1)
    assert diagnosis.partial_joint_option and diagnosis.missing_restriction_complement
    assert diagnose(row, trace, None, scope).outcome is None
    unrestricted = EvidencePlan(restricted.owners, ((("one",),), (("two",),)), {}, None)
    assert (
        diagnose(_row(unrestricted), trace, unrestricted, scope).outcome
        == "fusion_cutoff"
    )
    partial = diagnose(_row(unrestricted, ("a",)), trace, unrestricted, scope)
    assert (
        partial.partially_covered_multi_document
        and not partial.missing_restriction_complement
    )


def test_live_parity_checks_candidate_order_and_paired_counts(scope):
    trace = _trace(scope, ("a", "b"), ())
    saved = SavedRanking("fixture", "ok", _hits(scope, "a", "b"), True)
    empty = SavedRanking("fixture", "empty", (), None)
    assert matches_saved(trace, saved, empty)
    assert not matches_saved(trace, replace(saved, hits=_hits(scope, "b", "a")), empty)
    assert not matches_saved(trace, replace(saved, status="empty"), empty)
    plan = EvidencePlan({"p": ("a",)}, ((("p",),),), {}, None)
    rows = [_row(plan, packed=("a",)), _row(plan, language="msa"), _row(plan)]
    result = paired_changes(rows, [replace(saved, packed_success=False), saved, empty])
    assert result == {
        "all": {"gained": 1, "lost": 1, "paired": 2},
        "en": {"gained": 1, "lost": 0, "paired": 1},
        "msa": {"gained": 0, "lost": 1, "paired": 1},
    }
