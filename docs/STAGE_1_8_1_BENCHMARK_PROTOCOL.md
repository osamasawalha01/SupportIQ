# Stage 1.8.1 benchmark contracts and evaluation protocol

The expanded benchmark will contain 100 independent scenario groups and 400 formulations against the verified expanded corpus. Every group keeps its English, Modern Standard Arabic, Jordanian Arabic, and mixed Arabic–English prompts together. Development has 60 groups and held-out evaluation has 40. The separate v1 pilot keeps its original 20/10 split, three topics, and outcome quotas. [v1 benchmark contract](../src/supportiq/schemas/benchmark.py) · [Expanded corpus manifest](../data/manifests/cloudflare-expanded.release.json)

## Scenario allocation and workflow

| Primary topic | Dev straightforward | Dev multi-document | Dev clarify | Dev unsupported | Held-out straightforward | Held-out multi-document | Held-out clarify | Held-out unsupported |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| DNS | 4 | 3 | 3 | 2 | 3 | 2 | 2 | 1 |
| SSL/TLS | 4 | 2 | 3 | 2 | 3 | 1 | 2 | 2 |
| HTTP and origin | 4 | 3 | 2 | 3 | 2 | 2 | 1 | 2 |
| CDN and cache | 2 | 2 | 1 | 2 | 1 | 1 | 1 | 1 |
| Security and WAF | 2 | 1 | 2 | 2 | 2 | 1 | 1 | 1 |
| General diagnostics | 2 | 1 | 1 | 1 | 1 | 1 | 1 | 1 |
| **In-domain total** | **18** | **12** | **12** | **12** | **12** | **8** | **8** | **8** |

Add 6 development and 4 held-out out-of-domain groups with no technical topic. The topic table is an authoring allocation. Review reallocations before locking a split, keep all six topics represented in both splits, and preserve the exact scenario-type quotas. Sample different failure modes and task shapes within each topic. Draw evidence from diagnostic procedures, configuration references, and error guidance. For multi-document cases, assign the primary topic by user intent even when evidence spans topics.

| Scenario type | Expected action | Rubric |
| --- | --- | --- |
| Straightforward | `answer` | State every required fact and cite sufficient evidence. At least one complete evidence combination fits within a single article. |
| Multi-document | `answer` | Combine required facts so that every complete evidence combination needs distinct articles and distinct underlying source files. A repeated shared partial cannot supply both sides. |
| Clarification | `clarify` | Ask for the recorded material detail with a question that achieves the stated goal. Acknowledge the gap and avoid assuming its value or giving a definitive diagnosis. |
| Unsupported in-domain | `abstain` | Explain the case-specific evidence gap. A rubric records the pinned corpus scope checked and any safe next step. Recheck this class when the corpus changes. |
| Out-of-domain | `abstain` | Explain the support boundary and redirect only as the rubric permits. |

Clarification applies when a user-supplied detail could resolve the supported diagnostic path. Unsupported in-domain applies when the request is already specific enough and the corpus lacks sufficient evidence. A technical reviewer verifies this distinction against the released corpus. [v2 contract](../src/supportiq/schemas/benchmark_v2.py)

## Gold evidence and chunk remapping

- Give facts and passages stable IDs. Each passage names its containing article and canonical URL, its pinned upstream commit, file path, SHA-256 and inclusive line range, and an exact excerpt of prepared text. A rendered partial keeps the partial's source span and the containing article's identity. Review the excerpt in context, including qualifiers, applicability conditions and warnings.
- Require all facts. For each fact, any reviewed alternative suffices, and every passage within an alternative is jointly required. A validator checks references, duplicates, and the single-article or multi-document requirement across the allowed options. Human review establishes factual sufficiency and rejects alternatives that only look independent.
- For every option using evidence from a restricted article, explicitly list complementary passages and explain how they resolve the restriction for that fact. This version uses the article-wide evidence flag conservatively. Complements must come from unrestricted articles and a different underlying pinned file. Unreviewed article evidence is ineligible. An alternative can avoid the restricted passage by using independently sufficient evidence. The restriction applies equally to chunks that overlap.
- Remap from a verified authoring bundle to an independently verified alternate bundle only when the acquisition hash and prepared records, including evidence policies, match. Locate the exact excerpt at the required provenance, then record the ordered chunk cores covering its complete prepared character range. If an excerpt is missing, represents only part of the pinned range, or occurs ambiguously in a repeated partial, revise the gold anchor in review. A changed acquisition or normalization requires a new evidence review.
- Keep mappings separate from the gold partition. Key them by benchmark version, corpus release and actual chunk bundle ID. Bind each run to the correct mapping. For deterministic retrieval metrics use the core owners, so overlap does not award duplicate or extra credit. For answer review inspect the actually supplied excerpt and its valid citation; a citation can support a fact when its evidence is present in overlapping text.

The mapper checks provenance and coverage. Reviewers decide whether the named passages and complements actually establish the fact. It never clears a release evidence restriction. [Validation utilities](../src/supportiq/data/benchmark_validation.py) · [Corpus evidence policy](STAGE_1_4_CONTENT_REVIEW.md)

## Independence and human review

1. Describe each draft's support intent, constraints, failure mode, expected action and evidence pattern in private review notes. Use a shared family ID when a scenario differs mainly by phrasing, identifiers, product surface, or locale yet exercises the same diagnosis or decision. Families stay in one split. Near-equivalent cases within a family are merged or replaced so the 100 groups represent distinct cases. A retained related case must test a materially different decision or evidence requirement.
2. Check global scenario IDs, family split membership, and exact duplicate formulations across all four languages. The duplicate comparison uses NFKC, case folding and whitespace folding without changing stored prompts. The lexical helper proposes same-language pairs at a word-bigram Jaccard score of at least 0.70. That score is advisory and misses paraphrases, translations and short prompts. The custodian also compares intent, failure mode, outcome and evidence across both partitions, adjudicates every flagged pair, and records the basis for grouping, rewriting or replacing related cases. Zero unresolved cross-split conflicts is the gate.
3. Preserve case-sensitive commands, error codes, hostnames and parameters that matter. Declare those literals and verify exact inclusion in each variant. A qualified Arabic reviewer checks natural MSA, Jordanian usage and mixed register, plus meaning, ambiguity, tone and constraints against the same rubric. This includes checking that translation did not disclose a missing detail or make a clarification case answerable. Literal checks alone cannot demonstrate equivalence.
4. Require independent human sign-off for the technical rubric, multilingual equivalence, and family and leakage review. Keep the reviewer IDs and review dates in the partition and detailed evidence judgments in the private review record. Reviewers use the pinned release and explicitly adjudicate unsupported and out-of-domain cases. Authors cannot sign their own drafts. AI may assist with development drafts, translations, or spotting possible gaps. A human checks every claim and formulation. Held-out authoring, validation, and review stay within custody and use no external model service or shared chat. Synthetic details and example domains avoid recording real support data.

## Held-out custody and publication gate

The original independent-custody and strict-sealing path remains supported. The owner-approved Stage 1.8.3 amendment defines a distinct portfolio path with single-owner custody, private AI-assisted validation, and pending independent human review. The encrypted workspace, split checks, and before-tuning sealing gate apply to both paths. [Portfolio implementation and preflight](STAGE_1_8_3_HOLDOUT_READINESS.md)

The local audit found the v1 schema, quota policy and synthetic test fixtures. It found no authored pilot holdout in the checkout or reachable Git history. The public-safe synthetic cases are ineligible for evaluation. The audit cannot establish what occurred in private chats, untracked external files or repositories outside this checkout. Without a verifiable chain of custody for an earlier pilot, author **40 fresh** expanded held-out groups and retain any separate v1 pilot artifacts under their original version.

1. Assign an independent custodian who can see both partitions for leakage review and does not tune the system. Author and review held-out prompts, rubrics, evidence mappings, and adjudications in a restricted, encrypted workspace outside the development checkout. Keep the access log and encryption or signing keys in custody. Keep the development payload in a different location with development-only access controls. The ignored `data/benchmark/private/` prefix is a fallback safeguard for a local private copy; ordinary development commands and CI receive only the development file.
2. Validate both partitions and their source mappings privately. Before tuning, seal the final held-out payload with a randomly generated, private 32-byte HMAC key. The v2 seal binds canonical partition bytes, the approved benchmark version and the corpus release ID. Publish only the opaque commitment and approved aggregate metadata. Keep the payload, key, scenario and family IDs, prompts, rubrics, per-item hashes, mappings and outputs private. The commitment verifies integrity; storage encryption and access controls provide confidentiality.
3. Freeze the development-selected configuration, metric definitions, thresholds, corpus, benchmark and evidence mapping version before authorizing a held-out run. The custodian verifies the seal and records those identities, access and run status. Keep row-level data and traces within custody. Return aggregate metrics and preapproved information that cannot identify a case. Treat exposure through terminal logs, IDE sharing, AI transcripts, telemetry, CI artifacts or experiment trackers as a leakage incident. Retire exposed groups and their related families, version and reseal replacements, and restart the final evaluation with a fresh holdout if its independence can no longer be established.
4. Before public GitHub publication, stage only approved development material and aggregate metadata. Audit every ref and reachable object intended for push, along with CI logs and artifacts, attachments, release assets, README examples and machine-generated reports. Compare the proposed public export against a reviewed allowlist in a fresh checkout. Stop publication on any custody finding. A Git ignore rule prevents normal staging but cannot protect copies, forced staging or prior commits.

If the same person authors or reviews the final holdout and then uses it to tune the system, treat the results as development evidence. Report the dual-role limitation and obtain independent cases before making held-out claims.

## Evaluation and freeze

| Area | Metrics and interpretation |
| --- | --- |
| Retrieval | On answerable groups report first-relevant reciprocal rank and its mean, required-fact recall@k (facts with a complete acceptable option divided by required facts), and joint evidence success@k (all required facts covered). A passage needs all mapped core owners. Include initial reporting at k = 5 and 10 and record the first-stage budget. Score after any reranker at the same depth. Abstention and clarification cases have no answer-evidence retrieval denominator. |
| Answer quality | On answerable groups report required-fact recall and case pass rate. Full pass requires all required facts, preserved qualifiers and warnings, no incorrect material claims and sufficient citations. Score faithfulness as supported material claims divided by material claims asserted. Report unjustified assertions in non-answer scenarios separately. Treat an empty denominator as unavailable. |
| Citation | Report provenance validity for all emitted citations (retrieved, in scope, and linked to an approved canonical article and valid pinned source). Report support precision over claim–citation pairs and completeness over required facts with at least one cited sufficient evidence option. Apply joint evidence and complement rules before granting completeness credit. |
| Workflow | Report per-action precision and recall, macro F1 across the three actions, and a confusion matrix. Break out unsupported in-domain and out-of-domain false-answer rates, answerable over-abstention, and clarification usefulness (focused question that elicits the material detail). Report case-specific abstention rubric pass rates for each abstention class. |
| Latency and resources | Report p50 and p95 wall time for retrieval and end to end. Separate cold and warm runs and report timeout and failure rates, with those outcomes retained in the run counts. Record the machine, CPU/GPU, RAM and VRAM peaks, concurrency, cache state, versions and configuration. For generator runs later, record first-token latency independently. |
| Multilingual | Report each language's results with the same case denominators, paired deltas to English, and the percentage of groups passing all four variants. Aggregate and estimate uncertainty by scenario group, or family when related scenarios remain. Report small strata with counts and uncertainty. Four prompts from one case are dependent observations. |

Use development only for comparisons and tuning. Select reporting depths, score definitions and acceptance thresholds from measured development baselines. Treat quality, latency and resource targets as provisional until owner-approved and frozen. Integrity, review, evidence-policy and split-isolation gates are strict now. Before the final run, version the evaluator, scorer rubrics, configuration, model and corpus IDs, mapping, seeds, thresholds, timing protocol and seal in the evaluation run record. Apply the frozen settings to held-out once; put changes motivated by those results into a new development cycle. Preserve aggregate numerators, denominators, and reviewer disagreement and adjudication counts. This stage measures contract tests only. It establishes no retrieval, model or latency result.

## Local checks

```powershell
$testTemp = Join-Path ([IO.Path]::GetTempPath()) ('supportiq-benchmark-tests-' + [guid]::NewGuid().ToString('N'))
uv run --locked --offline pytest tests/test_benchmark_schemas.py tests/test_benchmark_v2.py --basetemp $testTemp --cov=supportiq.schemas.benchmark_v2 --cov=supportiq.data.benchmark_validation --cov-branch
```

The targeted suite uses synthetic in-memory cases for compatibility, quotas, workflow contracts, split isolation, remapping, evidence restrictions, and seal verification. For a real review, call `validate_final` on each partition, `validate_split_isolation` on the authorized inputs, and `map_partition_evidence` with verified release bundles. In custody, run lexical and semantic review, then use `seal_holdout` and `verify_holdout_seal`. No development or held-out benchmark dataset was authored or sealed in Stage 1.8.1. [Targeted tests](../tests/test_benchmark_v2.py)

The complete offline suite passed 439 tests. Branch coverage was 92.01% across the enrolled modules (1,209 of 1,314 destinations) and 96.88% in the two Stage 1.8.1 modules (124 of 128 destinations). Both exceed the 85% gate. Ruff linting, formatting and lockfile checks passed.
