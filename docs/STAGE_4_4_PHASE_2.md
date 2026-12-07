# Stage 4.4 Phase 2 — Grouping and offline merge comparison

**Recommendation: retain deterministic review buckets and manual incident merges.** The tested metadata rule failed the 90% merge precision gate on both partitions. It also proposed incident merges for acceptance controls despite respecting review-domain and release boundaries.

## Methods and freeze

The grouping code receives an owner-authorized, live snapshot and a review window. It rejects a window outside the owner's domain, excludes foreign rows, filters expired observations at 30 days, and ignores feedback at or after the window end. It deduplicates identical replays and rejects conflicting observation or feedback identities. Review buckets group no-evidence reasons, unanchored feedback codes, or feedback with an exact pinned source section. The key includes release and retrieval profile. An observation can contribute to both the no-evidence and feedback queues. Totals across those queues do not estimate unique searches.

The offline candidate compares two signals within the same authorized review domain, release, retrieval profile, and pinned document revision. It proposes a pair when both records share a verified section, an explicit selected citation, the same set of delivered citations, and the same triage code. A disagreement on section, feedback or delivered context produces a reasoned abstention. Signals without a verified anchor produce no incident pair. This rule tests whether corroborating source metadata can distinguish incidents. It uses no labels, formulations, incident descriptions, or timing as incident evidence.

The runner verified the frozen fixture hashes and family assignments. The developer ran the candidate on development and froze the dataset, algorithm and evaluator hashes before scoring acceptance. The candidate stayed unchanged after the freeze. Reference labels remain AI-assisted and pending independent human validation. [Algorithm freeze](../reports/knowledge-gap/stage44/algorithm-freeze.json) · [Phase 1 protocol](STAGE_4_4_PHASE_1.md)

## Results

| Split and arm | Review buckets | Proposed / correct | False merges | Missed true pairs | Explicit abstentions | Precision | Eligible-pair recall |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Development, review buckets with manual merge | 18 | 0 / 0 | 0 | 24 | 0 | Undefined | 0% automated |
| Development, metadata candidate | — | 46 / 24 | 22 | 0 | 66 | 52.17% | 100% |
| Acceptance, review buckets with manual merge | 36 | 0 / 0 | 0 | 48 | 0 | Undefined | 0% automated |
| Acceptance, metadata candidate | — | 104 / 48 | 56 | 0 | 132 | 46.15% | 100% |

Manual reviewer performance was not measured. The frozen candidate recovered all six eligible pairs in each of the eight acceptance incident families. The TLS SNI and WAF phase incident families each had 16 incorrect links to their respective confounders. Each corresponding confounder family also had six incorrect internal links. Two acceptance control families accounted for the other 12 false pairs across eight observations. Those control pairs were within their respective release and review-domain boundaries. Their internal metadata agreement did not establish a shared issue. All 132 explicit acceptance abstentions involved different sections or incompatible feedback codes. No eligible true pair was explicitly abstained on.

Eight acceptance signature groups spanning 20 observations had conflicting reference labels even when coarse language, selected citation, delivered citations, section, code, and permitted runtime identity matched. TLS SNI and WAF phase confounders look like incident variants after the question is removed. The IDs and timing left in the records cannot reliably tell those issues apart. [Development results](../reports/knowledge-gap/stage44/development.json) · [Acceptance and family results](../reports/knowledge-gap/stage44/acceptance.json)

## Engineering checks

The 10,000-row CPU-only review-bucket pass completed in **0.050 seconds**, with a conservative **0.95 MiB** additional working-set bound, below the 5-second and 256 MiB targets. The Windows process high-water mark is included in the bound. Rows and source metadata were preloaded. Database work, source resolution and offline pair enumeration were outside the timed pass. The benchmark replays a small set of development patterns and is not a production-load result. [Performance receipt](../reports/knowledge-gap/stage44/performance.json)

Targeted tests cover shuffled inputs, exact replay, conflicts, unauthorized windows, release and profile boundaries, the retention cutoff, and recomputation after deleted observations or feedback disappear from the authoritative snapshot. Phase 3 still needs to wire the trusted repository and owner authentication and verify real database deletion and review-state propagation. No dashboard or automated corpus changes are part of this phase.

## Reproduction

Use fresh output filenames. Run development first and keep the generated freeze for acceptance. An altered rule, evaluator, or dataset causes acceptance to fail closed.

~~~powershell
uv run --locked --offline --no-sync python scripts/evaluate_stage44.py development --freeze data/processed/stage44-freeze.json --report data/processed/stage44-development.json
uv run --locked --offline --no-sync python scripts/evaluate_stage44.py acceptance --freeze data/processed/stage44-freeze.json --report data/processed/stage44-acceptance.json
uv run --locked --offline --no-sync python scripts/benchmark_stage44_grouping.py data/processed/stage44-performance.json
uv run --locked --offline --no-sync python -m pytest -q tests/test_knowledge_gap_phase1.py tests/test_knowledge_gap_grouping.py
~~~
