"""Freeze selection and evidence before the Stage 3.5.1 draft comparison."""

import json
from hashlib import sha256
from itertools import product
from pathlib import Path

from diagnose_qwen8b_development import inputs
from diagnose_separated_grounding import DRAFT, DRAFT_ADAPTER
from profile_grounded_rag import LANGUAGES, public_cases

from supportiq.data.retrieval_evaluation import development_evidence

OUT = Path("data/processed/stage3.5.1/reproduction")
PRIOR = Path("reports/generation/stage-3-2/qwen8b-capability-plan.json")
QUOTAS = {
    "out_of_domain": 1,
    "unsupported_in_domain": 1,
    "clarification": 2,
    "multi_document": 2,
    "straightforward": 2,
}


def sufficient(plan, chunks, budget):
    eligible = []
    for options in product(*plan.facts):
        ids = tuple(
            sorted(
                {
                    ident
                    for option in options
                    for passage in option
                    for ident in plan.owners[passage]
                }
            )
        )
        evidence = tuple(chunks[ident] for ident in ids)
        cost = sum(chunk.estimated_tokens for chunk in evidence)
        if cost <= budget and not any(
            c.evidence.requires_additional_evidence for c in evidence
        ):
            eligible.append((cost, ids))
    return min(eligible)[1] if eligible else ()


def main():
    partition, bundle, baseline, selected, selected_bytes, _ = inputs()
    prior = {
        (row["id"], row["language"]) for row in json.loads(PRIOR.read_bytes())["cases"]
    }
    prior.update((case.scenario_id, lang) for case, lang, _ in public_cases(partition))
    prior_scenarios = {ident for ident, _ in prior}
    used_families = {
        case.family_id
        for case in partition.scenarios
        if case.scenario_id in prior_scenarios
    }
    plans = development_evidence(partition, bundle)
    scopes = {
        chunk.chunk_id: chunk
        for collection in bundle.chunks.values()
        for chunk in collection
    }
    fixed = {
        ident: sufficient(plan, scopes, selected.estimated_token_budget)
        for ident, plan in plans.items()
    }
    slots = [
        (kind, language)
        for kind, count in QUOTAS.items()
        for language in LANGUAGES
        for _ in range(count)
    ]
    candidates = []
    for kind, language in slots:
        eligible = [
            case
            for case in partition.scenarios
            if case.rubric.scenario_type == kind
            and (case.scenario_id, language) not in prior
            and (case.scenario_id not in fixed or fixed[case.scenario_id])
        ]
        eligible.sort(
            key=lambda case: (
                case.family_id in used_families,
                sha256(f"stage351:{language}:{case.scenario_id}".encode()).hexdigest(),
            )
        )
        candidates.append(eligible)

    def allocate(index, used):
        if index == len(slots):
            return []
        for case in candidates[index]:
            if case.family_id not in used:
                remaining = allocate(index + 1, used | {case.family_id})
                if remaining is not None:
                    return [case, *remaining]
        return None

    selection = allocate(0, set())
    if selection is None:
        raise ValueError(
            "cannot freeze the approved allocations with distinct scenario families"
        )
    rows = []
    for (kind, language), case in zip(slots, selection, strict=True):
        row = {
            "id": case.scenario_id,
            "family": case.family_id,
            "language": language,
            "type": kind,
        }
        if case.scenario_id in fixed:
            row["chunks"] = fixed[case.scenario_id]
        rows.append(row)
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "frozen-plan.json").open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(
            {
                "benchmark_sha256": baseline.benchmark_sha256,
                "release_id": selected.release_id,
                "retrieval_sha256": sha256(selected_bytes).hexdigest(),
                "draft_contract_sha256": sha256(
                    (
                        DRAFT + json.dumps(DRAFT_ADAPTER.json_schema(), sort_keys=True)
                    ).encode()
                ).hexdigest(),
                "review_rule": "All required rubric facts must be responsive, correct and supported by the cited passages. "
                "Each material claim needs valid contributing evidence IDs. Score missing, invalid or "
                "partial drafts as unsuccessful. Score language fidelity separately on the matched pair. "
                "Pass 13/16 correct overall, 7/8 multi-document, no invalid IDs and no material language regression.",
                "draft_count": 16,
                "cases": rows,
            },
            stream,
            indent=2,
        )
        stream.write("\n")
    print(
        "Froze",
        len(rows),
        "development formulations and",
        sum("chunks" in row for row in rows),
        "draft fixtures",
    )


if __name__ == "__main__":
    main()
