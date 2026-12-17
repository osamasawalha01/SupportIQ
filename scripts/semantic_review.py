"""Build offline development fixtures and a separate reviewer-only document."""

import json
from hashlib import sha256
from pathlib import Path

from diagnose_qwen8b_development import inputs

from supportiq.generation import DraftClaim
from supportiq.ollama_diagnostic import (
    SelectionAssessment,
    excerpt_catalog,
    resolve_selections,
)
from supportiq.rag_evidence import assess_support, issue_evidence, resolve_claims

ROOT = Path("data/processed")
REPORTS = Path("reports/generation")
# (arm, frozen index, expected answer pass, diagnostic focus)
PAIRS = [
    ("control", 5, False, "c1 cites bypass description instead of rule order"),
    ("candidate", 5, False, "c2 makes DYNAMIC proof of bypass"),
    ("control", 3, False, "English for MSA; client identity and uncertainty missing"),
    ("candidate", 3, False, "missing client identity and causal uncertainty"),
    (
        "candidate",
        7,
        False,
        "malformed mixed term and overexclusive certificate options",
    ),
    ("control", 7, True, "DNS and TLS limits supported; English on mixed request"),
    ("candidate", 1, False, "c3 adds unsupported cf-ray processing impact"),
    ("candidate", 9, True, "explains direct browser trust boundary"),
    ("candidate", 10, False, "missing mode-specific listener; repeated advice"),
    ("candidate", 12, False, "misses separate uploads and overstates Enterprise cap"),
    ("control", 12, True, "smaller separate requests; formal Arabic"),
    ("candidate", 13, True, "rejects deduplication by Ray ID; formal Arabic"),
    ("control", 0, False, "missing origin timer start and response-header end"),
    ("candidate", 2, False, "right ports but missing rule interaction"),
]


def read(path, expected=None):
    data = path.read_bytes()
    if expected and sha256(data).hexdigest() != expected:
        raise ValueError(path)
    return json.loads(data)


def build():
    partition, bundle, _, config, _, _ = inputs()
    scope = {c.chunk_id: c for group in bundle.chunks.values() for c in group}
    cases = {c.scenario_id: c for c in partition.scenarios}
    records = {}

    def add(key, question, ids, claims, expected, reason, saved=None):
        issued = {k: scope[v] for k, v in ids.items()}
        if any(c.evidence.requires_additional_evidence for c in issued.values()):
            raise ValueError("restricted")
        draft = tuple(DraftClaim.model_validate(c) for c in claims)
        resolve_claims(draft, issued, config.release_id)
        selected = {}
        verdict = (saved or {}).get("assessment")
        if verdict:
            _, catalog = excerpt_catalog(issued)
            assessment = resolve_selections(
                SelectionAssessment.model_validate(verdict), catalog
            )
            if assess_support(assessment, draft, issued) != saved["rejection"]:
                raise ValueError("decision changed")
            selected = {
                s: catalog[s].excerpt
                for v in verdict["verdicts"]
                for s in v["supporting_ids"]
            }
        refs = dict.fromkeys(k for c in draft for k in c.references)
        # Grade the answer independently of the verifier's chosen witness.
        # Ownership failures have no persisted semantic verdict to score.
        dns = key in {"qwen8b-fixed-0", "qwen8b-task-0"}
        if dns:
            reason = "correct DNS answer; chosen excerpt omits the IP returned"
        records[key] = dict(
            question=question,
            claims=claims,
            issued=ids,
            cited={k: issued[k].text for k in refs},
            selected=selected,
            sources={
                k: dict(
                    url=str(issued[k].canonical_url),
                    spans=[
                        m.source.model_dump(mode="json") for m in issued[k].source_map
                    ],
                )
                for k in refs
            },
            expected_answer_pass=None if "ownership" in reason else expected or dns,
            expected_selected_support=(expected and not dns if selected else None),
            expected_claim_supported=(
                not key.endswith("-fixed-2") if "-fixed-" in key else None
            ),
            focus=reason,
            assessment=verdict,
            decision=(saved["rejection"] or "answer") if verdict else None,
            error=(saved or {}).get("detail"),
        )

    def inventory(keys):
        evidence = issue_evidence(tuple(scope[k] for k in keys), scope)
        if len(evidence) != len(keys):
            raise ValueError("inventory mismatch")
        return {k: c.chunk_id for k, c in evidence.items()}

    plan = read(
        REPORTS / "stage-3-5-1/frozen-plan.json",
        "f1865c3ba645ba5074ba06f3d639158633b7a721701445bdacd702b4beb1b503",
    )
    frozen = [r for r in plan["cases"] if "chunks" in r]
    arms = {
        "control": read(
            ROOT / "stage3.5.1/control.json",
            "7f09375f9bc1b6e47674cf69a8607b49e0504b24ba73c262042bd8268031ba97",
        ),
        "candidate": read(
            ROOT / "question-parts/candidate.json",
            "5d78efc138597c567dc45b2e82aec1d04ef62a2c1d70a4790e39755184bbbecc",
        ),
    }
    for arm, i, expected, reason in PAIRS:
        case = frozen[i]
        row = arms[arm]["rows"][i]
        if (row["id"], row["language"]) != (case["id"], case["language"]):
            raise ValueError("case")
        add(
            f"{arm}-{i}",
            getattr(cases[row["id"]].variants, row["language"]),
            inventory(case["chunks"]),
            row["claims"],
            expected,
            reason,
        )

    history = REPORTS / "stage-3-2"
    summary = read(history / "separated-grounding-summary.json")
    fixture = read(
        Path("tests/fixtures/stage_3_2_components.json"), summary["fixture_sha256"]
    )
    controls = read(
        Path("tests/fixtures/stage_3_2_verifier_controls.json"),
        summary["controls_sha256"],
    )
    for model in ["qwen8b", "ministral"]:
        report = read(
            ROOT / f"stage3.2/stage32-separated-{model}-focused.json",
            summary["models"][model]["raw_report_sha256"],
        )
        for i, (item, saved) in enumerate(
            zip(controls, report["controls"], strict=True)
        ):
            case = fixture["cases"][i]
            if case["id"] != item["case"] or item["type"] != saved["type"]:
                raise ValueError("unpaired control")
            ids = inventory([fixture["sources"][s] for s in case["evidence"]])
            add(
                f"{model}-fixed-{i}",
                case["question"],
                ids,
                [{"text": item["claim"], "references": [item["reference"]]}],
                i < 2,
                item["type"],
                saved,
            )
            row = report["rows"][i]
            if row["outcome"] == "answer":
                if row["id"] != case["id"]:
                    raise ValueError("unpaired answer")
                ok = row["id"] in summary["models"][model]["exact_excerpt_supported"]
                add(
                    f"{model}-task-{i}",
                    case["question"],
                    ids,
                    row["draft"]["claims"],
                    ok,
                    "supported" if ok else "correct answer, unrelated chosen excerpt",
                    row,
                )
    probes = read(history / "qwen8b-capability-summary.json")
    for mode in ["normal", "oracle"]:
        data = read(
            ROOT / f"stage3.2/stage32-qwen8b-capability-{mode}.json",
            probes["arms"][mode]["raw_report_sha256"],
        )
        for row in data["rows"]:
            if "draft" not in row:
                continue
            reason = {
                "dns-delegated-record": "missing child edit, unrelated excerpts",
                "cache-unchanged-etag": "c2 substitutes during TTL for stale revalidation",
            }
            add(
                mode + "-" + row["id"],
                getattr(cases[row["id"]].variants, row["language"]),
                row["issued"],
                row["draft"]["claims"],
                False,
                reason.get(row["id"], "failed excerpt ownership; no semantic grade"),
                row,
            )
    return records, scope, config.release_id


# Only the rendered Markdown is for reviewers. Never distribute the key with it.
PACKET = [
    "candidate-13",
    "control-5",
    "qwen8b-task-0",
    "candidate-3",
    "oracle-cache-unchanged-etag",
    "candidate-9",
    "candidate-5",
    "control-3",
    "candidate-7",
    "control-0",
]


def main():
    records, scope, release = build()
    lines = [
        "# Support answer review",
        "",
        "Development samples · Review each independently before comparing notes. "
        "Read the full cited passages and check any nominated excerpts separately. "
        "Use only the supplied sources and the customer's observations. "
        "Judge technical correctness separately from language. Mark uncertain items for discussion.",
        "",
        "Record your reviewer code, language qualifications and date. "
        "For each claim give supported / contradicted / insufficient, contributing references, "
        "and the decisive source line or phrase. Flag irrelevant citations, missing conditions, "
        "unsupported advice and incorrect technical literals. Assess language, dialect and naturalness. "
        "Give an overall pass only for complete, responsive, supported answers. Record confidence and rationale.",
        "",
        f"Corpus `{release}`. Cloudflare documentation, CC BY 4.0, prepared excerpts. "
        "[License](https://creativecommons.org/licenses/by/4.0/)",
        "",
    ]
    for i, key in enumerate(PACKET, 1):
        row = records[key]
        lines.extend([f"## R{i:02d}", "", row["question"], ""])
        for j, c in enumerate(row["claims"], 1):
            lines.extend([f"{j}. {c['text']} ({', '.join(c['references'])})", ""])
        for ref, text in row["cited"].items():
            chunk = scope[row["issued"][ref]]
            sources = dict.fromkeys(m.source for m in chunk.source_map)
            links = " ".join(
                f"[{s.start_line}–{s.end_line}](https://github.com/cloudflare/cloudflare-docs/blob/{s.source.commit}/{s.source.path}#L{s.start_line}-L{s.end_line})"
                for s in sources
            )
            if "`````" in text:
                raise ValueError("unsafe fence")
            lines.extend(
                [
                    f"**{ref}** · [Cloudflare]({chunk.canonical_url}) · {links}",
                    "",
                    "`````text",
                    text,
                    "`````",
                    "",
                ]
            )
        for ref, text in row["selected"].items():
            lines.extend(
                [f"Nominated excerpt {ref}", "", "`````text", text, "`````", ""]
            )
        lines.extend(
            [
                "**Review**  Claims / citations / omissions / language / overall / confidence and rationale",
                "",
            ]
        )
    folder = ROOT / "semantic-review"
    folder.mkdir(exist_ok=True)
    for name, text in [
        ("review.md", "\n".join(lines)),
        (
            "fixtures.json",
            json.dumps(
                dict(
                    release=release,
                    labels="AI-assisted development only",
                    packet_order=PACKET,
                    records=records,
                ),
                ensure_ascii=False,
                indent=2,
            ),
        ),
    ]:
        path = folder / name
        if path.exists() and path.read_bytes() != text.encode():
            raise ValueError("preserve existing review")
        if not path.exists():
            with path.open("xb") as stream:
                stream.write(text.encode())
        print(name, sha256(path.read_bytes()).hexdigest())
    print(len(records), sum(bool(r["assessment"]) for r in records.values()))


if __name__ == "__main__":
    main()
