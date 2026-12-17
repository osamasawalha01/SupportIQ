"""Frozen CPU development replay. No encoder, generator or external services."""

import json
import sys
import tracemalloc
from hashlib import sha256
from pathlib import Path
from time import perf_counter_ns

import source_clauses as composer

from supportiq.data.hybrid_baseline import _DEFAULT_ARCHIVES, load_rankings
from supportiq.data.hybrid_retrieval import fuse
from supportiq.data.reranker_candidates import saved_depth20
from supportiq.data.retrieval_context import pack_context
from supportiq.data.retrieval_evaluation import development_evidence
from supportiq.evidence_service import CANDIDATE_PROFILE, read_evidence_profile
from supportiq.rag_evidence import issue_evidence, resolve_claims

GROUPS = [
    "http-origin-refused",
    "http-upload-request-size",
    "http-read-timeout-measurement",
    "dns-wildcard-tls-depth",
    "tls-pending-stage",
    "http-edge-queue-log-field",
    "scope-home-wifi-printer",
]
# New prompts only. Reuse the indicated group's pack in that language.
TRANSFER = [
    (
        0,
        "en",
        "After a restart Cloudflare says 521. What does it mean and what should I check first?",
    ),
    (1, "msa", "كيف أرفع ملفاً على أجزاء بعد ظهور 413 عبر البروكسي؟"),
    (
        2,
        "ar_jo",
        "طلعلي 524، شو المهلة الافتراضية وليش عداد الوقت أطول من شغل التطبيق؟",
    ),
    (
        3,
        "ar_en_mixed",
        "مع full setup و wildcard، هل اسم بمستويين بشتغل عليه Universal SSL ولا بس DNS؟",
    ),
    (4, "en", "My new edge certificate seems stuck. Which detail would help?"),
    (0, "ar_jo", "مرحبا!"),
    (1, "en", "Our codebase has 413 files. Can you write a sorting script?"),
    (2, "msa", "هل يوجد حقل سجلات يبين اسم الموظف الذي عالج الخطأ 524؟"),
]
OUT = Path("data/processed/clause-study")


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def main():
    identity = {
        "composer": digest(composer.__file__),
        "runner": digest(__file__),
        "groups": GROUPS,
        "transfer": TRANSFER,
        "gates": "13/16 full, 7/8 multi, 3/4 each language, 4/4 useful, 0/8 false, zero unsupported or integrity violations. Grade all requested conditions and actions using original development rubrics. Only complete supported natural answers count. Transfer: four complete answers, useful clarification, greeting, two abstentions. Report separately.",
        "profile": digest("config/retrieval/cloudflare-stage41-budget3000.json"),
    }
    if (
        identity["composer"]
        != "0c6ccb4ec77423a1e517611fe445db3e50250b56253d229c2e476f76e53d2906"
    ):
        raise ValueError("composer changed")
    frozen = json.dumps(identity, sort_keys=True).encode()
    OUT.mkdir(exist_ok=True)
    path = OUT / "evaluation-freeze.json"
    if sys.argv[1:] == ["freeze"]:
        with path.open("xb") as stream:
            stream.write(frozen)
        print(digest(path))
        return
    if (
        sys.argv[1:] != ["run"]
        or path.read_bytes() != frozen
        or (OUT / "rows.json").exists()
    ):
        raise ValueError("freeze or output")
    root = Path.cwd()
    selected, budget = read_evidence_profile(root, CANDIDATE_PROFILE)
    data = load_rankings(root, _DEFAULT_ARCHIVES)
    selected.verify_pins(
        data.reference["evaluation"], data.reference["method_results"]["qwen3-0.6b"]
    )
    cases = data.partition.scenarios
    fam = {c.family_id for c in cases if c.scenario_id in GROUPS}
    if len(fam) != 7 or sum(c.family_id in fam for c in cases) != 7 or budget != 3000:
        raise ValueError("family or profile")
    if (
        any(
            x[0] not in data.scope
            or data.scope[x[0]].evidence.requires_additional_evidence
            for x in composer.CLAUSES
        )
        or composer.STATUS not in data.scope
    ):
        raise ValueError("source")
    descriptors = [
        (c.scenario_id, lang, q)
        for c in cases
        for lang, q in c.variants.model_dump().items()
    ]
    packs = {}
    jobs = []
    for trace, (key, lang, text) in zip(
        saved_depth20(root, data), descriptors, strict=True
    ):
        if key not in GROUPS:
            continue
        hits = fuse(
            trace.lexical.hits,
            trace.dense.hits,
            k=selected.fusion_k,
            limit=selected.candidate_limit,
        )
        ids, _, _ = pack_context(hits, budget=budget)
        ev = issue_evidence(tuple(data.scope[i] for i in ids), data.scope)
        packs[key, lang] = ev
        jobs.append((key, lang, text))
    if len(packs) != 28:
        raise ValueError("incomplete")
    jobs.extend((GROUPS[i], lang, q) for i, lang, q in TRANSFER)
    rows = []
    for i, (key, lang, text) in enumerate(jobs):
        ev = packs[key, lang]
        tracemalloc.start()
        start = perf_counter_ns()
        draft = composer.compose(text, ev, selected.release_id)
        elapsed = perf_counter_ns() - start
        peak = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        cited = []
        if isinstance(draft, str):
            result = dict(outcome="greeting", text=draft)
        else:
            result = draft.model_dump(mode="json")
            for claim in resolve_claims(tuple(draft.claims), ev, selected.release_id):
                for citation in claim.citations:
                    if (
                        not citation.source_spans
                        or citation.chunk_id != ev[citation.evidence_id].chunk_id
                    ):
                        raise ValueError("provenance")
                    cited.append(citation.chunk_id)
        rows.append(
            dict(
                group=key,
                language=lang,
                transfer=i >= 28,
                ns=elapsed,
                peak=peak,
                issued={k: c.chunk_id for k, c in ev.items()},
                cited=cited,
                result=result,
            )
        )
    plans = development_evidence(data.partition, data.bundle)
    for row in rows[:28]:
        if plan := plans.get(row["group"]):
            row["joint"] = (
                plan.score(tuple(dict.fromkeys(row["cited"]))).joint_success
                if row["cited"]
                else False
            )
    with (OUT / "rows.json").open("x", encoding="utf8") as stream:
        json.dump(rows, stream, ensure_ascii=False)
    print(digest(OUT / "rows.json"))


if __name__ == "__main__":
    main()
