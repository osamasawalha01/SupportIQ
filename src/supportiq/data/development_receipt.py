"""Deterministic metrics for a replay of verified development rankings."""

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from supportiq.rag_evidence import issue_evidence
from supportiq.retrieval import SearchHit
from supportiq.schemas.benchmark_v2 import ScenarioType

from .chunk_models import ChunkRecord
from .retrieval_context import pack_context, result_digest
from .retrieval_evaluation import EvidencePlan

LANGUAGES = ("en", "msa", "ar_jo", "ar_en_mixed")
SCORER_VERSION = "issued-required-source-evidence-v1"


@dataclass(frozen=True)
class Observation:
    scenario_id: str
    language: str
    scenario_type: ScenarioType
    issued_ids: tuple[str, ...]
    complete_evidence: bool | None


def observe_ranked(
    scenario_id: str,
    language: str,
    scenario_type: ScenarioType,
    hits: Sequence[SearchHit],
    scope: Mapping[str, ChunkRecord],
    plan: EvidencePlan | None,
    budget: int,
) -> Observation:
    packed, _, _ = pack_context(hits, budget=budget)
    issued = issue_evidence(tuple(scope[ident] for ident in packed), scope)
    ids = tuple(chunk.chunk_id for chunk in issued.values())
    return Observation(
        scenario_id,
        language,
        scenario_type,
        ids,
        None if plan is None else plan.score(ids).joint_success,
    )


def summarize(
    rows: Sequence[Observation], expected: Mapping[tuple[str, str], ScenarioType]
) -> dict:
    keyed = {(row.scenario_id, row.language): row for row in rows}
    if len(keyed) != len(rows) or keyed.keys() != expected.keys():
        raise ValueError(
            "replay does not contain each expected formulation exactly once"
        )
    ordered = [keyed[key] for key in sorted(expected)]
    for row in ordered:
        kind = expected[row.scenario_id, row.language]
        answerable = kind in {ScenarioType.STRAIGHTFORWARD, ScenarioType.MULTI_DOCUMENT}
        if row.scenario_type != kind or answerable != (
            row.complete_evidence is not None
        ):
            raise ValueError("replay outcome does not agree with the frozen rubric")

    def counts(group: Sequence[Observation]) -> dict:
        scored = [row for row in group if row.complete_evidence is not None]
        return {
            "formulations": len(group),
            "evidence_found": sum(bool(row.issued_ids) for row in group),
            "no_eligible_evidence": sum(not row.issued_ids for row in group),
            "complete_evidence": {
                "numerator": sum(row.complete_evidence is True for row in scored),
                "denominator": len(scored),
            },
        }

    return {
        "overall": counts(ordered),
        "by_language": {
            label: counts([row for row in ordered if row.language == label])
            for label in LANGUAGES
        },
        "by_scenario_type": {
            kind.value: counts([row for row in ordered if row.scenario_type == kind])
            for kind in ScenarioType
        },
        "issued_passages": sum(len(row.issued_ids) for row in ordered),
        "evidence_count_distribution": dict(
            sorted(Counter(str(len(row.issued_ids)) for row in ordered).items())
        ),
        "outcomes_sha256": result_digest(
            [
                (
                    row.scenario_id,
                    row.language,
                    row.scenario_type,
                    row.issued_ids,
                    row.complete_evidence,
                )
                for row in ordered
            ]
        ),
    }
