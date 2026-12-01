"""Private single-owner seal for the explicitly approved portfolio protocol."""

from collections import Counter
from dataclasses import asdict, dataclass, field
from datetime import date
from hashlib import sha256
from hmac import compare_digest, digest
from typing import Annotated, Literal

from pydantic import Field

from supportiq.schemas._common import SHA256, Contract, NonBlankText, RecordId
from supportiq.schemas.benchmark import BenchmarkSplit
from supportiq.schemas.benchmark_v2 import (
    BenchmarkPartition,
    BenchmarkTopic,
    CorpusReleaseId,
    ScenarioType,
)

from .benchmark_validation import (
    lexical_candidates,
    map_partition_evidence,
    validate_split_isolation,
)
from .preprocess import _json
from .release_models import Bundle, record_bytes

_DOMAIN = b"SupportIQ portfolio single-owner holdout v1\0"
_IN_SCOPE_TYPES = (
    ScenarioType.STRAIGHTFORWARD,
    ScenarioType.MULTI_DOCUMENT,
    ScenarioType.CLARIFICATION,
    ScenarioType.UNSUPPORTED_IN_DOMAIN,
)
_TOPIC_ALLOCATION = {
    BenchmarkTopic.DNS: (3, 2, 2, 1),
    BenchmarkTopic.SSL_TLS: (3, 1, 2, 2),
    BenchmarkTopic.HTTP_ORIGIN: (2, 2, 1, 2),
    BenchmarkTopic.CDN_CACHING: (1, 1, 1, 1),
    BenchmarkTopic.SECURITY_WAF: (2, 1, 1, 1),
    BenchmarkTopic.GENERAL_DIAGNOSTICS: (1, 1, 1, 1),
}


class PortfolioCandidateDecision(Contract):
    first: RecordId
    second: RecordId
    language: Literal["en", "msa", "ar_jo", "ar_en_mixed"]
    rationale: NonBlankText


class PortfolioAcceptance(Contract):
    """Owner attestation on the exact bytes reviewed with offline AI assistance."""

    schema_version: Annotated[int, Field(strict=True, ge=1, le=1)]
    accepted_on: date
    development_sha256: SHA256
    held_out_sha256: SHA256
    review_method: Literal["ai_assisted_owner_acceptance"]
    independent_human_validation: Literal["pending"]
    technical_evidence_checked: Literal[True]
    multilingual_equivalence_checked: Literal[True]
    unsupported_labels_checked: Literal[True]
    cross_split_semantic_screen_complete: Literal[True]
    unresolved_cross_split_conflicts: Annotated[int, Field(strict=True, ge=0, le=0)]
    lexical_decisions: tuple[PortfolioCandidateDecision, ...] = ()


class PortfolioChecksums(Contract):
    """Keep these checksums in custody with the files they describe."""

    development: SHA256
    held_out: SHA256
    evidence_mapping: SHA256
    validation_record: SHA256
    owner_acceptance: SHA256


class PortfolioHoldoutSeal(Contract):
    """The opaque commitment is the sole seal value exported from custody."""

    schema_version: Annotated[int, Field(strict=True, ge=1, le=1)]
    policy: Literal["portfolio_single_owner"]
    benchmark_version: RecordId
    corpus_release_id: CorpusReleaseId
    independent_human_validation: Literal["pending"]
    commitment: SHA256


@dataclass(frozen=True)
class PortfolioPackage:
    seal: PortfolioHoldoutSeal
    checksums: PortfolioChecksums = field(repr=False)
    evidence_mapping: bytes = field(repr=False)


def _sha(content: bytes) -> str:
    return sha256(content).hexdigest()


def _validate_acceptance(
    development: BenchmarkPartition,
    held_out: BenchmarkPartition,
    acceptance: PortfolioAcceptance,
    development_digest: str,
    held_out_digest: str,
) -> None:
    if (acceptance.development_sha256, acceptance.held_out_sha256) != (
        development_digest,
        held_out_digest,
    ):
        raise ValueError("portfolio acceptance names different partitions")
    dev_ids = {scenario.scenario_id for scenario in development.scenarios}
    cross_split = {
        (match.first, match.second, match.language)
        for match in lexical_candidates(development, held_out)
        if (match.first in dev_ids) != (match.second in dev_ids)
    }
    decisions = {
        (row.first, row.second, row.language) for row in acceptance.lexical_decisions
    }
    if decisions != cross_split or len(decisions) != len(acceptance.lexical_decisions):
        raise ValueError(
            "portfolio acceptance must resolve every cross-split lexical candidate"
        )


def seal_portfolio_holdout(
    development: BenchmarkPartition,
    held_out: BenchmarkPartition,
    verified_corpus: Bundle,
    acceptance: PortfolioAcceptance,
    validation_record: bytes,
    private_key: bytes,
) -> PortfolioPackage:
    """Use only in custody with a verified release and the owner's private review."""
    if held_out.split != BenchmarkSplit.HELD_OUT or len(private_key) != 32:
        raise ValueError(
            "portfolio sealing requires a held-out partition and a private 32-byte key"
        )
    if any(scenario.review is not None for scenario in held_out.scenarios):
        raise ValueError(
            "portfolio sealing requires independent held-out review to remain pending"
        )
    if not validation_record.strip():
        raise ValueError("portfolio sealing requires a private validation record")
    validate_split_isolation(development, held_out)
    development.validate_structure()
    held_out.validate_structure()
    actual = Counter(
        (case.topic, case.rubric.scenario_type) for case in held_out.scenarios
    )
    if any(
        tuple(actual[topic, scenario_type] for scenario_type in _IN_SCOPE_TYPES)
        != counts
        for topic, counts in _TOPIC_ALLOCATION.items()
    ):
        raise ValueError("portfolio holdout differs from approved topic allocation")
    development_digest = _sha(record_bytes(development))
    held_out_digest = _sha(record_bytes(held_out))
    _validate_acceptance(
        development, held_out, acceptance, development_digest, held_out_digest
    )

    map_partition_evidence(development, verified_corpus)
    mapped = map_partition_evidence(held_out, verified_corpus)
    evidence_mapping = _json(
        {
            "schema_version": 1,
            "benchmark_version": held_out.benchmark_version,
            "corpus_release_id": held_out.corpus_release_id,
            "passages": {
                scenario_id: {
                    passage_id: asdict(row) for passage_id, row in passages.items()
                }
                for scenario_id, passages in mapped.items()
            },
        }
    )
    checksums = PortfolioChecksums(
        development=development_digest,
        held_out=held_out_digest,
        evidence_mapping=_sha(evidence_mapping),
        validation_record=_sha(validation_record),
        owner_acceptance=_sha(record_bytes(acceptance)),
    )
    header = {
        "schema_version": 1,
        "policy": "portfolio_single_owner",
        "benchmark_version": held_out.benchmark_version,
        "corpus_release_id": held_out.corpus_release_id,
        "independent_human_validation": "pending",
    }
    payload = _json({**header, "checksums": checksums.model_dump(mode="json")})
    commitment = digest(private_key, _DOMAIN + payload, "sha256").hex()
    return PortfolioPackage(
        PortfolioHoldoutSeal(**header, commitment=commitment),
        checksums,
        evidence_mapping,
    )


def verify_portfolio_holdout_seal(
    development: BenchmarkPartition,
    held_out: BenchmarkPartition,
    verified_corpus: Bundle,
    acceptance: PortfolioAcceptance,
    validation_record: bytes,
    private_key: bytes,
    archive: PortfolioPackage,
) -> None:
    """Verify the saved private package and opaque commitment against current inputs."""
    expected = seal_portfolio_holdout(
        development,
        held_out,
        verified_corpus,
        acceptance,
        validation_record,
        private_key,
    )
    if (
        archive.checksums != expected.checksums
        or _sha(archive.evidence_mapping) != expected.checksums.evidence_mapping
        or archive.seal.model_dump(exclude={"commitment"})
        != expected.seal.model_dump(exclude={"commitment"})
        or not compare_digest(archive.seal.commitment, expected.seal.commitment)
    ):
        raise ValueError(
            "portfolio holdout does not match its private archive and seal"
        )
