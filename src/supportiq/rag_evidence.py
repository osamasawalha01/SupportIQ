"""Server-issued citations and provider-neutral semantic support contracts."""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Annotated, Literal, Protocol

from pydantic import Field, StringConstraints, TypeAdapter

from supportiq.data.chunk_models import ChunkRecord
from supportiq.generation import DraftClaim, TitledPassage
from supportiq.schemas._common import Contract, NonBlankText, RecordId
from supportiq.schemas.corpus import SourceSpan

_LINK = re.compile(r"https?\s*:\s*[/\\]|\]\s*[([]|<\s*(?:a\s|iframe\s|script\b)", re.I)


class EvidenceViolation(ValueError):
    """A draft or retrieval response crossed the verified evidence boundary."""


@dataclass(frozen=True)
class Citation:
    evidence_id: str
    chunk_id: str
    document_id: str
    release_id: str
    canonical_url: str
    source_spans: tuple[SourceSpan, ...]


@dataclass(frozen=True)
class SupportedClaim:
    text: str
    citations: tuple[Citation, ...]


class SupportingExcerpt(Contract):
    reference: RecordId
    excerpt: Annotated[NonBlankText, StringConstraints(min_length=8, max_length=160)]


class EntailedVerdict(Contract):
    claim_id: RecordId
    outcome: Literal["entailed"]
    supporting_excerpts: list[SupportingExcerpt] = Field(min_length=1, max_length=4)


class RejectedVerdict(Contract):
    claim_id: RecordId
    outcome: Literal[
        "missing_support",
        "contradicted",
        "missing_qualifier",
        "extraneous_citation",
    ]
    supporting_excerpts: list[SupportingExcerpt] = Field(max_length=0)


type SupportVerdict = EntailedVerdict | RejectedVerdict


class SupportAssessment(Contract):
    relevance: Literal["responsive", "not_responsive"]
    completeness: Literal["complete", "missing_part"]
    verdicts: list[SupportVerdict] = Field(min_length=1, max_length=6)


SUPPORT_ADAPTER = TypeAdapter(SupportAssessment)


class ClaimVerifier(Protocol):
    def verify(
        self,
        query: str,
        claims: tuple[DraftClaim, ...],
        evidence: Mapping[str, ChunkRecord],
    ) -> SupportAssessment: ...


def issue_evidence(
    packed: tuple[ChunkRecord, ...], scope: Mapping[str, ChunkRecord]
) -> dict[str, ChunkRecord]:
    issued = {}
    seen = set()
    for index, chunk in enumerate(packed, start=1):
        if scope.get(chunk.chunk_id) != chunk or chunk.chunk_id in seen:
            raise EvidenceViolation(
                "packed evidence is duplicated or outside the verified scope"
            )
        seen.add(chunk.chunk_id)
        # An unrestricted, independently sufficient passage can be cited directly.
        # The release has no runtime-approved complement map for omitted content.
        if not chunk.evidence.requires_additional_evidence:
            issued[f"e{index}"] = chunk
    return issued


def passages(evidence: Mapping[str, ChunkRecord]) -> tuple[TitledPassage, ...]:
    return tuple(
        TitledPassage(
            reference=ident,
            text=chunk.text,
            answer_eligible=True,
            title=chunk.inherited.title,
            headings=tuple(heading.title for heading in chunk.heading_path),
        )
        for ident, chunk in evidence.items()
    )


def claim_id(index: int) -> str:
    return f"c{index + 1}"


def ensure_plain_text(text: str) -> None:
    if _LINK.search(text):
        raise EvidenceViolation(
            "model text contains a link outside the citation contract"
        )


def validate_clarification(question: str, query: str) -> None:
    ensure_plain_text(question)
    if (
        not question.rstrip().endswith(("?", "؟"))
        or question.count("?") + question.count("؟") != 1
    ):
        raise EvidenceViolation("clarification must ask one question")
    if re.findall(r"\w+", question.casefold()) == re.findall(r"\w+", query.casefold()):
        raise EvidenceViolation("clarification repeats the supplied request")


def resolve_claims(
    claims: tuple[DraftClaim, ...], evidence: Mapping[str, ChunkRecord], release_id: str
) -> tuple[SupportedClaim, ...]:
    result = []
    for claim in claims:
        ensure_plain_text(claim.text)
        references = set(claim.references)
        if (
            not references
            or len(references) != len(claim.references)
            or references - evidence.keys()
        ):
            raise EvidenceViolation(
                "draft contains missing, duplicate, or unissued citations"
            )
        citations = []
        for ident in claim.references:
            chunk = evidence[ident]
            if chunk.evidence.requires_additional_evidence:
                raise EvidenceViolation(
                    "restricted evidence has no verified complement"
                )
            citations.append(
                Citation(
                    evidence_id=ident,
                    chunk_id=chunk.chunk_id,
                    document_id=chunk.document_id,
                    release_id=release_id,
                    canonical_url=str(chunk.canonical_url),
                    source_spans=tuple(
                        dict.fromkeys(mapping.source for mapping in chunk.source_map)
                    ),
                )
            )
        result.append(SupportedClaim(claim.text, tuple(citations)))
    return tuple(result)


type AnswerRejection = Literal[
    "irrelevant_answer", "incomplete_answer", "unsupported_claim"
]


def assess_support(
    assessment: SupportAssessment,
    claims: tuple[DraftClaim, ...],
    evidence: Mapping[str, ChunkRecord],
) -> AnswerRejection | None:
    expected = {claim_id(index): claim for index, claim in enumerate(claims)}
    actual = {verdict.claim_id: verdict for verdict in assessment.verdicts}
    if actual.keys() != expected.keys() or len(assessment.verdicts) != len(claims):
        raise EvidenceViolation(
            "semantic verifier returned missing, duplicate, or unknown claim IDs"
        )
    for ident, verdict in actual.items():
        if verdict.outcome != "entailed":
            continue
        refs = {quote.reference for quote in verdict.supporting_excerpts}
        if (
            refs != set(expected[ident].references)
            or len(refs) != len(verdict.supporting_excerpts)
            or not refs <= evidence.keys()
        ):
            raise EvidenceViolation(
                "semantic excerpts must match this claim's issued citations"
            )
        if any(
            quote.excerpt not in evidence[quote.reference].text
            for quote in verdict.supporting_excerpts
        ):
            raise EvidenceViolation(
                "semantic verifier excerpt does not occur in its cited evidence"
            )
    if assessment.relevance != "responsive":
        return "irrelevant_answer"
    if assessment.completeness != "complete":
        return "incomplete_answer"
    if any(verdict.outcome != "entailed" for verdict in actual.values()):
        return "unsupported_claim"
    return None
