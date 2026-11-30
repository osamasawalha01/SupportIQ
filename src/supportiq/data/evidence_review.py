"""Bind reviewed exclusions to their pinned locations."""

from typing import Literal

from pydantic import Field

from supportiq.schemas._common import Contract, GitCommit, NonBlankText, VersionedRecord

from .acquisition_io import AcquisitionError
from .preprocess_models import EvidenceRestriction

type ReviewKey = tuple[str, int, int, str]


class ExclusionReview(Contract):
    path: NonBlankText
    start_line: int = Field(strict=True, ge=1)
    end_line: int = Field(strict=True, ge=1)
    kind: NonBlankText
    impact: Literal["decorative", "supplementary", "support_critical"]
    rationale: NonBlankText

    @property
    def key(self) -> ReviewKey:
        return self.path, self.start_line, self.end_line, self.kind


class EvidenceReview(VersionedRecord):
    snapshot_id: NonBlankText
    upstream_commit: GitCommit
    exclusions: tuple[ExclusionReview, ...]


def review_index(
    review: EvidenceReview, snapshot_id: str, upstream_commit: str
) -> dict[ReviewKey, ExclusionReview]:
    if (review.snapshot_id, review.upstream_commit) != (snapshot_id, upstream_commit):
        raise AcquisitionError("evidence review does not match the pinned snapshot")
    entries = {entry.key: entry for entry in review.exclusions}
    if len(entries) != len(review.exclusions):
        raise AcquisitionError("duplicate evidence review location")
    return entries


def annotate_issues(
    issues: list[dict],
    entries: dict[ReviewKey, ExclusionReview] | None,
    used: set[ReviewKey],
) -> tuple[EvidenceRestriction, ...]:
    restrictions = []
    for issue in issues:
        if issue["disposition"] == "retained":
            continue
        source = issue["source"]
        key = (
            source["source"]["path"],
            source["start_line"],
            source["end_line"],
            issue["kind"],
        )
        entry = None
        if entries is not None and issue["disposition"] == "excluded":
            entry = entries.get(key)
            if entry is None:
                raise AcquisitionError(f"unreviewed exclusion at {key}")
        if entry is not None:
            used.add(key)
        impact = entry.impact if entry else "unreviewed"
        reason = (
            entry.rationale
            if entry
            else "The source content requires review before use as answer evidence."
        )
        issue.update(
            evidence_impact=impact,
            review_rationale=reason,
            requires_additional_evidence=impact in {"support_critical", "unreviewed"},
        )
        if issue["requires_additional_evidence"]:
            restrictions.append(
                EvidenceRestriction.model_validate(
                    {"source": source, "kind": issue["kind"], "reason": reason}
                )
            )
    return tuple(restrictions)
