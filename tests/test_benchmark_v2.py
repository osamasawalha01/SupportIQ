import json
from collections import Counter, defaultdict
from dataclasses import replace
from datetime import date
from hashlib import sha256
from pathlib import Path, PureWindowsPath
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from supportiq.data import holdout_authoring as authoring
from supportiq.data import holdout_custody as custody
from supportiq.data.benchmark_validation import (
    lexical_candidates,
    load_development_partition,
    map_partition_evidence,
    seal_holdout,
    validate_split_isolation,
    verify_holdout_seal,
)
from supportiq.data.chunk_structure import ChunkSizing
from supportiq.data.chunking import ArticleChunker
from supportiq.data.enrichment_models import EnrichedDocument, TypeDecision
from supportiq.data.portfolio_holdout import (
    PortfolioAcceptance,
    PortfolioCandidateDecision,
    PortfolioHoldoutSeal,
    seal_portfolio_holdout,
    verify_portfolio_holdout_seal,
)
from supportiq.data.preprocess_models import (
    EvidenceRestriction,
    OutputSpan,
    PreparedDocument,
)
from supportiq.data.release_models import Bundle, ReleaseManifest, record_bytes
from supportiq.schemas.benchmark import BenchmarkSplit, PromptVariants
from supportiq.schemas.benchmark_v2 import (
    AnswerRubric,
    BenchmarkPartition,
    BenchmarkTopic,
    ClarifyRubric,
    Complement,
    EvidenceOption,
    GoldPassage,
    HoldoutSeal,
    RequiredFact,
    ReviewerSignoff,
    ScenarioReview,
    ScenarioType,
    ScenarioV2,
    ScopeRubric,
    UnsupportedRubric,
    WorkflowAction,
)
from supportiq.schemas.corpus import SourceFile, SourceSpan

_RELEASE = "cf-" + "a" * 64
_PIN = "b" * 40
_TEXT = "First assertion for synthetic tests.\nSecond assertion follows here.\n\nMore context follows below.\n"
_SIGNOFF = ReviewerSignoff(reviewer_id="reviewer", reviewed_on=date(2026, 1, 1))
_REVIEW = ScenarioReview(
    technical_rubric=_SIGNOFF,
    multilingual_equivalence=_SIGNOFF,
    family_and_leakage=_SIGNOFF,
)
_CLARIFY = ClarifyRubric(
    scenario_type=ScenarioType.CLARIFICATION,
    expected_action=WorkflowAction.CLARIFY,
    missing_detail="Affected fixture location",
    question_goal="Request the location",
    why_material="The fixture response depends on location",
)
_UNSUPPORTED = UnsupportedRubric(
    scenario_type=ScenarioType.UNSUPPORTED_IN_DOMAIN,
    expected_action=WorkflowAction.ABSTAIN,
    missing_evidence="Fixture source lacks the result",
    coverage_check="Reviewed fixture scope",
)
_SCOPE = ScopeRubric(
    scenario_type=ScenarioType.OUT_OF_DOMAIN,
    expected_action=WorkflowAction.ABSTAIN,
    scope_boundary="Fixture scope boundary",
    expected_handling="Explain the fixture scope",
)


def _article(
    name: str,
    *,
    restricted: bool = False,
    reviewed: bool = True,
    partial: SourceFile | None = None,
) -> PreparedDocument:
    path = f"src/content/docs/dns/{name}.mdx"
    source = SourceFile(
        path=path, commit=_PIN, sha256=sha256(path.encode()).hexdigest()
    )
    span = SourceSpan(source=partial or source, start_line=10, end_line=13)
    return PreparedDocument(
        schema_version=1,
        document_id=f"fixture-{name}",
        source=source,
        title="Fixture title",
        category="dns",
        canonical_url=f"https://developers.cloudflare.com/dns/{name}/",
        source_url=f"https://github.com/cloudflare/cloudflare-docs/blob/{_PIN}/{path}",
        attribution="Cloudflare and contributors",
        license="CC-BY-4.0",
        text=_TEXT,
        text_sha256=sha256(_TEXT.encode()).hexdigest(),
        source_map=(
            OutputSpan(
                output_start_line=1, output_end_line=4, source=span, rule="verbatim"
            ),
        ),
        exclusions_reviewed=reviewed,
        evidence_restrictions=(
            EvidenceRestriction(
                source=SourceSpan(source=partial or source, start_line=18, end_line=18),
                kind="image",
                reason="Fixture requires independent evidence",
            ),
        )
        if restricted
        else (),
    )


def _passage(ident: str, article: PreparedDocument) -> GoldPassage:
    return GoldPassage(
        passage_id=ident,
        document_id=article.document_id,
        canonical_url=article.canonical_url,
        source_span=SourceSpan(
            source=article.source_map[0].source.source, start_line=10, end_line=11
        ),
        excerpt="\n".join(article.text.splitlines()[:2]),
    )


def _fact(ident: str, *alternatives: tuple[str, ...]) -> RequiredFact:
    return RequiredFact(
        fact_id=ident,
        statement=f"Required fixture assertion {ident}",
        alternatives=tuple(
            EvidenceOption(passage_ids=option) for option in alternatives
        ),
    )


def _answer(
    *passages: GoldPassage, facts: tuple[RequiredFact, ...] | None = None
) -> AnswerRubric:
    return AnswerRubric(
        scenario_type=ScenarioType.STRAIGHTFORWARD
        if len(passages) == 1
        else ScenarioType.MULTI_DOCUMENT,
        expected_action=WorkflowAction.ANSWER,
        passages=passages,
        facts=facts or (_fact("f", tuple(p.passage_id for p in passages)),),
    )


def _scenario(ident: str, rubric=_CLARIFY, **updates) -> ScenarioV2:
    return ScenarioV2(
        **{
            "scenario_id": ident,
            "family_id": f"family-{ident}",
            "topic": None if rubric == _SCOPE else "dns",
            "variants": PromptVariants(
                en=f"English fixture {ident}",
                msa=f"MSA fixture {ident}",
                ar_jo=f"Jordanian fixture {ident}",
                ar_en_mixed=f"Mixed fixture {ident}",
            ),
            "rubric": rubric,
            "author_id": "author",
            "review": _REVIEW,
            **updates,
        }
    )


def _partition(
    *scenarios: ScenarioV2, split: BenchmarkSplit = BenchmarkSplit.DEVELOPMENT
) -> BenchmarkPartition:
    return BenchmarkPartition(
        schema_version=2,
        benchmark_version="fixture-v2",
        corpus_release_id=_RELEASE,
        split=split,
        scenarios=scenarios,
    )


def _bundle(*articles: PreparedDocument, size: int = 200) -> Bundle:
    enriched = [
        EnrichedDocument(
            schema_version=1,
            document=article,
            taxonomy_version="fixture",
            classification=TypeDecision(
                document_type=None, basis="unmapped", source_value=None
            ),
            secondary_categories=(),
            tags=(),
        )
        for article in articles
    ]
    chunks = {
        article.document.document_id: ArticleChunker(
            article,
            ChunkSizing(
                target_tokens=size,
                soft_max_tokens=size,
                overlap_tokens=0,
                chars_per_token=1,
                small_chunk_tokens=1,
            ),
        ).build()
        for article in enriched
    }
    return Bundle(
        ReleaseManifest(
            schema_version=1,
            release_id=_RELEASE if size == 200 else "cf-" + "c" * 64,
            snapshot_id="fixture",
            upstream_commit=_PIN,
            acquisition_sha256="d" * 64,
            processing_fingerprint="e" * 64,
            implementation={},
            artifacts={},
            articles={},
            documents=len(articles),
            chunks=sum(map(len, chunks.values())),
            restricted_documents=sum(
                article.requires_additional_evidence for article in articles
            ),
            restricted_chunks=sum(
                chunk.evidence.requires_additional_evidence
                for rows in chunks.values()
                for chunk in rows
            ),
        ),
        {article.document_id: article for article in articles},
        {article.document.document_id: article for article in enriched},
        chunks,
    )


def _draft(rubric=_CLARIFY) -> BenchmarkPartition:
    return _partition(_scenario("fixture-one", rubric))


def test_v2_reuses_prompt_variants_and_separates_type_from_action() -> None:
    partition = _partition(
        _scenario("one"), _scenario("two", _UNSUPPORTED), _scenario("three", _SCOPE)
    )
    restored = BenchmarkPartition.model_validate_json(partition.model_dump_json())
    assert restored == partition
    assert [item.rubric.expected_action for item in restored.scenarios] == [
        WorkflowAction.CLARIFY,
        WorkflowAction.ABSTAIN,
        WorkflowAction.ABSTAIN,
    ]
    payload = partition.model_dump(mode="json")
    payload["scenarios"][1]["rubric"]["expected_action"] = "answer"
    with pytest.raises(ValidationError, match="abstain"):
        BenchmarkPartition.model_validate(payload)
    with pytest.raises(ValidationError, match="omit a technical topic"):
        _scenario("scope", _SCOPE, topic="dns")
    with pytest.raises(ValidationError, match="cannot sign off"):
        _scenario("author-review", author_id="reviewer")
    payload = partition.model_dump(mode="json")
    payload["schema_version"] = 1
    with pytest.raises(ValidationError):
        BenchmarkPartition.model_validate(payload)


@pytest.mark.parametrize(
    ("mode", "message"),
    [
        ("scenario_id", "duplicate scenario ID"),
        ("family", "family crosses"),
        ("prompt", "duplicate formulation"),
        ("literal", "protected literal changed"),
        ("split", "expected a held-out partition"),
        ("pin", "same benchmark and corpus"),
    ],
)
def test_split_checks_fail_on_leakage_or_prompt_drift(mode: str, message: str) -> None:
    first = _scenario("one")
    second = _scenario("two")
    dev = _partition(first)
    held = _partition(second, split=BenchmarkSplit.HELD_OUT)
    match mode:
        case "scenario_id":
            second = second.model_copy(update={"scenario_id": first.scenario_id})
        case "family":
            second = second.model_copy(update={"family_id": first.family_id})
        case "prompt":
            # The conflict is cross-language and differs in case and whitespace.
            second = second.model_copy(
                update={
                    "variants": second.variants.model_copy(
                        update={"ar_jo": " ENGLISH  fixture ONE "}
                    )
                }
            )
        case "literal":
            second = second.model_copy(update={"protected_literals": ("FIXTURE",)})
        case "split":
            held = held.model_copy(update={"split": BenchmarkSplit.DEVELOPMENT})
        case "pin":
            held = held.model_copy(update={"corpus_release_id": "cf-" + "2" * 64})
    with pytest.raises(ValueError, match=message):
        validate_split_isolation(dev, held.model_copy(update={"scenarios": (second,)}))


def test_same_family_stays_together_and_lexical_similarity_is_advisory() -> None:
    one = _scenario("one")
    two = _scenario("two", family_id=one.family_id)
    one = one.model_copy(
        update={
            "variants": one.variants.model_copy(
                update={"en": "alpha beta gamma delta epsilon zeta eta first"}
            )
        }
    )
    two = two.model_copy(
        update={
            "variants": two.variants.model_copy(
                update={"en": "alpha beta gamma delta epsilon zeta eta second"}
            )
        }
    )
    dev = _partition(one, two)
    validate_split_isolation(dev)
    validate_split_isolation(
        dev, _partition(_scenario("held"), split=BenchmarkSplit.HELD_OUT)
    )
    matches = lexical_candidates(dev)
    assert [(row.first, row.second, row.language) for row in matches] == [
        ("one", "two", "en")
    ]
    assert matches[0].similarity == 0.75
    with pytest.raises(ValueError, match="expected a development"):
        validate_split_isolation(
            dev.model_copy(update={"split": BenchmarkSplit.HELD_OUT})
        )


def test_evidence_options_require_distinct_passages_and_explicit_joint_members() -> (
    None
):
    with pytest.raises(ValidationError, match="repeat passages"):
        EvidenceOption(passage_ids=("a", "a"))
    with pytest.raises(ValidationError, match="unique option member"):
        EvidenceOption(
            passage_ids=("a",),
            complements=(
                Complement(
                    restricted_passage="b",
                    supporting_passages=("a",),
                    rationale="fixture",
                ),
            ),
        )
    with pytest.raises(ValidationError, match="non-target option members"):
        EvidenceOption(
            passage_ids=("a", "b"),
            complements=(
                Complement(
                    restricted_passage="a",
                    supporting_passages=("a",),
                    rationale="fixture",
                ),
            ),
        )


@pytest.mark.parametrize(
    ("defect", "message"),
    [
        ("duplicate", "passage IDs must be unique"),
        ("fact_id", "fact IDs must be unique"),
        ("repeated_option", "distinct evidence alternatives"),
        ("unknown", "unknown passage"),
        ("unused", "every gold passage"),
        ("single_doc_alternative", "must require distinct articles"),
        ("same_partial", "must require distinct articles and source files"),
        ("straightforward_joint", "supportable by one article"),
    ],
)
def test_gold_rubric_requires_independent_evidence_for_multi_document(
    defect: str, message: str
) -> None:
    partial = SourceFile(
        path="src/content/partials/dns/fixture.mdx", commit=_PIN, sha256="b" * 64
    )
    shared = partial if defect == "same_partial" else None
    one, two = (
        _passage("one", _article("one", partial=shared)),
        _passage("two", _article("two", partial=shared)),
    )
    passages = (one, two)
    facts = (_fact("f", ("one", "two")),)
    scenario_type = ScenarioType.MULTI_DOCUMENT
    match defect:
        case "duplicate":
            passages = (one, two.model_copy(update={"passage_id": "one"}))
        case "fact_id":
            facts = (facts[0], facts[0])
        case "repeated_option":
            facts = (_fact("f", ("one", "two"), ("two", "one")),)
        case "unknown":
            facts = (_fact("f", ("one", "missing")),)
        case "unused":
            facts = (_fact("f", ("one",)),)
        case "single_doc_alternative":
            facts = (_fact("f", ("one",), ("two",)),)
        case "straightforward_joint":
            scenario_type = ScenarioType.STRAIGHTFORWARD
    with pytest.raises(ValidationError, match=message):
        AnswerRubric(
            scenario_type=scenario_type,
            expected_action=WorkflowAction.ANSWER,
            passages=passages,
            facts=facts,
        )


def test_gold_remaps_exact_source_across_chunk_sizes_and_requires_every_core() -> None:
    article = _article("one")
    authoring, alternative = _bundle(article), _bundle(article, size=40)
    partition = _draft(_answer(_passage("one", article)))
    base = map_partition_evidence(partition, authoring)["fixture-one"]["one"]
    changed = map_partition_evidence(partition, authoring, alternative=alternative)[
        "fixture-one"
    ]["one"]
    assert (changed.prepared_start, changed.prepared_end) == (
        base.prepared_start,
        base.prepared_end,
    )
    assert len(base.core_chunk_ids) == 1 < len(changed.core_chunk_ids)
    assert base.core_chunk_ids != changed.core_chunk_ids
    assert map_partition_evidence(_draft(), authoring) == {}
    missing_core = Bundle(
        alternative.manifest,
        alternative.prepared,
        alternative.enriched,
        {article.document_id: alternative.chunks[article.document_id][:-2]},
    )
    with pytest.raises(ValueError, match="incomplete in chunk cores"):
        map_partition_evidence(partition, authoring, alternative=missing_core)
    with pytest.raises(ValueError, match="authoring corpus release"):
        map_partition_evidence(partition, alternative)
    with pytest.raises(
        ValueError, match="preserve the verified acquisition and prepared records"
    ):
        map_partition_evidence(
            partition, authoring, alternative=_bundle(_article("other"), size=40)
        )


def test_multi_document_checks_complete_combinations_across_facts() -> None:
    articles = [_article(name) for name in ("one", "two", "three")]
    one, two, three = [
        _passage(name, article)
        for name, article in zip(("one", "two", "three"), articles, strict=True)
    ]
    left = _fact("left", ("one",), ("two",))
    right = _fact("right", ("three",))
    rubric = _answer(one, two, three, facts=(left, right))
    assert set(
        map_partition_evidence(_draft(rubric), _bundle(*articles))["fixture-one"]
    ) == {"one", "two", "three"}
    with pytest.raises(ValidationError, match="must require distinct"):
        _answer(one, two, three, facts=(left, _fact("right", ("three",), ("two",))))


@pytest.mark.parametrize(
    ("defect", "message"),
    [
        ("missing", "absent article"),
        ("url", "wrong canonical article"),
        ("checksum", "does not resolve uniquely"),
        ("truncated_span", "does not resolve uniquely"),
        ("unreviewed", "unreviewed evidence policy"),
        ("ambiguous_partial", "does not resolve uniquely"),
    ],
)
def test_gold_mapping_rejects_invalid_source_bindings(
    defect: str, message: str
) -> None:
    article = _article("one", reviewed=defect != "unreviewed")
    passage = _passage("one", article)
    match defect:
        case "missing":
            passage = passage.model_copy(update={"document_id": "fixture-missing"})
        case "url":
            passage = passage.model_copy(
                update={"canonical_url": _article("other").canonical_url}
            )
        case "checksum":
            wrong = passage.source_span.source.model_copy(update={"sha256": "a" * 64})
            passage = passage.model_copy(
                update={
                    "source_span": passage.source_span.model_copy(
                        update={"source": wrong}
                    )
                }
            )
        case "truncated_span":
            passage = passage.model_copy(
                update={
                    "source_span": passage.source_span.model_copy(
                        update={"end_line": 10}
                    )
                }
            )
        case "ambiguous_partial":
            original = article.source_map[0]
            doubled = article.text * 2
            article = article.model_copy(
                update={
                    "text": doubled,
                    "text_sha256": sha256(doubled.encode()).hexdigest(),
                    "source_map": (
                        original,
                        original.model_copy(
                            update={
                                "output_start_line": 5,
                                "output_end_line": 8,
                            }
                        ),
                    ),
                }
            )
    with pytest.raises(ValueError, match=message):
        map_partition_evidence(_draft(_answer(passage)), _bundle(article))


def test_restrictions_require_unrestricted_independent_support_in_every_option() -> (
    None
):
    affected, independent = _article("one", restricted=True), _article("two")
    one, two = _passage("one", affected), _passage("two", independent)
    fact = _fact("f", ("one", "two"))
    partition = _draft(_answer(one, two, facts=(fact,)))
    with pytest.raises(ValueError, match="needs an explicit complement"):
        map_partition_evidence(partition, _bundle(affected, independent))
    complement = Complement(
        restricted_passage="one",
        supporting_passages=("two",),
        rationale="Independent fixture check",
    )
    fact = RequiredFact(
        fact_id="f",
        statement="Fixture assertion",
        alternatives=(
            EvidenceOption(passage_ids=("one", "two"), complements=(complement,)),
        ),
    )
    partition = _draft(_answer(one, two, facts=(fact,)))
    assert set(
        map_partition_evidence(partition, _bundle(affected, independent))["fixture-one"]
    ) == {"one", "two"}
    third = _article("three")
    three = _passage("three", third)
    missing_in_alternative = RequiredFact(
        fact_id="f",
        statement="Fixture assertion",
        alternatives=(*fact.alternatives, EvidenceOption(passage_ids=("one", "three"))),
    )
    partition = _draft(_answer(one, two, three, facts=(missing_in_alternative,)))
    with pytest.raises(ValueError, match="needs an explicit complement"):
        map_partition_evidence(partition, _bundle(affected, independent, third))


def test_complement_cannot_repeat_the_source_through_another_context() -> None:
    shared = SourceFile(
        path="src/content/partials/dns/fixture.mdx", commit=_PIN, sha256="b" * 64
    )
    affected = _article("one", restricted=True, partial=shared)
    alias = _article("alias", partial=shared)
    separate = _article("two")
    one, two = _passage("one", affected), _passage("two", separate)
    alternate = _passage("alias", alias)
    fact = RequiredFact(
        fact_id="f",
        statement="Fixture assertion",
        alternatives=(
            EvidenceOption(
                passage_ids=("one", "two", "alias"),
                complements=(
                    Complement(
                        restricted_passage="one",
                        supporting_passages=("alias",),
                        rationale="Same source",
                    ),
                ),
            ),
        ),
    )
    with pytest.raises(ValueError, match="independent unrestricted evidence"):
        map_partition_evidence(
            _draft(_answer(one, two, alternate, facts=(fact,))),
            _bundle(affected, alias, separate),
        )


def _quota_fixture(
    split: BenchmarkSplit, counts: tuple[int, ...]
) -> BenchmarkPartition:
    left, right = _article("one"), _article("two")
    one, two = _passage("one", left), _passage("two", right)
    rubrics = (_answer(one), _answer(one, two), _CLARIFY, _UNSUPPORTED, _SCOPE)
    topics = tuple(BenchmarkTopic)
    return _partition(
        *(
            _scenario(
                f"{split}-{index}-{row}",
                rubric,
                topic=topics[(index + row) % len(topics)] if rubric != _SCOPE else None,
            )
            for index, (rubric, total) in enumerate(zip(rubrics, counts, strict=True))
            for row in range(total)
        ),
        split=split,
    )


@pytest.mark.parametrize(
    ("split", "counts"),
    [
        (BenchmarkSplit.DEVELOPMENT, (18, 12, 12, 12, 6)),
        (BenchmarkSplit.HELD_OUT, (12, 8, 8, 8, 4)),
    ],
)
def test_final_quotas_require_all_reviews(
    split: BenchmarkSplit, counts: tuple[int, ...]
) -> None:
    fixture = _quota_fixture(split, counts)
    fixture.validate_final()
    with pytest.raises(ValueError, match="approved scenario quotas"):
        fixture.model_copy(
            update={"scenarios": fixture.scenarios[:-1]}
        ).validate_final()
    no_review = fixture.scenarios[0].model_copy(update={"review": None})
    with pytest.raises(ValueError, match="mandatory independent human review"):
        fixture.model_copy(
            update={"scenarios": (no_review, *fixture.scenarios[1:])}
        ).validate_final()
    narrow = tuple(
        item.model_copy(update={"topic": BenchmarkTopic.DNS}) if item.topic else item
        for item in fixture.scenarios
    )
    with pytest.raises(ValueError, match="all six technical topics"):
        fixture.model_copy(update={"scenarios": narrow}).validate_final()


def test_custody_seal_binds_private_data_without_exposing_scenarios() -> None:
    held_out = _quota_fixture(BenchmarkSplit.HELD_OUT, (12, 8, 8, 8, 4))
    key = b"\x01" * 32
    seal = seal_holdout(held_out, key)
    verify_holdout_seal(held_out, key, seal)
    assert set(seal.model_dump()) == {
        "schema_version",
        "benchmark_version",
        "corpus_release_id",
        "commitment",
    }
    assert seal_holdout(held_out, key) == seal
    with pytest.raises(ValueError, match="does not match its seal"):
        verify_holdout_seal(held_out, b"\x02" * 32, seal)
    with pytest.raises(ValueError, match="does not match its seal"):
        verify_holdout_seal(
            held_out.model_copy(
                update={
                    "scenarios": tuple(reversed(held_out.scenarios)),
                }
            ),
            key,
            seal,
        )
    with pytest.raises(ValueError, match="private 32-byte key"):
        seal_holdout(held_out, b"short")
    with pytest.raises(ValueError, match="requires a held-out"):
        seal_holdout(_draft(), key)


def _pending(split: BenchmarkSplit) -> BenchmarkPartition:
    counts = (
        (18, 12, 12, 12, 6) if split == BenchmarkSplit.DEVELOPMENT else (12, 8, 8, 8, 4)
    )
    fixture = _quota_fixture(split, counts)
    topics = [case.topic for case in fixture.scenarios]
    if split == BenchmarkSplit.HELD_OUT:
        topics = [
            topic
            for row in (
                (3, 3, 2, 1, 2, 1),
                (2, 1, 2, 1, 1, 1),
                (2, 2, 1, 1, 1, 1),
                (1, 2, 2, 1, 1, 1),
            )
            for topic, count in zip(BenchmarkTopic, row, strict=True)
            for _ in range(count)
        ] + [None] * 4
    return fixture.model_copy(
        update={
            "scenarios": tuple(
                case.model_copy(update={"review": None, "topic": topic})
                for case, topic in zip(fixture.scenarios, topics, strict=True)
            ),
        }
    )


def _acceptance(
    development: BenchmarkPartition, held_out: BenchmarkPartition, **updates: object
) -> PortfolioAcceptance:
    return PortfolioAcceptance.model_validate(
        {
            "schema_version": 1,
            "accepted_on": date(2026, 1, 1),
            "development_sha256": sha256(record_bytes(development)).hexdigest(),
            "held_out_sha256": sha256(record_bytes(held_out)).hexdigest(),
            "review_method": "ai_assisted_owner_acceptance",
            "independent_human_validation": "pending",
            "technical_evidence_checked": True,
            "multilingual_equivalence_checked": True,
            "unsupported_labels_checked": True,
            "cross_split_semantic_screen_complete": True,
            "unresolved_cross_split_conflicts": 0,
            **updates,
        }
    )


@pytest.fixture
def portfolio_inputs() -> tuple[BenchmarkPartition, BenchmarkPartition, Bundle]:
    return (
        _pending(BenchmarkSplit.DEVELOPMENT),
        _pending(BenchmarkSplit.HELD_OUT),
        _bundle(_article("one"), _article("two")),
    )


def test_development_entry_accepts_owner_data_and_rejects_held_out_before_row_validation(
    tmp_path: Path,
    portfolio_inputs: tuple[BenchmarkPartition, BenchmarkPartition, Bundle],
) -> None:
    dev, held, _ = portfolio_inputs
    path = tmp_path / "benchmark.json"
    path.write_bytes(record_bytes(dev))
    assert load_development_partition(path) == dev
    path.write_bytes(record_bytes(held))
    with pytest.raises(ValueError, match="must be a development partition"):
        load_development_partition(path)
    path.write_text(
        '{"split":"held_out","scenarios":"synthetic private row"}', encoding="utf-8"
    )
    with pytest.raises(ValueError, match="must be a development partition") as error:
        load_development_partition(path)
    assert "synthetic private row" not in str(error.value)
    path.write_text(
        '{"split":"development","scenarios":"synthetic private row"}', encoding="utf-8"
    )
    with pytest.raises(
        ValueError, match="development benchmark failed validation"
    ) as error:
        load_development_partition(path)
    assert "synthetic private row" not in str(error.value)
    path.write_text("not JSON", encoding="utf-8")
    with pytest.raises(ValueError, match="cannot read development benchmark"):
        load_development_partition(path)


def test_portfolio_seal_is_deterministic_and_separate_from_strict_seal(
    portfolio_inputs: tuple[BenchmarkPartition, BenchmarkPartition, Bundle],
) -> None:
    dev, held, corpus = portfolio_inputs
    key = b"\x01" * 32
    approval = _acceptance(dev, held)
    private_report = b"Synthetic private validation record."
    package = seal_portfolio_holdout(dev, held, corpus, approval, private_report, key)
    verify_portfolio_holdout_seal(
        dev, held, corpus, approval, private_report, key, package
    )
    assert package == seal_portfolio_holdout(
        dev, held, corpus, approval, private_report, key
    )
    assert package.seal.policy == "portfolio_single_owner"
    assert package.seal.independent_human_validation == "pending"
    assert len(json.loads(package.evidence_mapping)["passages"]) == 20
    assert (
        package.checksums.evidence_mapping
        == sha256(package.evidence_mapping).hexdigest()
    )
    assert "checksums" not in repr(package) and "evidence_mapping" not in repr(package)
    assert all(case.review is None for case in held.scenarios)
    with pytest.raises(ValueError, match="mandatory independent human review"):
        seal_holdout(held, key)
    with pytest.raises(ValidationError):
        HoldoutSeal.model_validate(package.seal.model_dump())
    strict_seal = seal_holdout(
        _quota_fixture(BenchmarkSplit.HELD_OUT, (12, 8, 8, 8, 4)), key
    )
    with pytest.raises(ValidationError):
        PortfolioHoldoutSeal.model_validate(strict_seal.model_dump())


@pytest.mark.parametrize(
    "tampered", ["key", "notes", "mapping", "checksum", "header", "commitment"]
)
def test_portfolio_verification_rejects_changes_to_bound_artifacts(
    portfolio_inputs: tuple[BenchmarkPartition, BenchmarkPartition, Bundle],
    tampered: str,
) -> None:
    dev, held, corpus = portfolio_inputs
    key = b"\x01" * 32
    notes = b"Synthetic private validation record."
    approval = _acceptance(dev, held)
    package = seal_portfolio_holdout(dev, held, corpus, approval, notes, key)
    match tampered:
        case "key":
            key = b"\x02" * 32
        case "notes":
            notes += b" Unexpected revision."
        case "mapping":
            package = replace(package, evidence_mapping=b"{}\n")
        case "checksum":
            package = replace(
                package,
                checksums=package.checksums.model_copy(update={"held_out": "f" * 64}),
            )
        case "header":
            package = replace(
                package,
                seal=package.seal.model_copy(
                    update={"benchmark_version": "other-version"}
                ),
            )
        case "commitment":
            package = replace(
                package, seal=package.seal.model_copy(update={"commitment": "0" * 64})
            )
    with pytest.raises(ValueError, match="does not match its private archive and seal"):
        verify_portfolio_holdout_seal(dev, held, corpus, approval, notes, key, package)


@pytest.mark.parametrize(
    ("fault", "message"),
    [
        ("key", "private 32-byte key"),
        ("wrong_split", "requires a held-out partition"),
        ("missing_notes", "requires a private validation record"),
        ("human_review", "review to remain pending"),
        ("quotas", "approved scenario quotas"),
        ("topic_allocation", "approved topic allocation"),
        ("family", "family crosses partitions"),
        ("stale_acceptance", "acceptance names different partitions"),
        ("unmapped", "gold passage names an absent article"),
    ],
)
def test_portfolio_seal_fails_closed(
    portfolio_inputs: tuple[BenchmarkPartition, BenchmarkPartition, Bundle],
    fault: str,
    message: str,
) -> None:
    dev, held, corpus = portfolio_inputs
    key = b"\x01" * 32
    notes = b"Synthetic private validation record."
    approval = _acceptance(dev, held)
    match fault:
        case "key":
            key = b"short"
        case "wrong_split":
            held = dev
        case "missing_notes":
            notes = b" \n"
        case "human_review":
            held = _quota_fixture(BenchmarkSplit.HELD_OUT, (12, 8, 8, 8, 4))
        case "quotas":
            held = held.model_copy(update={"scenarios": held.scenarios[:-1]})
        case "topic_allocation":
            first = held.scenarios[0].model_copy(
                update={"topic": BenchmarkTopic.SSL_TLS}
            )
            held = held.model_copy(update={"scenarios": (first, *held.scenarios[1:])})
        case "family":
            first = held.scenarios[0].model_copy(
                update={"family_id": dev.scenarios[0].family_id}
            )
            held = held.model_copy(update={"scenarios": (first, *held.scenarios[1:])})
        case "stale_acceptance":
            held = held.model_copy(
                update={"scenarios": tuple(reversed(held.scenarios))}
            )
        case "unmapped":
            corpus = _bundle(_article("one"))
    with pytest.raises(ValueError, match=message):
        seal_portfolio_holdout(dev, held, corpus, approval, notes, key)


def test_portfolio_seal_requires_private_lexical_adjudication(
    portfolio_inputs: tuple[BenchmarkPartition, BenchmarkPartition, Bundle],
) -> None:
    dev, held, corpus = portfolio_inputs
    dev_case = dev.scenarios[0]
    held_case = held.scenarios[0]
    # Synthetic near-copy deliberately differs only in the final word.
    prefix = "temporary benchmark fixture contains deliberately similar tokens"
    dev = dev.model_copy(
        update={
            "scenarios": (
                dev_case.model_copy(
                    update={
                        "variants": dev_case.variants.model_copy(
                            update={"en": f"{prefix} first"}
                        )
                    }
                ),
                *dev.scenarios[1:],
            ),
        }
    )
    held = held.model_copy(
        update={
            "scenarios": (
                held_case.model_copy(
                    update={
                        "variants": held_case.variants.model_copy(
                            update={"en": f"{prefix} second"}
                        )
                    }
                ),
                *held.scenarios[1:],
            ),
        }
    )
    key = b"\x01" * 32
    notes = b"Synthetic adjudication record."
    with pytest.raises(ValueError, match="resolve every cross-split lexical candidate"):
        seal_portfolio_holdout(dev, held, corpus, _acceptance(dev, held), notes, key)
    first, second = sorted((dev_case.scenario_id, held_case.scenario_id))
    decision = PortfolioCandidateDecision(
        first=first, second=second, language="en", rationale="Synthetic adjudication."
    )
    approval = _acceptance(dev, held, lexical_decisions=(decision,))
    seal_portfolio_holdout(dev, held, corpus, approval, notes, key)
    with pytest.raises(ValueError, match="resolve every cross-split lexical candidate"):
        seal_portfolio_holdout(
            dev,
            held,
            corpus,
            _acceptance(dev, held, lexical_decisions=(decision, decision)),
            notes,
            key,
        )


def test_portfolio_attestation_rejects_claimed_independent_review_or_open_conflicts(
    portfolio_inputs: tuple[BenchmarkPartition, BenchmarkPartition, Bundle],
) -> None:
    dev, held, _ = portfolio_inputs
    with pytest.raises(ValidationError, match="independent_human_validation"):
        _acceptance(dev, held, independent_human_validation="complete")
    with pytest.raises(ValidationError, match="unresolved_cross_split_conflicts"):
        _acceptance(dev, held, unresolved_cross_split_conflicts=1)


def _ordered_holdout(held: BenchmarkPartition) -> BenchmarkPartition:
    queues = defaultdict(list)
    for case in held.scenarios:
        queues[case.topic, case.rubric.scenario_type].append(case)
    return held.model_copy(
        update={
            "scenarios": tuple(
                queues[slot]
                .pop(0)
                .model_copy(
                    update={
                        "scenario_id": authoring._case_id(index),
                    }
                )
                for index, slot in enumerate(authoring._SLOTS)
            )
        }
    )


def test_custody_generation_compiles_pins_and_resumes_after_rejection(
    portfolio_inputs: tuple[BenchmarkPartition, BenchmarkPartition, Bundle],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dev, _, corpus = portfolio_inputs
    monkeypatch.setattr(
        authoring, "_SLOTS", ((BenchmarkTopic.DNS, ScenarioType.STRAIGHTFORWARD),)
    )
    document = corpus.prepared["fixture-one"]
    excerpt = document.text.split("\n")[0]
    monkeypatch.setattr(
        authoring, "_source_pool", lambda *args: {"p1": (document, 1, excerpt)}
    )
    bad = authoring.Draft[authoring.AnswerDraftRubric](
        variants=_scenario("fake-proposal").variants,
        protected_literals=(),
        rubric=authoring.AnswerDraftRubric(facts=(_fact("f1", ("unknown",)),)),
    )
    good = bad.model_copy(
        update={
            "rubric": authoring.AnswerDraftRubric(facts=(_fact("f1", ("p1",)),)),
        }
    )
    model = Mock()
    model.ask.side_effect = [bad, good]
    results = []
    finished = authoring.generate_holdout(dev, corpus, model, None, results.append)
    assert finished.scenarios[0].rubric.passages[0].excerpt == excerpt
    assert finished.scenarios[0].review is None
    assert model.ask.call_count == 2 and results == [finished]
    assert model.ask.call_args.args[0].endswith(
        authoring._RETRY_GUIDANCE[authoring.RejectionReason.EVIDENCE_REFERENCE]
    )
    assert model.ask.call_args.args[1]["passages"] == {
        "p1": {"article": 1, "text": excerpt}
    }
    assert model.ask.call_args.args[-1] is type(good)
    restored = BenchmarkPartition.model_validate_json(record_bytes(finished))
    assert (
        authoring.generate_holdout(dev, corpus, model, restored, results.append)
        == finished
    )
    assert model.ask.call_count == 2
    monkeypatch.setattr(authoring, "_SLOTS", authoring._SLOTS * 2)
    mismatched = good.model_copy(
        update={
            "variants": good.variants.model_copy(
                update={"en": good.variants.en + " private-sentinel"}
            ),
            "protected_literals": ("private-sentinel",),
        }
    )
    translations = authoring.Translations(**good.variants.model_dump(exclude={"en"}))
    model.ask.side_effect = [bad, mismatched, translations, bad]
    with pytest.raises(
        authoring.LocalInferenceError,
        match=r"slot could not be filled.*\(evidence_reference=2, split_validation=2\)",
    ) as error:
        authoring.generate_holdout(dev, corpus, model, restored, results.append)
    assert error.value.reason == authoring.RejectionReason.SLOT_EXHAUSTED
    assert "unknown" not in str(error.value)
    assert "private-sentinel" not in str(error.value)
    assert model.ask.call_count == 6
    translation_call = model.ask.call_args_list[-2].args
    assert translation_call[1] == {
        "en": good.variants.en + " [[L1]]",
        "placeholders": ("[[L1]]",),
    }
    assert translation_call[2] is authoring.Translations
    assert model.ask.call_args.args[0].endswith(
        authoring._RETRY_GUIDANCE[authoring.RejectionReason.SPLIT]
    )
    assert "private-sentinel" not in model.ask.call_args.args[0]
    assert results == [finished]


def test_custody_translation_retry_keeps_english_literals_and_pinned_evidence(
    portfolio_inputs: tuple[BenchmarkPartition, BenchmarkPartition, Bundle],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dev, _, corpus = portfolio_inputs
    monkeypatch.setattr(
        authoring, "_SLOTS", ((BenchmarkTopic.DNS, ScenarioType.STRAIGHTFORWARD),)
    )
    document = corpus.prepared["fixture-one"]
    excerpt = document.text.splitlines()[0]
    pool = {"p1": (document, 1, excerpt)}
    monkeypatch.setattr(authoring, "_source_pool", Mock(return_value=pool))
    variants = PromptVariants(
        en="Why is the DNS record still cached?",
        msa="لماذا لا يزال السجل محفوظًا مؤقتًا؟",
        ar_jo="ليش السجل لسه مخزّن؟",
        ar_en_mixed="ليش السجل لسه cached؟",
    )
    draft = authoring.Draft[authoring.AnswerDraftRubric](
        variants=variants,
        protected_literals=("DNS", "DNS record"),
        rubric=authoring.AnswerDraftRubric(facts=(_fact("f1", ("p1",)),)),
    )
    model = Mock()
    model.ask.side_effect = [
        draft,
        authoring.Translations(
            msa="لماذا لا يزال [[L2]] محفوظًا مؤقتًا؟",
            ar_jo="ليش [[L2]] لسه مخزّن؟",
            ar_en_mixed="ليش [[L2]] لسه cached؟",
        ),
    ]
    checkpoint = Mock()
    finished = authoring.generate_holdout(dev, corpus, model, None, checkpoint)
    scenario = finished.scenarios[0]
    assert scenario.variants.en == variants.en
    assert scenario.protected_literals == ("DNS", "DNS record")
    assert all(
        "DNS record" in question and "[[" not in question
        for question in scenario.variants.model_dump().values()
    )
    assert scenario.rubric == authoring.compile_candidate(0, draft, pool).rubric
    assert model.ask.call_count == 2
    checkpoint.assert_called_once_with(finished)


def test_custody_multi_document_draft_requires_a_fact_from_each_article(
    portfolio_inputs: tuple[BenchmarkPartition, BenchmarkPartition, Bundle],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, _, corpus = portfolio_inputs
    monkeypatch.setattr(
        authoring, "_SLOTS", ((BenchmarkTopic.DNS, ScenarioType.MULTI_DOCUMENT),)
    )
    pool = {
        f"p{index}": (article, 1, article.text.splitlines()[0])
        for index, article in enumerate(corpus.prepared.values(), 1)
    }
    first = authoring.DraftFact(
        statement="First source establishes one step.", passage_id="p1"
    )
    second = authoring.DraftFact(
        statement="Second source establishes another step.", passage_id="p2"
    )
    draft = authoring.Draft[authoring.MultiDocumentDraftRubric](
        variants=_scenario("synthetic-multi").variants,
        protected_literals=(),
        rubric=authoring.MultiDocumentDraftRubric(
            first_article_fact=first,
            second_article_fact=second,
        ),
    )
    case = authoring.compile_candidate(0, draft, pool)
    assert tuple(fact.alternatives[0].passage_ids for fact in case.rubric.facts) == (
        ("p1",),
        ("p2",),
    )
    assert len({passage.source_span.source for passage in case.rubric.passages}) == 2
    same_source = draft.model_copy(
        update={
            "rubric": draft.rubric.model_copy(
                update={
                    "second_article_fact": second.model_copy(
                        update={"passage_id": "p1"}
                    )
                }
            )
        }
    )
    with pytest.raises(
        ValidationError, match="multi-document evidence must require distinct"
    ):
        authoring.compile_candidate(0, same_source, pool)


@pytest.mark.parametrize("kind", list(ScenarioType))
def test_ollama_authoring_schema_requires_rubric_fields(
    kind: ScenarioType, monkeypatch: pytest.MonkeyPatch
) -> None:
    model = authoring.LocalOllama()
    transport = Mock(
        return_value={
            "done": True,
            "message": {
                "content": json.dumps(
                    {
                        "variants": _scenario("synthetic").variants.model_dump(),
                        "protected_literals": [],
                        "rubric": {},
                    }
                )
            },
        }
    )
    monkeypatch.setattr(model, "_request", transport)
    with pytest.raises(authoring.LocalInferenceError) as error:
        model.ask("Synthetic", {}, authoring._DRAFT_TYPES[kind])
    assert error.value.reason == authoring.RejectionReason.OUTPUT_SCHEMA
    schema = json.loads(transport.call_args.args[1])["format"]
    ref = schema["properties"]["rubric"]["$ref"].split("/")[-1]
    assert schema["$defs"][ref]["required"]
    assert schema["$defs"][ref]["additionalProperties"] is False
    assert list(schema["$defs"]["PromptVariants"]["properties"]) == [
        "en",
        "msa",
        "ar_jo",
        "ar_en_mixed",
    ]


@pytest.mark.parametrize(
    "fault", ["platform", "account", "offline", "drive", "device", "valid"]
)
def test_custody_checks_run_before_writing(
    fault: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Model drive roots with Windows semantics for both path operands.
    monkeypatch.setattr(custody, "Path", PureWindowsPath)
    monkeypatch.setattr(
        custody,
        "os",
        SimpleNamespace(
            name="posix" if fault == "platform" else "nt", environ=custody.os.environ
        ),
    )
    identity = Mock(
        return_value="ordinary-dev" if fault == "account" else "supportiqcustody"
    )
    monkeypatch.setattr(custody, "_identity", identity)
    monkeypatch.setenv("OLLAMA_NO_CLOUD", "1")
    device = Mock(
        return_value=(
            r"\Device\Fake" if fault == "device" else r"\Device\VeraCryptVolumeX"
        ).casefold()
    )
    monkeypatch.setattr(custody, "_device", device)
    vault_directory = PureWindowsPath("X:/SupportIQHoldout")
    safe = Mock(return_value=vault_directory)
    monkeypatch.setattr(custody, "safe_path", safe)
    drive = PureWindowsPath("C:/" if fault == "drive" else "X:/")
    checkout = Mock(spec=Path)
    checkout.resolve.return_value = PureWindowsPath("C:/SupportIQ")
    if fault == "valid":
        assert (
            custody.require_custody(drive, checkout, offline_confirmed=True)
            == vault_directory
        )
        safe.assert_called_once_with(drive, custody._DIRECTORY)
    else:
        reason = {
            "platform": "dedicated Windows custody account",
            "account": "dedicated Windows custody account",
            "offline": "confirm disconnected networking",
            "drive": "drive root on a different drive",
            "device": "not a mounted VeraCrypt volume",
        }[fault]
        with pytest.raises(custody.CustodyError, match=reason):
            custody.require_custody(
                drive, checkout, offline_confirmed=fault != "offline"
            )
        safe.assert_not_called()
    if fault in {"device", "valid"}:
        device.assert_called_once_with(drive.drive)
    else:
        device.assert_not_called()
    if fault == "platform":
        identity.assert_not_called()


@pytest.mark.parametrize(
    ("status", "body", "error"),
    [
        (200, b'{"ok":true}', None),
        (302, b"{}", "non-success"),
        (200, b"x" * 262145, "safety bound"),
        (200, b"[]", "invalid response"),
        (200, b"{", "cannot read"),
    ],
)
def test_ollama_transport_is_fixed_to_loopback(
    status: int,
    body: bytes,
    error: str | None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    connection = Mock()
    connection.getresponse.return_value.status = status
    connection.getresponse.return_value.read.return_value = body
    constructor = Mock(return_value=connection)
    monkeypatch.setattr(authoring, "HTTPConnection", constructor)
    monkeypatch.setenv("OLLAMA_HOST", "https://unused.example")
    model = authoring.LocalOllama()
    if error:
        with pytest.raises(authoring.LocalInferenceError, match=error):
            model._request("/api/tags")
    else:
        assert model._request("/api/tags") == {"ok": True}
    constructor.assert_called_once_with("127.0.0.1", 11434, timeout=240)
    connection.close.assert_called_once()


def test_ollama_checks_local_model_and_rejects_invalid_or_truncated_output(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    model = authoring.LocalOllama()
    tag = {"name": "qwen3.5:4b", "size": 42, "digest": "e" * 64}
    transport = Mock(
        side_effect=[
            {"models": [{**tag, "remote_host": "unused.example"}]},
            {"models": [tag]},
            {"done": True, "done_reason": "length"},
            {"done": False, "message": {"content": "synthetic-private-text"}},
            {"done": True, "message": {"content": '{"synthetic-private-key":42}'}},
            {
                "done": True,
                "message": {"content": '{"passed":true,"reason":"synthetic"}'},
            },
        ]
    )
    monkeypatch.setattr(model, "_request", transport)
    with pytest.raises(authoring.LocalInferenceError, match="cached locally"):
        model.model_digest()
    assert model.model_digest() == "e" * 64
    for reason in (
        authoring.RejectionReason.OUTPUT_LIMIT,
        authoring.RejectionReason.RESPONSE,
        authoring.RejectionReason.OUTPUT_SCHEMA,
    ):
        with pytest.raises(authoring.LocalInferenceError) as error:
            model.ask("Synthetic", {}, authoring.Verdict)
        assert error.value.reason == reason
        assert "synthetic-private" not in str(error.value)
    assert model.ask("Synthetic", {}, authoring.Verdict).passed
    path, body = transport.call_args.args
    assert path == "/api/chat" and json.loads(body)["model"] == "qwen3.5:4b"
    assert json.loads(body)["think"] is False and "tools" not in json.loads(body)


def test_private_workflow_checks_all_groups_then_binds_review_to_saved_seal(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    portfolio_inputs: tuple[BenchmarkPartition, BenchmarkPartition, Bundle],
) -> None:
    dev, original, corpus = portfolio_inputs
    held = _ordered_holdout(original)
    assert len(held.scenarios) == 40
    assert Counter(case.rubric.scenario_type for case in held.scenarios) == {
        "straightforward": 12,
        "multi_document": 8,
        "clarification": 8,
        "unsupported_in_domain": 8,
        "out_of_domain": 4,
    }
    inputs = custody.Inputs(dev, tmp_path)
    monkeypatch.setattr(custody.Inputs, "corpus", lambda self: corpus)
    monkeypatch.setattr(custody, "token_bytes", lambda length: b"\x01" * length)
    model = Mock()
    model.model_digest.return_value = "e" * 64
    accepted = authoring.Verdict(passed=True, reason="Synthetic pass.")
    rejected = authoring.Verdict(passed=False, reason="Synthetic review flag.")

    def verdict(instruction, data, contract):
        if contract is authoring.CaseReview:
            return authoring.CaseReview(
                evidence_and_action=accepted,
                multilingual_equivalence=rejected
                if data["candidate"]["scenario_id"] == authoring._case_id(0)
                else accepted,
            )
        return accepted

    model.ask.side_effect = verdict
    with pytest.raises(FileNotFoundError):
        custody._save_validation(tmp_path, inputs, held, model)
    custody._save(tmp_path, custody._GENERATION, b"{}")
    with pytest.raises(ValueError, match="generation inputs changed"):
        custody._save_validation(tmp_path, inputs, held, model)
    custody._save(
        tmp_path, custody._GENERATION, custody._generation_record(inputs, "e" * 64)
    )
    assert custody._save_validation(tmp_path, inputs, held, model) == 1
    requests = model.ask.call_count
    assert custody._save_validation(tmp_path, inputs, held, model) == 1
    assert model.ask.call_count == requests
    report_bytes = custody._read(tmp_path, custody._CHECKS)
    validation_sha256 = sha256(report_bytes).hexdigest()
    report = json.loads(report_bytes)
    assert (
        len(report["cases"]) == 40
        and report["independent_human_validation"] == "pending"
    )
    assert (
        sum(
            len(batch["compared_ids"])
            for row in report["cases"].values()
            for batch in row["semantic_batches"]
        )
        == 40 * 60 + 40 * 39 // 2
    )
    assert all(
        row["diagnostic_context"]["articles_screened"] == 2
        for row in report["cases"].values()
        if row["diagnostic_context"]
    )
    flags = custody._open_findings(dev, held, report)
    edited = held.model_copy(update={"scenarios": tuple(reversed(held.scenarios))})
    with pytest.raises(ValueError, match="changed; validate again"):
        custody._open_findings(dev, edited, report)
    first = report["cases"][authoring._case_id(0)]
    first["semantic_batches"][0]["compared_ids"].pop()
    with pytest.raises(ValueError, match="cross-split review is incomplete"):
        custody._open_findings(dev, held, report)
    custody._save(
        tmp_path, "owner-acceptance.json", record_bytes(_acceptance(dev, held))
    )
    custody._save(
        tmp_path,
        "owner-review.json",
        json.dumps(
            {"validation_sha256": "e" * 64, "notes": "fixture", "flag_resolutions": {}}
        ).encode(),
    )
    with pytest.raises(ValueError, match="different validation record"):
        custody._seal(tmp_path, inputs, held)
    custody._save(
        tmp_path,
        "owner-review.json",
        json.dumps(
            {
                "validation_sha256": validation_sha256,
                "notes": "fixture",
                "flag_resolutions": {},
            }
        ).encode(),
    )
    with pytest.raises(ValueError, match="resolve each flagged finding"):
        custody._seal(tmp_path, inputs, held)
    custody._save(
        tmp_path,
        "owner-review.json",
        json.dumps(
            {
                "validation_sha256": validation_sha256,
                "notes": "Synthetic owner notes.",
                "flag_resolutions": {
                    flag: "Documented synthetic disposition." for flag in flags
                },
            }
        ).encode(),
    )
    seal = custody._seal(tmp_path, inputs, held)
    assert seal.independent_human_validation == "pending"
    assert custody._verify(tmp_path, inputs) == seal
    assert (tmp_path / custody._KEY).is_file()
    assert not (tmp_path / custody._ARCHIVE / custody._KEY).exists()
    assert len(custody._private_key(tmp_path)) == 32
    (tmp_path / custody._ARCHIVE / "gold-mapping.json").write_bytes(b"{}")
    with pytest.raises(ValueError, match="private archive and seal"):
        custody._verify(tmp_path, inputs)


def test_custody_entry_point_resumes_and_rejects_changed_generation_inputs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture,
    portfolio_inputs: tuple[BenchmarkPartition, BenchmarkPartition, Bundle],
) -> None:
    dev, held, corpus = portfolio_inputs
    held = _ordered_holdout(held)
    root = tmp_path / "private"
    inputs = custody.Inputs(dev, tmp_path)
    model = Mock()
    model.model_digest.return_value = "e" * 64
    model.ask.return_value = authoring.Verdict(passed=True, reason="Synthetic pass.")
    monkeypatch.setattr(custody, "require_custody", lambda *args, **kwargs: root)
    monkeypatch.setattr(custody, "_inputs", lambda checkout: inputs)
    monkeypatch.setattr(custody, "LocalOllama", lambda: model)
    monkeypatch.setattr(custody.Inputs, "corpus", lambda self: corpus)

    def generate(development, bundle, local_model, existing, checkpoint):
        assert existing is None or existing == held
        checkpoint(held)
        return held

    monkeypatch.setattr(custody, "generate_holdout", generate)
    args = ["--vault", str(tmp_path), "--offline-confirmed"]
    assert custody.main(["preflight", *args]) == 0 and not root.exists()
    assert custody.main(["validate", *args]) == 1
    assert "generate the private draft first" in capsys.readouterr().out
    assert custody.main(["generate", *args]) == 0
    assert "40 groups and 160 formulations" in capsys.readouterr().out
    assert custody.main(["generate", *args]) == 0
    model.model_digest.return_value = "f" * 64
    assert custody.main(["generate", *args]) == 1
    assert "generation inputs changed" in capsys.readouterr().out
    (root / custody._GENERATION).unlink()
    assert custody.main(["generate", *args]) == 1
    assert "no generation record" in capsys.readouterr().out
    monkeypatch.setattr(custody, "_save_validation", lambda *args: 1)
    assert custody.main(["validate", *args]) == 1
    assert "Flagged findings: 1" in capsys.readouterr().out
    seal = Mock(commitment="f" * 64)
    monkeypatch.setattr(custody, "_seal", lambda *args: seal)
    assert custody.main(["seal", *args]) == 0
    assert capsys.readouterr().out == f"Sealed portfolio commitment {seal.commitment}\n"
    (root / custody._ARCHIVE).mkdir()
    assert custody.main(["generate", *args]) == 1
    assert "sealed portfolio already exists" in capsys.readouterr().out
    monkeypatch.setattr(custody, "_verify", lambda *args: seal)
    assert custody.main(["verify", *args]) == 0
    assert (
        capsys.readouterr().out == f"Verified portfolio commitment {seal.commitment}\n"
    )


def test_custody_blocks_invalid_preflight_and_sanitizes_private_errors(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture,
) -> None:
    model = Mock()
    model.ask.return_value = authoring.Verdict(
        passed=False, reason="synthetic private row"
    )
    with pytest.raises(custody.CustodyError, match="smoke test failed"):
        custody._preflight(model)

    def invalid_input(checkout):
        raise ValueError("synthetic private row")

    monkeypatch.setattr(custody, "require_custody", lambda *args, **kwargs: tmp_path)
    monkeypatch.setattr(custody, "_inputs", invalid_input)
    assert custody.main(["preflight", "--vault", str(tmp_path)]) == 1
    assert "synthetic private row" not in capsys.readouterr().out


def test_authoring_uses_unrestricted_source_lines_and_allows_scope_cases(
    portfolio_inputs: tuple[BenchmarkPartition, BenchmarkPartition, Bundle],
) -> None:
    _, _, corpus = portfolio_inputs
    line = "Synthetic local evidence long enough for the configured source pool."
    articles = {
        ident: doc.model_copy(update={"text": line + "\n"})
        for ident, doc in corpus.prepared.items()
    }
    altered = replace(corpus, prepared=articles)
    pool = authoring._source_pool(
        altered, BenchmarkTopic.DNS, ScenarioType.MULTI_DOCUMENT, 0
    )
    assert {item[0].document_id for item in pool.values()} == articles.keys()
    assert authoring._source_pool(altered, None, ScenarioType.OUT_OF_DOMAIN, 0) == {}
    scope = authoring.Draft[ScopeRubric](
        variants=_scenario("synthetic-scope").variants,
        protected_literals=(),
        rubric=_SCOPE,
    )
    assert (
        authoring.compile_candidate(39, scope, {}).rubric.expected_action
        == WorkflowAction.ABSTAIN
    )


def test_custody_checks_the_public_development_pin_before_loading_release(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    portfolio_inputs: tuple[BenchmarkPartition, BenchmarkPartition, Bundle],
) -> None:
    dev, _, _ = portfolio_inputs
    dataset = tmp_path / custody._DEVELOPMENT
    dataset.parent.mkdir(parents=True)
    dataset.write_bytes(record_bytes(dev))
    registry = tmp_path / custody._REGISTRY
    registry.mkdir(parents=True)
    with pytest.raises(custody.CustodyError, match="active corpus differ"):
        custody._inputs(tmp_path)
    active = Mock(active=dev.corpus_release_id)
    monkeypatch.setattr(custody, "read_active", lambda directory: active)
    assert custody._inputs(tmp_path).development == dev
