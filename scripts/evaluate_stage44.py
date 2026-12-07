"""Reproduce the frozen offline Stage 4.4 comparison."""

import argparse
import json
from collections import Counter, defaultdict
from datetime import UTC, datetime
from hashlib import sha256
from itertools import combinations
from pathlib import Path
from uuid import UUID

from supportiq.knowledge_gap import (
    BUCKET_VERSION,
    CANDIDATE_VERSION,
    incident_suggestions,
    review_buckets,
)
from supportiq.schemas.knowledge_gap import OwnerReviewContext, ReviewWindow
from supportiq.schemas.knowledge_gap_evaluation import (
    EvaluationFreeze,
    FixtureReferences,
    FixtureSignals,
)

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures/stage44"
RULE = ROOT / "src/supportiq/knowledge_gap.py"


def digest(content):
    return sha256(content).hexdigest()


def write(path, value):
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(value, sort_keys=True, indent=2) + "\n")


def load():
    signals = (FIXTURES / "signals.json").read_bytes()
    references = (FIXTURES / "evaluation-only/reference-labels.json").read_bytes()
    manifest = (FIXTURES / "evaluation-only/freeze.json").read_bytes()
    contract = EvaluationFreeze.model_validate_json(manifest)
    if (digest(signals), digest(references)) != (
        contract.signals_sha256,
        contract.references_sha256,
    ):
        raise ValueError("frozen dataset checksum mismatch")
    observations = FixtureSignals.model_validate_json(signals).observations
    labels = FixtureReferences.model_validate_json(references).labels
    rows = {s.observation.observation_id: s for s in observations}
    references_by_id = {label.observation_id: label for label in labels}
    families = {
        item.family_id: (item.split, item.stratum) for item in contract.family_split
    }
    if (
        len(rows) != 120
        or len(references_by_id) != 120
        or rows.keys() != references_by_id.keys()
    ):
        raise ValueError("frozen dataset identities do not agree")
    if len(families) != len(contract.family_split) or any(
        families.get(label.family_id) != (label.split, label.stratum)
        for label in labels
    ):
        raise ValueError("frozen family split does not agree")
    return rows, labels, contract, digest(manifest)


def context(domain):
    owner = OwnerReviewContext(
        schema_version=1, owner_id=UUID(int=1), review_domain_id=domain
    )
    window = ReviewWindow(
        schema_version=1,
        review_domain_id=domain,
        start_inclusive=datetime(2026, 11, 1, tzinfo=UTC),
        end_exclusive=datetime(2026, 11, 20, tzinfo=UTC),
    )
    return owner, window


def identity(signal):
    return (
        signal.review_domain_id,
        signal.observation.release_id,
        signal.observation.profile_sha256,
    )


def evaluate(rows, labels, contract, split):
    chosen = {label.observation_id: label for label in labels if label.split == split}
    signals = tuple(rows[key] for key in chosen)
    truth = {
        (a, b)
        for a, b in combinations(sorted(chosen), 2)
        if chosen[a].merge_eligible
        and chosen[b].merge_eligible
        and chosen[a].incident_id is not None
        and chosen[a].incident_id == chosen[b].incident_id
        and identity(rows[a]) == identity(rows[b])
    }
    if len(truth) != {"development": 24, "acceptance": 48}[split]:
        raise ValueError("reference eligible pair denominator changed")

    buckets = Counter()
    proposals = set()
    abstentions = {}
    for domain in sorted({s.review_domain_id for s in signals}):
        owner, window = context(domain)
        buckets.update(b.kind for b in review_buckets(owner, window, signals))
        suggestions, skipped = incident_suggestions(owner, window, signals)
        proposals.update(s.observation_ids for s in suggestions)
        abstentions.update(skipped)

    signatures = defaultdict(list)
    for signal in signals:
        if signal.selected_section and signal.feedback:
            record = signal.observation
            key = (
                identity(signal),
                record.language,
                signal.selected_section,
                signal.feedback.code,
                signal.feedback.citation,
                record.citations,
            )
            signatures[key].append(record.observation_id)
    conflicting = [
        members
        for members in signatures.values()
        if len(members) > 1
        and (
            len({chosen[key].incident_id for key in members}) > 1
            or any(chosen[key].incident_id is None for key in members)
        )
    ]

    def metrics(pairs, skipped):
        if any(identity(rows[a]) != identity(rows[b]) for a, b in pairs):
            raise ValueError("cross-boundary merge proposal")
        correct, false, missed = pairs & truth, pairs - truth, truth - pairs
        precision = len(correct) / len(pairs) if pairs else None
        recall = len(correct) / len(truth)
        represented = {chosen[a].incident_id for a, _ in correct}
        controls = {
            key
            for pair in pairs
            for key in pair
            if chosen[key].stratum == "abstention_control"
        }
        families = {}
        for family in sorted({label.family_id for label in chosen.values()}):
            families[family] = {
                "true_pairs": sum(chosen[a].family_id == family for a, _ in truth),
                "correct_pairs": sum(chosen[a].family_id == family for a, _ in correct),
                "missed_pairs": sum(chosen[a].family_id == family for a, _ in missed),
                "false_pairs_touching_family": sum(
                    family in (chosen[a].family_id, chosen[b].family_id)
                    for a, b in false
                ),
            }
        gates = {
            "precision": precision is not None
            and precision >= contract.minimum_merge_precision,
            "eligible_recall": recall >= contract.minimum_eligible_pair_recall,
            "minimum_pairs": len(pairs) >= contract.minimum_proposed_pairs,
            "minimum_true_families": len(represented)
            >= contract.minimum_represented_true_families,
            "no_control_rows": not controls,
        }
        return {
            "proposed": len(pairs),
            "correct": len(correct),
            "false": len(false),
            "reference_eligible_true_pairs": len(truth),
            "missed": len(missed),
            "precision": precision,
            "recall": recall,
            "explicit_abstentions": len(skipped),
            "abstained_eligible_true_pairs": len(truth.intersection(skipped)),
            "abstention_reasons": dict(Counter(skipped.values())),
            "represented_true_families": len(represented),
            "control_rows_proposed": len(controls),
            "by_family": families,
            "gates": gates,
            "all_gates_passed": all(gates.values()),
        }

    return {
        "split": split,
        "observations": len(signals),
        "label_provenance": dict(
            Counter(label.provenance for label in chosen.values())
        ),
        "review_buckets": {
            "version": BUCKET_VERSION,
            "counts": dict(buckets),
            "manual_merge_baseline": metrics(set(), {}),
        },
        "metadata_candidate": {
            "version": CANDIDATE_VERSION,
            **metrics(proposals, abstentions),
        },
        "conflicting_signal_signatures": len(conflicting),
        "observations_in_conflicting_signatures": sum(map(len, conflicting)),
        "families_in_conflicting_signatures": sorted(
            {chosen[key].family_id for members in conflicting for key in members}
        ),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("split", choices=("development", "acceptance"))
    parser.add_argument("--freeze", required=True, type=Path)
    parser.add_argument("--report", required=True, type=Path)
    args = parser.parse_args()
    rows, labels, contract, fixture_digest = load()
    identity_fields = {
        "dataset_freeze_sha256": fixture_digest,
        "grouping_sha256": digest(RULE.read_bytes()),
        "evaluator_sha256": digest(Path(__file__).read_bytes()),
        "candidate_version": CANDIDATE_VERSION,
    }
    if args.split == "acceptance":
        frozen = json.loads(args.freeze.read_bytes())
        if any(frozen.get(key) != value for key, value in identity_fields.items()):
            raise ValueError(
                "algorithm, evaluator, or data changed after development freeze"
            )
    result = evaluate(rows, labels, contract, args.split)
    write(args.report, {**identity_fields, **result})
    if args.split == "development":
        write(
            args.freeze,
            {
                **identity_fields,
                "development_report_sha256": digest(args.report.read_bytes()),
            },
        )


if __name__ == "__main__":
    main()
