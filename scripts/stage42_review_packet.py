"""Prepare a blind review packet for the seven Stage 4.2 priority cases."""

import argparse
import json
import re
from hashlib import sha256
from pathlib import Path

from supportiq.data.benchmark_validation import map_partition_evidence
from supportiq.data.release_models import regular_file
from supportiq.data.retrieval_baseline import BaselineConfig, load_inputs
from supportiq.evidence_contracts import pinned_source_url
from supportiq.schemas.benchmark_v2 import AnswerRubric

PRIORITIES = (
    (
        "http-read-timeout-measurement",
        "Which timing boundaries are necessary to answer the user's question?",
    ),
    (
        "tls-origin-client-auth",
        "Is an explicit distinction between the handshake failure and its cause necessary?",
    ),
    (
        "waf-rewritten-path-current-skip",
        "Which match and Skip conditions must an operator see explicitly? Check Jordanian register.",
    ),
    (
        "dns-signed-delegation-move",
        "Does each formulation identify the exact assigned nameserver set for the zone?",
    ),
    (
        "tls-direct-origin-ca",
        "What can the evidence establish about the code the user saw in this incident?",
    ),
    (
        "http-idle-websocket",
        "Does the requested change need the idle-close explanation? Check MSA separately.",
    ),
    (
        "http-upload-request-size",
        "Separate the split-upload action from any assertions about plans or limits. Check Jordanian register.",
    ),
)


def raw_excerpt(root, span):
    source = regular_file(root, span.source.path).read_bytes()
    if sha256(source).hexdigest() != span.source.sha256:
        raise ValueError("raw reviewer evidence does not match its pinned checksum")
    lines = source.decode("utf-8").splitlines()
    if span.end_line > len(lines):
        raise ValueError("reviewer evidence range exceeds the pinned source")
    return "\n".join(lines[span.start_line - 1 : span.end_line])


def fenced(value):
    longest = max((len(part) for part in re.findall(r"`+", value)), default=0)
    fence = "`" * max(3, longest + 1)
    return f"{fence}text\n{value}\n{fence}"


def case_material(case, focus, raw_root):
    rubric = case.rubric
    if not isinstance(rubric, AnswerRubric):
        raise ValueError("a priority case is missing its answerable rubric")
    variants = case.variants.model_dump()
    doc = [
        f"## {case.scenario_id}",
        "",
        f"Scenario type: `{rubric.scenario_type}`. Expected action: `{rubric.expected_action}`.",
        "",
        f"Review focus. {focus}",
        "",
        "### Questions",
        "",
    ]
    for lang, query in variants.items():
        doc.extend([f"**{lang}**", "", fenced(query), ""])
    doc.extend(["### Frozen required facts and evidence rules", ""])
    for fact in rubric.facts:
        doc.append(f"- **{fact.fact_id}** {fact.statement}")
        for option in fact.alternatives:
            ids = ", ".join(option.passage_ids)
            doc.append(f"  - Joint evidence IDs `{ids}`")
            for complement in option.complements:
                supports = ", ".join(complement.supporting_passages)
                doc.append(
                    f"    - `{complement.restricted_passage}` requires `{supports}`. {complement.rationale}"
                )
    doc.extend(["", "### Pinned evidence", ""])
    for passage in rubric.passages:
        span = passage.source_span
        doc.extend(
            [
                f"#### {passage.passage_id}",
                "",
                f"`{span.source.path}:{span.start_line}–{span.end_line}` · SHA-256 `{span.source.sha256}`",
                "",
                f"[Pinned upstream range]({pinned_source_url(span)}) · [Canonical Cloudflare page]({passage.canonical_url})",
                "",
                "**Raw MDX at the pinned range**",
                "",
                fenced(raw_excerpt(raw_root, span)),
                "",
                "**Exact prepared evidence used by the scorer**",
                "",
                fenced(passage.excerpt),
                "",
            ]
        )
    form = {
        "scenario_id": case.scenario_id,
        "status": "pending",
        "rubric_disposition": None,
        "facts": {
            fact.fact_id: {
                "required": None,
                "supported": None,
                "evidence_ids": [],
                "rationale": None,
            }
            for fact in rubric.facts
        },
        "language": {
            lang: {"equivalent": None, "register_appropriate": None, "rationale": None}
            for lang in variants
        },
        "case_rationale": None,
    }
    return doc, form


def write_packet(root, output):
    config = BaselineConfig.model_validate_json(
        regular_file(root, "config/retrieval/cloudflare-bm25.json").read_bytes()
    )
    partition, bundle = load_inputs(root, config)
    mappings = map_partition_evidence(partition, bundle)
    cases = {case.scenario_id: case for case in partition.scenarios}
    revision, snapshot = bundle.manifest.upstream_commit, bundle.manifest.snapshot_id
    raw_root = root / "data/raw/cloudflare" / revision / snapshot
    doc = [
        "# SupportIQ independent development review packet",
        "",
        "Review the supplied questions and source evidence before comparing your decisions with any prior outputs. "
        "This packet contains only frozen public synthetic development scenarios and their source evidence.",
        "",
        f"- Benchmark `{partition.benchmark_version}` · `{config.benchmark_sha256}`",
        f"- Corpus release `{bundle.manifest.release_id}`",
        f"- Upstream Cloudflare revision `{revision}`",
        "- Seven scenarios and 28 language formulations. Review status: pending.",
        "",
        "## Reviewer instructions",
        "",
        "1. Review each required fact for necessity, technical accuracy, and support from at least one complete evidence option. "
        "Passages within an option are joint. When a complement is listed it must be present.",
        "2. An answer is fully correct only if it addresses the original request, includes every material fact and qualifier, "
        "adds no material error, and cites sufficient pinned evidence. Accept technically equivalent wording. "
        "A source can support an error code as a possibility without establishing the specific code observed in an incident.",
        "3. Compare all four formulations for equivalent intent, conditions, and identifiers. Judge the requested language and register separately. "
        "Keep public examples and technical literals intact.",
        "4. Fill the separate template privately. Use retain, clarify, or change_proposed for rubric disposition. "
        "Use true, false, or null for factual and language judgments. Explain disagreement or uncertainty and cite passage IDs. "
        "A proposed edit does not alter the frozen rubric. Record your reviewer identifier and date only after review.",
        "",
    ]
    form = {
        "schema_version": 1,
        "benchmark_sha256": config.benchmark_sha256,
        "release_id": bundle.manifest.release_id,
        "reviewer_id": None,
        "review_date": None,
        "cases": [],
    }
    for ident, focus in PRIORITIES:
        case = cases[ident]
        if ident not in mappings:
            raise ValueError(
                "priority case does not resolve against the frozen release"
            )
        lines, entry = case_material(case, focus, raw_root)
        doc.extend(lines)
        form["cases"].append(entry)
    output.mkdir(parents=True, exist_ok=False)
    (output / "review-packet.md").write_text(
        "\n".join(doc), encoding="utf-8", newline="\n"
    )
    (output / "adjudication-template.json").write_text(
        json.dumps(form, indent=2) + "\n", encoding="utf-8", newline="\n"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    write_packet(Path.cwd(), args.output)


if __name__ == "__main__":
    main()
