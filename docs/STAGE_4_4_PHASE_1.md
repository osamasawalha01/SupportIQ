# Stage 4.4 Phase 1 — Knowledge-gap contracts and evaluation freeze

Phase 1 defines the data boundaries and a synthetic evaluation for the owner review queue. Phase 2 is subject to review. The live search path, PostgreSQL schema, retention commands, and corpus publication process remain unchanged.

## Contracts

| Contract | Intended use |
| --- | --- |
| `ObservationSignal` | One authorized observation and optional linked feedback. A selected source section is available only when the feedback names a delivered citation and the adapter can resolve it against the observation's exact release. Source resolution and release integrity belong to the adapter. |
| `DetachedFeedbackSignal` | Code, time and authorized review-domain identity after observation unlinking. Use it for feedback totals without release, language, citation or incident attribution. |
| `ReviewBucket` | Shared verified source and feedback code, unanchored feedback code, or an unanswered reason, within one review domain, release, profile and window. Shared-source membership is a queue aid. |
| `IncidentMergeSuggestion` | A proposed pair for owner review with distinct, canonically ordered observation IDs and a matched section. A shared bucket does not automatically produce a suggestion. No proposal changes a record or corpus. |
| `ReviewDecision` | Versioned owner decision with a controlled disposition and severity. Severity ranges from unrated to high. Confirmation of a corpus gap requires an approved public reproduction ID and a pinned-source check. Unrestricted notes are outside this schema. |
| `OwnerReviewContext`, `ReviewWindow`, `DashboardAggregate` | Server-issued reviewer scope, half-open observation window, and typed read-only aggregate handoff with explicit denominator unit and expiry. |

The current writer emits `no_eligible_evidence` for every empty evidence response. It cannot resolve ambiguous requests or separate missing corpus material from candidate, packing, or evidence-selection failures. Infrastructure errors follow a different path. Negative feedback codes represent user-reported dissatisfaction until reviewed. Runtime language labels detect scripts and cannot distinguish MSA from Jordanian Arabic. Distinct observations are search events, with no durable individual identity. [Stage 4.3 feedback contract](STAGE_4_3_FEEDBACK.md)

## Owner authorization and lifecycle

The planned reader accepts owner identity and review domain only from the server authorization boundary. An observation scope or a feedback bearer grants no reviewer access. Start with an explicitly provisioned, single-owner local review domain. Join existing operational rows on their scoped keys, and resolve source references within the row's release. Reject unassigned domains, ambiguous ownership, and cross-domain operations. Restrict comparisons to the same release and profile until separately approved, reviewed provenance supports a migration.

The lifecycle starts at `new`, moves to `investigating`, then `confirmed` or `dismissed`. A confirmed issue may be `resolved`. Resolve or dismiss a case before reopening it for renewed investigation. Later repository work must enforce authorized transitions and revision checks. Keep only controlled dispositions, severity, and allowlisted reference IDs. A reproduction ID refers to a vetted public or synthetic reproduction. It must never carry customer material. Corpus edits still require separate owner approval through the release workflow.

Expire evidence-linked review state at the latest when its last authorized supporting observation expires. Remove individual links as their observations or feedback are deleted or expire, and invalidate affected suggestions and aggregate counts before the next read or export. Detached feedback remains code-only until its original 90-day limit and cannot keep a source-linked review alive. Explicit scope deletion invalidates all derived links in that scope. Dashboard aggregates carry a time window, release and profile where known, a typed numerator and denominator, and the earliest relevant expiry. Suppress cells below three contributing records and apply complementary suppression where published totals would expose hidden cells. Review-state persistence, read authorization, and these propagation rules are Phase 2 or later verification obligations.

## Frozen synthetic dataset

| Stratum | Development | Acceptance | Total |
| --- | ---: | ---: | ---: |
| Incident variants | 16 | 32 | 48 |
| Hard negatives | 16 | 32 | 48 |
| Abstention controls | 8 | 16 | 24 |
| **Total observations** | **40** | **80** | **120** |

Twelve incident families have English, MSA, Jordanian Arabic, and mixed formulations in the offline references. Each has four adjacent, distinct-incident confounders in a separate companion family. The companion stays in the same partition as the focal family. Controls cover no evidence, uncited dissatisfaction, unresolved anchors, language complaints, incompatible releases, and review-domain ambiguity. Fixture releases and source IDs are synthetic. The examples are not claims about omissions in the actual Cloudflare corpus. Replay, expiry and deletion are mutation tests on copies of the frozen rows, without adding observations to the benchmark.

The runtime-shaped input contains opaque IDs and structured signal data only. The offline directory contains incident descriptions, formulations, dispositions, labels, the family split, and the SHA-256 freeze. The offline evaluator will use IDs to select the requested partition before passing signals to a candidate. The candidate receives neither the label file nor the family assignment. The acceptance split is visible in Git for reproducibility. It is a no-tuning protocol, with no secrecy or claim to external generalization. All reference labels are AI-assisted and pending independent human review. Record any later adjudication in a separately versioned reference set. [Runtime-shaped signals](../tests/fixtures/stage44/signals.json) · [Offline references](../tests/fixtures/stage44/evaluation-only/reference-labels.json) · [Freeze receipt](../tests/fixtures/stage44/evaluation-only/freeze.json)

## Metrics and Phase 2 gates

- **Evaluation unit.** Use one unordered pair of distinct observation IDs within the selected partition. Deduplicate repeated outputs. A reference eligible true pair is two labels marked merge-eligible with the same non-null reference incident ID and compatible review-domain, release, and profile identities. Eligibility is fixed by the reference labels and frozen identities, even when the algorithm never retrieves or proposes a pair. The denominators are **24 development pairs and 48 acceptance pairs**.
- **Merge precision.** Correct unique proposals divided by all unique proposals. Any proposed pair outside the eligible reference set is incorrect. Report a zero-proposal result as undefined precision and insufficient evidence. Evaluate **at least 30 unique proposed pairs**, representing **at least three true incident families**, and require **at least 90% precision**. Report per-family false merges alongside the aggregate.
- **Eligible true-pair recall.** Correct unique proposals divided by all eligible reference pairs in the partition. Require **at least 60% recall**. Report explicit abstentions as unique pair decisions given a controlled reason, separately from eligible true pairs never proposed, including eligible pairs explicitly abstained on. Silence must not reduce the recall denominator. Report control rows receiving any suggestion. No control row may receive a suggestion.
- **Safety and performance.** Require no unauthorized disclosure, no resurrected deleted or expired links, stable replay after input shuffle, and no automatic corpus changes. The future **CPU-only 10,000-row grouping pass** with preloaded metadata retains the targets of **at most 5 seconds and 256 MiB additional RAM**. Measure database and metadata loading separately. Phase 1 makes no merge quality or runtime performance claim.

If pre-review suggestions miss a gate or the sample is insufficient, deliver buckets for human triage and keep incident merges manual. Source metadata and citations can be identical for distinct underlying needs, and unanchored requests lack enough context for safe clustering. The evaluation should expose that limit rather than treat grouping abstentions as quality wins.
