from datetime import date
from hashlib import sha256

import pytest
from pydantic import ValidationError

from supportiq.data.benchmark_validation import (
    lexical_candidates,
    map_partition_evidence,
    seal_holdout,
    validate_split_isolation,
    verify_holdout_seal,
)
from supportiq.data.chunk_structure import ChunkSizing
from supportiq.data.chunking import ArticleChunker
from supportiq.data.enrichment_models import EnrichedDocument, TypeDecision
from supportiq.data.preprocess_models import (
    EvidenceRestriction,
    OutputSpan,
    PreparedDocument,
)
from supportiq.data.release_models import Bundle, ReleaseManifest
from supportiq.schemas.benchmark import BenchmarkSplit, PromptVariants
from supportiq.schemas.benchmark_v2 import (
    AnswerRubric,
    BenchmarkPartition,
    BenchmarkTopic,
    ClarifyRubric,
    Complement,
    EvidenceOption,
    GoldPassage,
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
