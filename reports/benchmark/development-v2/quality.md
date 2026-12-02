# Stage 1.8.2 development benchmark validation

The owner-accepted development version `cloudflare-v2.0.0` contains **60 synthetic scenario groups, 48 scenario families, and 240 formulations**. Every group contains English, Modern Standard Arabic, Jordanian Arabic and mixed Arabic–English prompts. [Versioned dataset](../../../data/benchmark/cloudflare-development-v2.0.0.json) · [Review worksheet](review-worksheet.md)

The development version is pinned to active release `cf-1c3060114ded4dc19eb6b2240709aaaabf5e3796b3094a4b8064d084284b9249` and upstream commit `be75601da344ef0b015d0c3b6d31b97b26f684cd`. The canonical partition SHA-256 is `c683082a8b5bb5cac31a913f326667d7d564d2760c802bcf860467c7dd3b44d4`. It is computed from the validated partition, with sorted JSON keys and one trailing LF. [Corpus manifest](../../../data/manifests/cloudflare-expanded.release.json)

## Owner acceptance and outstanding validation

On December 1, 2026, the project owner accepted all 60 development scenarios based on the completed AI-assisted technical, multilingual, and scenario-family review. No scenarios were excluded or rejected. The owner reported that time constraints prevented an independent manual review. The acceptance is recorded as benchmark metadata. Individual v2 review fields remain null and `validate_final()` continues to enforce the independent human review gate. The owner deferred Stage 1.8.3 on December 2, 2026. Held-out construction, cross-split leakage verification, sealing, and independent human validation remain incomplete. Use the 60 groups and their 240 formulations for development experiments and label the results accordingly. [Structured review status](gold-mapping.json) · [Decision D014](../../../docs/DECISIONS.md#stage-18-closeout)

## Allocation

| Topic | Straightforward | Multi-document | Clarification | Unsupported |
| --- | ---: | ---: | ---: | ---: |
| DNS | 4 | 3 | 3 | 2 |
| SSL/TLS | 4 | 2 | 3 | 2 |
| HTTP and origin | 4 | 3 | 2 | 3 |
| CDN and cache | 2 | 2 | 1 | 2 |
| Security and WAF | 2 | 1 | 2 | 2 |
| General diagnostics | 2 | 1 | 1 | 1 |
| **In-domain total** | **18** | **12** | **12** | **12** |

The six out-of-domain groups have no technical topic. The two abstention types distinguish gaps in this pinned corpus from requests outside Cloudflare technical support. The clarification cases name the missing detail, the goal of asking, and the decision that depends on it.

## Corrections and verification

- The WAF rewrite case distinguishes the current rewritten URI from the raw original value supplied by the scenario trace. The old-path check against the current URI fails and triggers no action. A matching raw-path comparison would execute the configured current-ruleset-only Skip, leaving the separate managed phase in place. The trace supplies the value of the raw field because the pinned excerpts document rewrite order and Skip scope.
- The 521 rubric now cites the origin service responsiveness, error log and blocking checks, plus the explicit requirement to listen on the port for the selected SSL/TLS mode.
- Across 30 answerable groups, all **61 gold passages** for 46 facts mapped uniquely to their pinned sources and one core owner each. They draw on 43 articles with reviewed, unrestricted evidence policies. Three facts have alternative evidence and 15 evidence options require multiple passages. [Gold mapping](gold-mapping.json)
- For all 12 proposed unsupported cases, the AI-assisted correction pass screened 152 prepared articles and read **25 closest pinned passages**. The ledger records what each passage establishes and the specific inference it cannot support. For example, generic request-header forwarding does not settle who generates `100 Continue`, and incoming IXFR support supplies no outgoing journal guarantee. The corrected prompts avoid presupposing an outgoing journal or a purge response ID. These judgments apply to the pinned release and need independent technical review. [Unsupported coverage ledger](unsupported-coverage.json)
- The correction comparison preserved all scenario IDs, family IDs, types, topic assignments and corpus identity. Schema, development-only isolation, duplicate formulations and **312 literal checks** passed. **21 targeted tests passed** at closeout. The previously measured v2 branch coverage of 96.88% applies to the unchanged implementation. [Protocol](../../../docs/STAGE_1_8_1_BENCHMARK_PROTOCOL.md)

The correction pass compared the proposed evidence with neighboring sections to see whether one document could answer both parts. In particular, the pending-nameserver article warns about stale DS records, so that case now asks exactly what the DS must match. The visitor-redirect article mentions mixed content, so its case now asks for the explicit resource availability check. The timeout case asks for the documented default duration as well as the separate timing boundary.

| Multi-document scenario | Complementary source requirements |
| --- | --- |
| `dns-web-mail-cutover` | General proxy and DNS response behavior plus the mail-specific SMTP boundary. |
| `dns-wildcard-tls-depth` | Wildcard DNS reach plus Universal SSL coverage for deeper names in full setup. |
| `dns-signed-delegation-move` | Ways to verify the published parent delegation plus what the DS hash must match when the KSK differs. |
| `tls-origin-client-auth` | The link implicated by a 525 plus the client certificate purpose of Authenticated Origin Pulls. |
| `tls-redirect-versus-rewrite` | Visitor redirect behavior plus the resource reachability check before a URL rewrite. |
| `http-read-timeout-measurement` | Which timer expired and its default duration, plus where Origin Analytics starts and stops measuring. |
| `http-client-port-vs-origin-port` | A visitor-facing HTTPS port supported by the proxy plus Origin Rules merging for the backend destination. |
| `http-branded-gateway-response` | Branding that can accompany an origin error plus the machine-readable source header for a Cloudflare-generated error. |
| `cache-key-tag-purge` | Why default query-string cache keys create variants plus how a shared tag invalidates the associated objects. |
| `cache-bypass-rule-order` | Which rule wins a conflicting cache setting plus what a DYNAMIC status can mean for that rule. |
| `waf-rewritten-path-current-skip` | Rewrite order and condition matching plus the scope of the selected Skip if the rule matches. |
| `diag-entry-vs-processing-hop` | Where traffic enters compared with where it is processed plus what repeated MTR measurements add. |

## Family and language review

The four formulations of a case are paired observations. Ten scenario families contain multiple groups. The 240 formulations and 60 groups therefore cannot be treated as statistically independent samples. Report per-language results on the same groups and account for the 48 families when estimating uncertainty.

The correction pass removed scope giveaways such as “has no hosting or networking” and “has no Cloudflare services.” It also revised Arabic wording where terms or sentence patterns sounded unnatural. The word-bigram screen returned zero candidate pairs at the protocol's 0.70 threshold. Independent reviewers still need to judge intent overlap, dialect and code-switching naturalness, factual sufficiency of all answerable rubrics, and the 12 proposed unsupported labels. Cross-split review belongs to the custody workflow if Stage 1.8.3 resumes. [Review worksheet](review-worksheet.md)

## Reproduce the validation

From the repository root, use the account that can read the protected local release. The command validates the accepted development version, compares the recorded gold mapping and confirms the evidence-ledger anchors, corpus scans and review status.

```powershell
@'
import json
from collections import Counter
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path

from supportiq.data.benchmark_validation import (
    _map_passage, load_development_partition, map_partition_evidence,
)
from supportiq.data.release_models import record_bytes
from supportiq.data.release_store import read_active, read_release
from supportiq.schemas.benchmark_v2 import BenchmarkTopic, GoldPassage

dataset = Path("data/benchmark/cloudflare-development-v2.0.0.json")
reports = Path("reports/benchmark/development-v2")
partition = load_development_partition(dataset)
assert partition.benchmark_version == "cloudflare-v2.0.0"
assert len(partition.scenarios) == 60
assert len({case.family_id for case in partition.scenarios}) == 48
assert sum(len(case.variants.model_dump()) for case in partition.scenarios) == 240
assert {case.topic for case in partition.scenarios} - {None} == set(BenchmarkTopic)
assert Counter(case.rubric.scenario_type for case in partition.scenarios) == {
    "straightforward": 18, "multi_document": 12,
    "clarification": 12, "unsupported_in_domain": 12, "out_of_domain": 6,
}
registry = Path("data/processed/releases/cloudflare")
active = read_active(registry)
assert active is not None and active.active == partition.corpus_release_id
bundle = read_release(registry, active.active)
rows = map_partition_evidence(partition, bundle)
observed = {
    scenario: {passage: asdict(anchor) for passage, anchor in entries.items()}
    for scenario, entries in rows.items()
}
recorded = json.loads((reports / "gold-mapping.json").read_bytes())
assert json.loads(json.dumps(observed)) == recorded["passages"]
ledger = json.loads((reports / "unsupported-coverage.json").read_bytes())
digest = sha256(record_bytes(partition)).hexdigest()
assert digest == recorded["canonical_partition_sha256"] == ledger["canonical_partition_sha256"]
for report in (recorded, ledger):
    assert report["benchmark_version"] == partition.benchmark_version
    assert report["corpus_release_id"] == active.active
assert recorded["chunk_bundle_id"] == bundle.manifest.release_id
status = recorded["review_status"]
assert status == ledger["review_status"]
acceptance = status["project_owner_acceptance"]
assert acceptance["decision"] == "accepted" and acceptance["accepted_on"] == "2026-12-01"
assert acceptance["accepted_scenario_count"] == len(partition.scenarios)
assert acceptance["excluded_scenarios"] == acceptance["rejected_scenarios"] == []
assert acceptance["owner_performed_independent_manual_review"] is False
assert status["independent_human_validation"] == "pending"
assert status["cross_split_leakage_verification"] == "pending_stage_1_8_3"
assert all(case.review is None for case in partition.scenarios)
try:
    partition.validate_final()
except ValueError as error:
    assert str(error) == "development lacks mandatory independent human review"
else:
    raise AssertionError("The independent review gate must remain pending.")

assert ledger["checks"].keys() == {
    case.scenario_id for case in partition.scenarios
    if case.rubric.scenario_type == "unsupported_in_domain"
}
for case in ledger["checks"].values():
    assert case["articles_checked"] == len(bundle.prepared)
    assert case["human_review"] == "pending"
    matches = {}
    for document in bundle.prepared.values():
        text = f"{document.title}\n{document.text}".casefold()
        hits = [term for term in case["terms"] if term.casefold() in text]
        if hits:
            matches[document.source.path] = hits
    assert matches == case["matching_articles"]
    for row in case["closest_prepared_passages"]:
        passage = GoldPassage.model_validate({key: row[key] for key in GoldPassage.model_fields})
        article = bundle.prepared[passage.document_id]
        _map_passage(passage, article, bundle.chunks[passage.document_id])
assert sum(map(len, rows.values())) == 61 and len(ledger["checks"]) == 12
print("Verified 60 scenarios, 240 formulations, 48 families, 61 gold mappings, and 12 unsupported cases.")
print(f"Canonical SHA-256 {digest}")
print("Owner acceptance verified; independent human validation and cross-split leakage remain pending.")
'@ | uv run --locked --offline python -
```

Cloudflare documentation excerpts are attributed to Cloudflare and contributors under CC BY 4.0. The metadata identifies the revised prepared excerpts and their upstream source ranges. See the pinned notices for attribution and code licensing. [Cloudflare notices](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/README.md#license-and-legal-notices)
