"""Deterministic split, custody, and source-evidence checks for benchmark v2."""

import json
import re
from bisect import bisect_right
from collections.abc import Iterable
from dataclasses import dataclass
from hmac import compare_digest, digest
from itertools import combinations
from pathlib import Path
from unicodedata import normalize

from supportiq.schemas.benchmark import BenchmarkSplit
from supportiq.schemas.benchmark_v2 import (
    AnswerRubric,
    BenchmarkPartition,
    GoldPassage,
    HoldoutSeal,
)
from supportiq.schemas.corpus import SourceSpan

from .chunk_models import ChunkRecord
from .enrichment_models import line_sources
from .preprocess_models import PreparedDocument
from .release_models import Bundle, record_bytes


def _prompt_key(prompt: str) -> str:
    return " ".join(normalize("NFKC", prompt).casefold().split())


def _validate_groups(partitions: Iterable[BenchmarkPartition]) -> None:
    scenario_ids = set()
    families = {}
    prompts = {}
    for partition in partitions:
        for scenario in partition.scenarios:
            ident = scenario.scenario_id
            if ident in scenario_ids:
                raise ValueError(f"duplicate scenario ID: {ident}")
            scenario_ids.add(ident)
            if (
                families.setdefault(scenario.family_id, partition.split)
                != partition.split
            ):
                raise ValueError(
                    f"scenario family crosses partitions: {scenario.family_id}"
                )
            for language, text in scenario.variants.model_dump().items():
                key = _prompt_key(text)
                if key in prompts:
                    raise ValueError(
                        f"duplicate formulation: {ident}/{language} and {prompts[key]}"
                    )
                prompts[key] = f"{ident}/{language}"
                for literal in scenario.protected_literals:
                    if literal not in text:
                        raise ValueError(
                            f"protected literal changed: {ident}/{language}"
                        )


def validate_split_isolation(
    development: BenchmarkPartition, held_out: BenchmarkPartition | None = None
) -> None:
    """With one input, development checks have no access to the private partition."""
    if development.split != BenchmarkSplit.DEVELOPMENT:
        raise ValueError("expected a development partition")
    partitions = [development]
    if held_out is not None:
        if held_out.split != BenchmarkSplit.HELD_OUT or (
            held_out.benchmark_version,
            held_out.corpus_release_id,
        ) != (development.benchmark_version, development.corpus_release_id):
            raise ValueError(
                "expected a held-out partition of the same benchmark and corpus"
            )
        partitions.append(held_out)
    _validate_groups(partitions)


def load_development_partition(path: Path) -> BenchmarkPartition:
    """Load one explicitly selected development file with safe diagnostics."""
    try:
        payload = json.loads(path.read_bytes())
    except (OSError, ValueError):
        raise ValueError("cannot read development benchmark") from None
    if (
        not isinstance(payload, dict)
        or payload.get("split") != BenchmarkSplit.DEVELOPMENT
    ):
        raise ValueError("development input must be a development partition")
    try:
        partition = BenchmarkPartition.model_validate(payload)
        partition.validate_structure()
        validate_split_isolation(partition)
    except ValueError:
        raise ValueError("development benchmark failed validation") from None
    return partition


@dataclass(frozen=True)
class DuplicateCandidate:
    first: str
    second: str
    language: str
    similarity: float


def lexical_candidates(*partitions: BenchmarkPartition) -> list[DuplicateCandidate]:
    """Flag same-language word-bigram overlap for private reviewer adjudication."""
    by_language: dict[str, list[tuple[str, set[tuple[str, str]]]]] = {}
    for partition in partitions:
        for scenario in partition.scenarios:
            for language, text in scenario.variants.model_dump().items():
                words = re.findall(r"\w+", _prompt_key(text))
                pairs = set(zip(words, words[1:]))
                if pairs:
                    by_language.setdefault(language, []).append(
                        (scenario.scenario_id, pairs)
                    )
    matches = []
    for language, entries in sorted(by_language.items()):
        for (first_id, first), (second_id, second) in combinations(sorted(entries), 2):
            common = len(first & second)
            total = len(first | second)
            if common * 10 >= total * 7:
                matches.append(
                    DuplicateCandidate(first_id, second_id, language, common / total)
                )
    return matches


def seal_holdout(held_out: BenchmarkPartition, private_key: bytes) -> HoldoutSeal:
    if held_out.split != BenchmarkSplit.HELD_OUT or len(private_key) != 32:
        raise ValueError(
            "sealing requires a held-out partition and a private 32-byte key"
        )
    held_out.validate_final()
    _validate_groups([held_out])
    commitment = digest(
        private_key,
        b"SupportIQ benchmark held-out v2\0" + record_bytes(held_out),
        "sha256",
    ).hex()
    return HoldoutSeal(
        schema_version=2,
        benchmark_version=held_out.benchmark_version,
        corpus_release_id=held_out.corpus_release_id,
        commitment=commitment,
    )


def verify_holdout_seal(
    held_out: BenchmarkPartition, private_key: bytes, seal: HoldoutSeal
) -> None:
    expected = seal_holdout(held_out, private_key)
    if (seal.benchmark_version, seal.corpus_release_id) != (
        expected.benchmark_version,
        expected.corpus_release_id,
    ) or not compare_digest(seal.commitment, expected.commitment):
        raise ValueError("held-out partition does not match its seal")


@dataclass(frozen=True)
class PassageMapping:
    prepared_start: int
    prepared_end: int
    core_chunk_ids: tuple[str, ...]


def _covers(origins: list[SourceSpan], target: SourceSpan) -> bool:
    cursor = target.start_line
    previous_start = target.start_line
    for span in origins:
        if (
            span.source != target.source
            or span.start_line < previous_start
            or span.start_line > cursor
            or span.end_line > target.end_line
        ):
            return False
        cursor = max(cursor, span.end_line + 1)
        previous_start = span.start_line
    return cursor == target.end_line + 1


def _map_passage(
    passage: GoldPassage, article: PreparedDocument, chunks: list[ChunkRecord]
) -> PassageMapping:
    if passage.canonical_url != article.canonical_url:
        raise ValueError(
            f"gold passage uses the wrong canonical article: {passage.passage_id}"
        )
    offsets = [0, *(match.end() for match in re.finditer("\n", article.text))]
    origins = line_sources(article)
    matches = []
    start = article.text.find(passage.excerpt)
    while start >= 0:
        end = start + len(passage.excerpt)
        first, last = bisect_right(offsets, start), bisect_right(offsets, end - 1)
        if _covers(
            [origins[line] for line in range(first, last + 1)], passage.source_span
        ):
            matches.append((start, end))
        start = article.text.find(passage.excerpt, start + 1)
    if len(matches) != 1:
        raise ValueError(
            f"gold passage does not resolve uniquely: {passage.passage_id}"
        )
    start, end = matches[0]
    cursor = start
    owners = []
    for chunk in chunks:
        core = chunk.core_range
        if core.end <= start:
            continue
        if core.start > cursor:
            break
        owners.append(chunk.chunk_id)
        cursor = core.end
        if cursor >= end:
            return PassageMapping(start, end, tuple(owners))
    raise ValueError(f"gold passage is incomplete in chunk cores: {passage.passage_id}")


def _map_rubric(rubric: AnswerRubric, bundle: Bundle) -> dict[str, PassageMapping]:
    passages = {passage.passage_id: passage for passage in rubric.passages}
    mapped = {}
    restricted = set()
    for ident, passage in passages.items():
        article = bundle.prepared.get(passage.document_id)
        if article is None:
            raise ValueError(f"gold passage names an absent article: {ident}")
        if not article.exclusions_reviewed:
            raise ValueError(f"gold passage has an unreviewed evidence policy: {ident}")
        if article.requires_additional_evidence:
            restricted.add(ident)
        mapped[ident] = _map_passage(
            passage, article, bundle.chunks[passage.document_id]
        )

    for fact in rubric.facts:
        for option in fact.alternatives:
            requirements = {entry.restricted_passage for entry in option.complements}
            blocked = restricted.intersection(option.passage_ids)
            if requirements != blocked:
                raise ValueError(
                    f"every restricted passage needs an explicit complement: {fact.fact_id}"
                )
            for entry in option.complements:
                claimed = passages[entry.restricted_passage]
                for ident in entry.supporting_passages:
                    support = passages[ident]
                    if support.source_span.source == claimed.source_span.source:
                        raise ValueError(
                            f"complement must originate in independent unrestricted evidence: {fact.fact_id}"
                        )
    return mapped


def map_partition_evidence(
    partition: BenchmarkPartition,
    authoring: Bundle,
    *,
    alternative: Bundle | None = None,
) -> dict[str, dict[str, PassageMapping]]:
    """Map approved source evidence against independently verified release bundles."""
    if partition.corpus_release_id != authoring.manifest.release_id:
        raise ValueError("partition does not name the authoring corpus release")
    bundle = authoring
    if alternative is not None:
        if (
            alternative.manifest.acquisition_sha256
            != authoring.manifest.acquisition_sha256
            or alternative.prepared != authoring.prepared
        ):
            raise ValueError(
                "alternative chunking must preserve the verified acquisition and prepared records"
            )
        bundle = alternative
    return {
        scenario.scenario_id: _map_rubric(scenario.rubric, bundle)
        for scenario in partition.scenarios
        if isinstance(scenario.rubric, AnswerRubric)
    }
