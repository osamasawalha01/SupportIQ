"""Deterministic review buckets and one offline, metadata-only merge candidate."""

from collections import Counter, defaultdict
from collections.abc import Iterable
from datetime import UTC, timedelta
from itertools import combinations
from uuid import UUID

from supportiq.schemas.knowledge_gap import (
    IncidentMergeSuggestion,
    ObservationSignal,
    OwnerReviewContext,
    ReviewBucket,
    ReviewWindow,
)

BUCKET_VERSION = "exact-buckets-v1"
CANDIDATE_VERSION = "section-and-delivered-context-v1"
TRIAGE_CODES = frozenset(("citation_issue", "missing_detail", "irrelevant_evidence"))
type Pair = tuple[UUID, UUID]


def visible_signals(
    owner: OwnerReviewContext,
    window: ReviewWindow,
    signals: Iterable[ObservationSignal],
) -> tuple[ObservationSignal, ...]:
    """Project a current authorized snapshot. The repository must supply live rows."""
    if owner.review_domain_id != window.review_domain_id:
        raise PermissionError("review window is outside the authorized domain")
    upper = window.end_exclusive.astimezone(UTC)
    cutoff = upper - timedelta(days=30)
    unique: dict[UUID, ObservationSignal] = {}
    feedback_owners: dict[UUID, UUID] = {}
    for signal in signals:
        if signal.review_domain_id != owner.review_domain_id:
            continue
        if (
            not window.start_inclusive <= signal.observed_at < upper
            or signal.observed_at <= cutoff
        ):
            continue
        if signal.feedback_at is not None and signal.feedback_at >= upper:
            signal = signal.model_copy(
                update={"feedback": None, "feedback_at": None, "selected_section": None}
            )
        observation_id = signal.observation.observation_id
        previous = unique.setdefault(observation_id, signal)
        if previous != signal:
            raise ValueError("conflicting rows for one observation identity")
        if signal.feedback is not None:
            linked = feedback_owners.setdefault(
                signal.feedback.feedback_id, observation_id
            )
            if linked != observation_id:
                raise ValueError("conflicting ownership for one feedback identity")
    return tuple(unique[key] for key in sorted(unique))


def review_buckets(
    owner: OwnerReviewContext,
    window: ReviewWindow,
    signals: Iterable[ObservationSignal],
) -> tuple[ReviewBucket, ...]:
    counts = Counter()
    for signal in visible_signals(owner, window, signals):
        record = signal.observation
        prefix = (record.release_id, record.profile_sha256)
        if record.unanswered_reason is not None:
            counts[prefix + ("no_evidence", None, None, record.unanswered_reason)] += 1
        if signal.feedback is not None:
            kind = "shared_source" if signal.selected_section else "unanchored_feedback"
            counts[
                prefix + (kind, signal.selected_section, signal.feedback.code, None)
            ] += 1
    return tuple(
        ReviewBucket(
            schema_version=1,
            window=window,
            rule_version=BUCKET_VERSION,
            release_id=release,
            profile_sha256=profile,
            kind=kind,
            section=section,
            feedback_code=feedback,
            unanswered_reason=reason,
            observation_count=count,
        )
        for (release, profile, kind, section, feedback, reason), count in counts.items()
    )


def incident_suggestions(
    owner: OwnerReviewContext,
    window: ReviewWindow,
    signals: Iterable[ObservationSignal],
) -> tuple[tuple[IncidentMergeSuggestion, ...], dict[Pair, str]]:
    """Offline-only comparison. Compare pairs within a verified document and runtime identity."""
    documents = defaultdict(list)
    for signal in visible_signals(owner, window, signals):
        if signal.selected_section is None:
            continue
        record = signal.observation
        key = (
            record.release_id,
            record.profile_sha256,
            signal.selected_section.document_id,
            signal.selected_section.source_revision,
        )
        documents[key].append(signal)
    suggestions = []
    abstentions: dict[Pair, str] = {}
    for (release, profile, _, _), signals_in_document in documents.items():
        for left, right in combinations(signals_in_document, 2):
            pair = (left.observation.observation_id, right.observation.observation_id)
            if left.selected_section != right.selected_section:
                abstentions[pair] = "different_sections"
            elif (
                left.feedback.code != right.feedback.code
                or left.feedback.code not in TRIAGE_CODES
            ):
                abstentions[pair] = "incompatible_feedback"
            elif left.feedback.citation != right.feedback.citation or frozenset(
                left.observation.citations
            ) != frozenset(right.observation.citations):
                abstentions[pair] = "different_delivered_context"
            else:
                suggestions.append(
                    IncidentMergeSuggestion(
                        schema_version=1,
                        review_domain_id=owner.review_domain_id,
                        release_id=release,
                        profile_sha256=profile,
                        rule_version=CANDIDATE_VERSION,
                        observation_ids=pair,
                        matched_section=left.selected_section,
                    )
                )
    return tuple(suggestions), abstentions
