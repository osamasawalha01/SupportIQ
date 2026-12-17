"""Paired frozen CPU replay. All packs are fixed before evaluation labels are read."""

import json
import sys
from hashlib import sha256
from pathlib import Path
from time import perf_counter_ns
from unittest.mock import Mock

import recover_sections as recovery

from supportiq.data.hybrid_baseline import _DEFAULT_ARCHIVES, load_rankings
from supportiq.data.hybrid_retrieval import fuse
from supportiq.data.reranker_candidates import saved_depth20
from supportiq.data.retrieval_context import pack_context
from supportiq.evidence_service import (
    CANDIDATE_PROFILE,
    EvidenceService,
    read_evidence_profile,
)
from supportiq.rag_evidence import issue_evidence
from supportiq.retrieval import SearchHit

OUT = Path("data/processed/section-recovery")
PROFILE = Path("config/retrieval/cloudflare-stage41-budget3000.json")
COHORT = Path("reports/generation/stage-3-5-1/frozen-plan.json")
AUDIT = Path("data/processed/retrieval-failure-audit.json")


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def write(name, value):
    path = OUT / name
    with path.open("xb") as f:
        f.write(json.dumps(value, sort_keys=True).encode())
    print(name, digest(path))


def check(service, q, hits, expected, budget):
    service.retriever.search.return_value = hits
    result = service.search(q, "offline")
    cards = result.evidence
    if (
        tuple(c.chunk_id for c in cards) != expected
        or result.release_id != service.selected.release_id
    ):
        raise ValueError("issuance mismatch")
    ranks = {h.chunk.chunk_id: i for i, h in enumerate(hits, 1)}
    packed, _, _ = pack_context(hits, budget=budget)
    for c in cards:
        x = service.scope[c.chunk_id]
        rank = ranks[c.chunk_id]
        if (
            x.evidence.requires_additional_evidence
            or c.evidence_id != f"e{packed.index(c.chunk_id) + 1}"
            or c.rank != rank
            or c.document_id != x.document_id
            or c.title != x.inherited.title
            or c.headings != tuple(h.title for h in x.heading_path)
            or c.excerpt != x.text
            or c.attribution != x.attribution
            or c.license != x.license
            or c.canonical_url != x.canonical_url
            or c.source_spans != tuple(dict.fromkeys(m.source for m in x.source_map))
            or any(s.source.commit != x.source.commit for s in c.source_spans)
        ):
            raise ValueError("invalid citation")
    tokens = sum(service.scope[k].estimated_tokens for k in expected)
    if tokens > budget:
        raise ValueError("overflow")
    return tokens, sum(len(c.source_spans) for c in cards)


def select(data, profile, budget):
    start = perf_counter_ns()
    index = recovery.Sections(data.scope)
    init = perf_counter_ns() - start
    descriptors = [
        (case.scenario_id, lang, q)
        for case in data.partition.scenarios
        for lang, q in case.variants.model_dump().items()
    ]
    service = EvidenceService(profile, data.scope, Mock(), evidence_budget=budget)
    rows = []
    for tr, (sid, lang, q) in zip(
        saved_depth20(Path.cwd(), data), descriptors, strict=True
    ):
        start = perf_counter_ns()
        hits = fuse(
            tr.lexical.hits,
            tr.dense.hits,
            k=profile.fusion_k,
            limit=profile.candidate_limit,
        )
        pack, used, _ = pack_context(hits, budget=budget)
        baseline = tuple(
            c.chunk_id
            for c in issue_evidence(
                tuple(data.scope[k] for k in pack), data.scope
            ).values()
        )
        mid = perf_counter_ns()
        result, pool = index.recover(q, baseline, budget)
        end = perf_counter_ns()
        docs = {data.scope[k].document_id for k in baseline}
        if (
            any(data.scope[k].document_id not in docs for k in (*pool, *result))
            or result[: min(8, len(baseline))] != baseline[:8]
        ):
            raise ValueError("article or prefix")
        checks = [
            check(service, q, hits, baseline, budget),
            check(
                service,
                q,
                tuple(SearchHit(data.scope[k], 1 / i) for i, k in enumerate(result, 1)),
                result,
                budget,
            ),
        ]
        rows.append(
            dict(
                id=sid,
                lang=lang,
                before=baseline,
                after=result,
                pool=pool,
                used=used,
                checks=checks,
                base_ns=mid - start,
                extra_ns=end - mid,
            )
        )
    if len(rows) != 240 or len({(r["id"], r["lang"]) for r in rows}) != 240:
        raise ValueError("population")
    write("packs.json", dict(init_ns=init, rows=rows))
    return rows


def score(rows, data):
    from supportiq.data.retrieval_evaluation import development_evidence

    plans = development_evidence(data.partition, data.bundle)
    audit = json.loads(AUDIT.read_bytes())
    reference = {(r["id"], r["lang"]): r for r in audit["rows"]}
    cohort = {
        (r["id"], r["language"])
        for r in json.loads(COHORT.read_bytes())["cases"]
        if "chunks" in r
    }
    results = []
    for r in rows:
        key = r["id"], r["lang"]
        plan = plans.get(key[0])
        if not plan:
            continue
        old = reference[key]
        left, right = (plan.score(r[s]) for s in ("before", "after"))
        if left.joint_success != old["complete"]["3000"]:
            raise ValueError("baseline mismatch")
        reason = None
        if not right.joint_success:
            if left.joint_success:
                reason = "displacement"
            elif not plan.score(r["before"] + r["pool"]).joint_success:
                reason = "article scope"
            else:
                reason = "section selection or budget"
        results.append(
            dict(
                id=key[0],
                lang=key[1],
                kind=old["kind"],
                family=old["family"],
                cohort=key in cohort,
                old=left.joint_success,
                new=right.joint_success,
                reason=reason,
                prior=old["earliest"],
                delta=right.facts_found - left.facts_found,
            )
        )
    if len(results) != 120 or sum(r["cohort"] for r in results) != 16:
        raise ValueError("evaluation")
    write("scores.json", results)


def main():
    OUT.mkdir(exist_ok=True)
    pins = {
        "runner": digest(__file__),
        "algorithm": digest(recovery.__file__),
        "profile": digest(PROFILE),
        "audit": "7073e9e8eadc2f4cbb93c342a5e7eede27270e7af384957fdef71ae3982e6752",
        "cohort": "f1865c3ba645ba5074ba06f3d639158633b7a721701445bdacd702b4beb1b503",
        "gates": "108/120 overall, 39/48 multi, 69/72 straightforward, no net language loss, no invalid citations or restricted evidence, 3000 tokens",
    }
    if sys.argv[1:] == ["freeze"]:
        write("verified-freeze.json", pins)
        return
    if (
        sys.argv[1:] != ["run"]
        or json.loads((OUT / "verified-freeze.json").read_bytes()) != pins
    ):
        raise ValueError("freeze")
    root = Path.cwd()
    profile, budget = read_evidence_profile(root, CANDIDATE_PROFILE)
    data = load_rankings(root, _DEFAULT_ARCHIVES)
    profile.verify_pins(
        data.reference["evaluation"], data.reference["method_results"]["qwen3-0.6b"]
    )
    if (budget, profile.fusion_k, profile.candidate_limit) != (3000, 60, 20):
        raise ValueError("profile")
    rows = select(data, profile, budget)
    if digest(AUDIT) != pins["audit"] or digest(COHORT) != pins["cohort"]:
        raise ValueError("audit or cohort")
    score(rows, data)


if __name__ == "__main__":
    main()
