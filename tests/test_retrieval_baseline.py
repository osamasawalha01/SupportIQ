import json
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from supportiq.data import retrieval_baseline as baseline
from supportiq.data.benchmark_validation import PassageMapping
from supportiq.data.chunk_models import ChunkRecord
from supportiq.data.release_models import ReleaseManifest, record_bytes
from supportiq.data.retrieval_evaluation import (
    EvidencePlan,
    development_evidence,
    observe,
    pack_context,
)
from supportiq.retrieval import BM25, SearchHit, lexical_terms
from supportiq.schemas.benchmark import BenchmarkSplit, PromptVariants
from supportiq.schemas.benchmark_v2 import (
    AnswerRubric,
    BenchmarkPartition,
    Complement,
    EvidenceOption,
    RequiredFact,
)

_RELEASE = "cf-" + "a" * 64


def chunk(ident, text="DNS 522", *, document="public", tokens=5):
    return ChunkRecord.model_construct(
        chunk_id=ident, document_id=document, text=text, estimated_tokens=tokens
    )


@pytest.fixture
def config():
    return baseline.BaselineConfig(
        schema_version=1,
        release_id=_RELEASE,
        benchmark_sha256="b" * 64,
        documents=1,
        chunks=1,
        gold_passages=1,
        k1=1.2,
        b=0.75,
        candidate_limit=10,
        depths=(5, 10),
        context_budget=2000,
    )


def fact(*options):
    return RequiredFact(
        fact_id="fact", statement="Known fixture fact", alternatives=options
    )


def option(*passages, complements=()):
    return EvidenceOption(passage_ids=passages, complements=complements)


def rubric(*facts):
    return AnswerRubric.model_construct(facts=facts, scenario_type="straightforward")


def test_analyzer_preserves_identifiers_and_normalizes_arabic():
    assert lexical_terms(
        "إِذا الـDNS رجّع ٥٢٢، افحص _acme-challenge.Example.test "
        "و--resolve و CF-Cache-Status."
    ) == (
        "اذا",
        "ال",
        "dns",
        "=DNS",
        "رجع",
        "522",
        "=522",
        "افحص",
        "_acme-challenge.example.test",
        "=_acme-challenge.Example.test",
        "و",
        "--resolve",
        "=--resolve",
        "و",
        "cf-cache-status",
        "=CF-Cache-Status",
    )
    assert lexical_terms(
        "TLS/SSL https://Example.test/path ERR_SSL_PROTOCOL_ERROR"
    ) == (
        "tls",
        "=TLS",
        "ssl",
        "=SSL",
        "https",
        "example.test",
        "=Example.test",
        "path",
        "err_ssl_protocol_error",
        "=ERR_SSL_PROTOCOL_ERROR",
    )
    assert lexical_terms("dig @2606:4700:4700::1111 -H") == (
        "dig",
        "2606:4700:4700::1111",
        "=2606:4700:4700::1111",
        "-h",
        "=-H",
    )


def test_bm25_ranking_stable_with_ties_and_configured_scope():
    a = chunk("a")
    b = chunk("b")
    other = chunk("c", "522 522", document="outside")
    retriever = BM25([b, other, a], allowed_documents={"public"}, k1=1.2, b=0.75)
    assert retriever.chunk_count == 2
    hits = retriever.search("شو يعني ٥٢٢ DNS", limit=10)
    assert [hit.chunk for hit in hits] == [a, b]
    assert hits[0].score == hits[1].score > 0
    assert retriever.search("522 DNS DNS 522", limit=1) == hits[:1]
    assert retriever.search("؟", limit=1) == ()
    assert retriever.search("unmatched.example", limit=1) == ()
    with pytest.raises(ValueError, match="positive"):
        retriever.search("522", limit=0)


def test_bm25_prefers_an_exact_spelling_of_a_technical_token():
    lower = chunk("a", "cf-cache-status")
    same = chunk("z", "CF-Cache-Status")
    retriever = BM25([lower, same], allowed_documents={"public"}, k1=1.2, b=0)
    assert retriever.search("CF-Cache-Status", limit=1)[0].chunk == same


@pytest.mark.parametrize(
    ("rows", "scope", "k1", "b", "message"),
    [
        ([chunk("a")], {"public"}, float("nan"), 0.75, "parameters"),
        ([chunk("a")], {"public"}, 0, 0.75, "parameters"),
        ([chunk("a")], {"public"}, 1.2, 2, "parameters"),
        ([chunk("a"), chunk("a")], {"public"}, 1.2, 0.75, "duplicate"),
        ([chunk("a", "؟")], {"public"}, 1.2, 0.75, "no searchable text"),
        ([chunk("a")], {"outside"}, 1.2, 0.75, "no searchable text"),
    ],
)
def test_bm25_rejects_invalid_indexes(rows, scope, k1, b, message):
    with pytest.raises(ValueError, match=message):
        BM25(rows, allowed_documents=scope, k1=k1, b=b)


def test_evidence_counts_complete_ranges_alternatives_and_required_complements():
    supporting = Complement(
        restricted_passage="restricted",
        supporting_passages=("support",),
        rationale="Independent complementary source",
    )
    review = rubric(
        fact(
            option("restricted", "support", complements=(supporting,)),
            option("alternate"),
        )
    )
    plan = EvidencePlan.from_mapping(
        review,
        {
            "restricted": PassageMapping(0, 10, ("r1", "r2")),
            "support": PassageMapping(0, 20, ("s",)),
            "alternate": PassageMapping(0, 10, ("alt",)),
        },
    )
    assert plan.binary_qrels is None
    incomplete = plan.score(("r1", "r1", "s"))
    assert (
        incomplete.facts_found,
        incomplete.passages_found,
        incomplete.reciprocal_rank,
    ) == (0, 1, 1 / 3)
    assert plan.score(("r1", "r2")).reciprocal_rank == 0
    assert plan.score(("r1", "r2", "s"), cutoff=2).facts_found == 0
    complete = plan.score(("r1", "r2", "s"), cutoff=3)
    assert (
        complete.facts_found,
        complete.passages_found,
        complete.reciprocal_rank,
    ) == (1, 2, 1 / 3)
    assert complete.joint_success
    alternative = plan.score(("alt",), cutoff=5)
    assert alternative.joint_success and alternative.ndcg is None
    with pytest.raises(ValueError, match="cutoff"):
        plan.score(("s",), cutoff=0)


def test_binary_ndcg_uses_the_requested_cutoff_even_with_fewer_results():
    plan = EvidencePlan.from_mapping(
        rubric(fact(option("p1", "p2"))),
        {
            "p1": PassageMapping(0, 10, ("a",)),
            "p2": PassageMapping(10, 20, ("b",)),
        },
    )
    assert plan.score(("a",), cutoff=1).ndcg == 1
    assert plan.score(("a",), cutoff=5).ndcg == pytest.approx(0.613147)
    assert plan.score(("c", "b", "a"), cutoff=5).reciprocal_rank == 0.5
    assert plan.score((), cutoff=5).ndcg == 0
    assert plan.score(("a", "b"), cutoff=5).joint_success


def test_packing_skips_oversized_whole_chunks_and_fills_remaining_budget():
    hits = tuple(
        SearchHit(chunk(ident, tokens=tokens), 1.0)
        for ident, tokens in (("a", 11), ("b", 7), ("c", 4), ("d", 3))
    )
    assert pack_context(hits, budget=10) == (("b", "d"), 10, 2)


def test_observe_rejects_invalid_output_and_preserves_empty_and_timeout_status():
    a = chunk("a")
    hit = SearchHit(a, 1.0)
    retriever = Mock()
    for invalid, limit, message in (
        ((hit, hit), 1, "limit"),
        ((hit, hit), 2, "duplicate"),
        ((SearchHit(chunk("unknown"), 1.0),), 1, "unverified"),
        ((SearchHit(chunk("a", "forged"), 1.0),), 1, "unverified"),
        ((SearchHit(a, float("inf")),), 1, "invalid"),
    ):
        retriever.search.return_value = invalid
        with pytest.raises(ValueError, match=message):
            observe(retriever, "fixture", limit=limit, scope={"a": a})
    retriever.search.return_value = ()
    assert observe(retriever, "fixture", limit=2, scope={"a": a}).status == "empty"
    retriever.search.side_effect = TimeoutError
    assert observe(retriever, "fixture", limit=2, scope={"a": a}).status == "timeout"


def test_config_rejects_invalid_depths(config):
    for depths in ((10, 5), (5, 5), (5, 20), ()):
        with pytest.raises(ValueError, match="depth"):
            baseline.BaselineConfig.model_validate(
                {**config.model_dump(), "depths": depths}
            )


def test_load_inputs_checks_active_release_checksum_and_count(
    config, monkeypatch, tmp_path
):
    artifact = SimpleNamespace(manifest=SimpleNamespace(documents=1, chunks=1))
    partition = BenchmarkPartition.model_construct(
        schema_version=2,
        benchmark_version="fixture",
        split=BenchmarkSplit.DEVELOPMENT,
        corpus_release_id=_RELEASE,
        scenarios=(),
    )
    active = Mock(
        side_effect=[
            None,
            SimpleNamespace(active="another"),
            *[SimpleNamespace(active=_RELEASE)] * 3,
        ]
    )
    monkeypatch.setattr(baseline, "read_active", active)
    monkeypatch.setattr(baseline, "regular_file", lambda root, name: root / name)
    loader = Mock(return_value=partition)
    monkeypatch.setattr(baseline, "load_development_partition", loader)
    release_loader = Mock(return_value=artifact)
    monkeypatch.setattr(baseline, "read_release", release_loader)
    for _ in range(2):
        with pytest.raises(ValueError, match="active corpus"):
            baseline.load_inputs(tmp_path, config)
    with pytest.raises(ValueError, match="checksum"):
        baseline.load_inputs(tmp_path, config)
    release_loader.assert_not_called()
    pinned = config.model_copy(
        update={"benchmark_sha256": sha256(record_bytes(partition)).hexdigest()}
    )
    assert baseline.load_inputs(tmp_path, pinned) == (partition, artifact)
    with pytest.raises(ValueError, match="totals"):
        baseline.load_inputs(tmp_path, pinned.model_copy(update={"chunks": 2}))
    assert (
        loader.call_args.args[0]
        == tmp_path / "data/benchmark/cloudflare-development-v2.0.0.json"
    )


def test_development_runner_rejects_declared_held_out_before_retrieval(config):
    declaration = SimpleNamespace(split=BenchmarkSplit.HELD_OUT)
    retriever = Mock()
    with pytest.raises(ValueError, match="development"):
        development_evidence(declaration, Mock())
    with pytest.raises(ValueError, match="development"):
        baseline.run_queries(retriever, declaration, {}, {}, config)
    retriever.search.assert_not_called()


def test_end_to_end_report_shape_keeps_failures_and_nonanswer_diagnostics(
    config, monkeypatch
):
    evidence_chunk = chunk("a", "one two three four")
    answer = rubric(fact(option("p")))
    variants = PromptVariants(en="one", msa="two", ar_jo="three", ar_en_mixed="four")
    partition = SimpleNamespace(
        split=BenchmarkSplit.DEVELOPMENT,
        benchmark_version="fixture",
        scenarios=(
            SimpleNamespace(
                scenario_id="answer",
                family_id="f1",
                topic="dns",
                rubric=answer,
                variants=variants,
            ),
            SimpleNamespace(
                scenario_id="other",
                family_id="f2",
                topic=None,
                rubric=SimpleNamespace(scenario_type="out_of_domain"),
                variants=PromptVariants(
                    en="absent", msa="absent", ar_jo="absent", ar_en_mixed="absent"
                ),
            ),
        ),
    )
    bundle = SimpleNamespace(
        manifest=ReleaseManifest(
            schema_version=1,
            release_id=_RELEASE,
            snapshot_id="fixture",
            upstream_commit="a" * 40,
            acquisition_sha256="a" * 64,
            processing_fingerprint="a" * 64,
            implementation={},
            artifacts={},
            articles={},
            documents=1,
            chunks=1,
            restricted_documents=0,
            restricted_chunks=0,
        ),
        prepared={"public": object()},
        chunks={"public": [evidence_chunk]},
    )
    monkeypatch.setattr(baseline, "load_inputs", lambda *args: (partition, bundle))
    monkeypatch.setattr(
        "supportiq.data.retrieval_evaluation.map_partition_evidence",
        lambda *args: {"answer": {"p": PassageMapping(0, 10, ("a",))}},
    )
    retriever = BM25([evidence_chunk], allowed_documents={"public"}, k1=1.2, b=0.75)

    def search(query, *, limit):
        if query == "three":
            raise TimeoutError
        return retriever.search(query, limit=limit)

    monkeypatch.setattr(
        baseline,
        "BM25",
        lambda *args, **kwargs: SimpleNamespace(
            chunk_count=1,
            search=search,
        ),
    )
    report = baseline.build_report(Path.cwd(), config)
    scores = report["results"]["overall"]
    assert scores["queries"] == 8 and scores["status_counts"] == {
        "empty": 4,
        "ok": 3,
        "timeout": 1,
    }
    assert scores["evidence"]["packed"]["joint_success_rate"] == 0.75
    assert report["results"]["all_four_languages"]["packed"] == {
        "groups": 1,
        "joint_successes": 0,
    }
    assert report["results"]["by_scenario_type"]["out_of_domain"]["evidence"] == {}
    assert report["runtime"]["peak_process_ram_bytes"] > 0
    with pytest.raises(ValueError, match="gold passage count"):
        baseline.build_report(
            Path.cwd(), config.model_copy(update={"gold_passages": 2})
        )
    with pytest.raises(ValueError, match="complete corpus"):
        baseline.build_report(Path.cwd(), config.model_copy(update={"chunks": 2}))


def test_cli_writes_once_and_permanently_protects_existing_outputs(
    config, monkeypatch, tmp_path
):
    settings = tmp_path / "config.json"
    settings.write_text(config.model_dump_json(), encoding="utf-8")
    output = tmp_path / "experiment" / "report.json"
    monkeypatch.setattr(baseline, "build_report", lambda *args: {"queries": []})
    args = ["--config", str(settings), "--output", str(output)]
    assert baseline.main(args) == 0
    payload = output.read_bytes()
    assert (
        json.loads(payload)["config_sha256"]
        == sha256(settings.read_bytes()).hexdigest()
    )
    with pytest.raises(SystemExit) as error:
        baseline.main(args)
    assert error.value.code == 1
    assert output.read_bytes() == payload
