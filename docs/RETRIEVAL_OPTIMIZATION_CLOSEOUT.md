# Retrieval optimization closeout

The owner accepted the failure audit, fusion experiment, and packing experiment and closed this cycle. Retain BM25 + Qwen3-Embedding-0.6B, depth 20 per branch, equal-weight RRF with k=60, 20 fused results, and whole-chunk rank-order packing at 3,000 estimated tokens. The shipped profile, restrictions, corpus, index, model, dependencies, and release archives remain unchanged. [Production profile](../config/retrieval/cloudflare-stage41-budget3000.json) · [Compact machine receipt](../reports/retrieval/optimization-closeout/summary.json)

## Reproduced baseline

The audit reproduced the full Stage 4.2 receipt, including the digest of ordered outcomes, from authenticated saved rankings at source `2a895fa10689189323d3e9edc9c048ce295e4f9f`. The release-verified distribution copy supplied evidence without changing canonical directory permissions. Production issued evidence for all 240 development formulations and packed complete mapped evidence for **99/120 answerable**, including **69/72 straightforward** and **30/48 multi-document**. Across English, MSA, Jordanian Arabic, and mixed Arabic-English, completeness was **26/30, 24/30, 24/30, and 25/30**. Non-answerable categories are outside the complete-evidence denominator. These are paired formulations from 60 groups and 48 families. Evidence availability does not establish answerability, answer accuracy, or independent generalization. [Stage 4.2 receipt](../reports/evaluation/stage-4-2/retrieval-receipt.json)

| Earliest failure | At 2,000 | At 3,000 | At 3,000, multi-document |
| --- | ---: | ---: | ---: |
| Corpus or all permitted evidence options unavailable | 0 | 0 | 0 |
| Candidate union | 17 | 17 | 15 |
| Fused top-20 cutoff | 2 | 2 | 1 |
| Eligibility after fusion | 0 | 0 | 0 |
| Packing | 8 | 2 | 2 |
| Complete | 93 | 99 | 30 |

The budget promotion recovered six formulations with zero losses. It recovered MSA and Jordanian redirect-versus-rewrite, English HTTP 499, mixed ETag revalidation, and English and Jordanian entry-versus-processing-hop. The 19 upstream misses persisted. [Budget promotion](STAGE_4_1_RETRIEVAL_RUNTIME.md)

## Attribution for all 21 incomplete answerable formulations

The table identifies the first stage that prevented all required facts from being issued. All 21 had sufficient permitted evidence somewhere in the verified corpus. The ignored failure audit contains pinned source ranges, chunk identities, BM25/Qwen3 and RRF positions, restrictions, packing decisions, and token costs. Fact IDs refer to the frozen development benchmark. Joint requirements explain why a fact can remain incomplete when one of its passages is present.

| Scenario | Family | Topic | Language | First failure | Missing mapped facts |
| --- | --- | --- | --- | --- | --- |
| `dns-wildcard-tls-depth` | Same as scenario | dns | en | Fusion cutoff | f1 DNS wildcard reach and f2 Universal SSL coverage limit |
| `dns-wildcard-tls-depth` | Same as scenario | dns | msa | Candidate union | f1 DNS wildcard reach and f2 Universal SSL coverage limit |
| `dns-wildcard-tls-depth` | Same as scenario | dns | ar_jo | Candidate union | f1 DNS wildcard reach and f2 Universal SSL coverage limit |
| `dns-wildcard-tls-depth` | Same as scenario | dns | ar_en_mixed | Candidate union | f1 DNS wildcard reach and f2 Universal SSL coverage limit |
| `dns-signed-delegation-move` | `dns-parent-dnssec` | dns | en | Packing | f1 compare actual parent NS with the assigned set |
| `dns-signed-delegation-move` | `dns-parent-dnssec` | dns | msa | Candidate union | f1 compare actual parent NS with the assigned set |
| `dns-signed-delegation-move` | `dns-parent-dnssec` | dns | ar_jo | Candidate union | f1 compare actual parent NS with the assigned set |
| `dns-signed-delegation-move` | `dns-parent-dnssec` | dns | ar_en_mixed | Packing | f1 compare actual parent NS with the assigned set |
| `http-origin-refused` | Same as scenario | http_origin | ar_en_mixed | Fusion cutoff | f1 HTTP 521 refusal, origin listener and port, and security checks |
| `cache-key-tag-purge` | `cache-tag-purge-operations` | cdn_caching | en | Candidate union | f1 query string in default cache key and f2 shared tag purge across variants |
| `cache-key-tag-purge` | `cache-tag-purge-operations` | cdn_caching | msa | Candidate union | f1 query string in default cache key and f2 shared tag purge across variants |
| `cache-key-tag-purge` | `cache-tag-purge-operations` | cdn_caching | ar_jo | Candidate union | f1 query string in default cache key and f2 shared tag purge across variants |
| `cache-key-tag-purge` | `cache-tag-purge-operations` | cdn_caching | ar_en_mixed | Candidate union | f1 query string in default cache key and f2 shared tag purge across variants |
| `cache-bypass-rule-order` | Same as scenario | cdn_caching | msa | Candidate union | f1 later eligibility rule wins and f2 bypass can show DYNAMIC |
| `cache-bypass-rule-order` | Same as scenario | cdn_caching | ar_jo | Candidate union | f1 later eligibility rule wins and f2 bypass can show DYNAMIC |
| `waf-rewritten-path-current-skip` | Same as scenario | security_waf | en | Candidate union | f2 conditional current-ruleset Skip and separate managed phase |
| `waf-rewritten-path-current-skip` | Same as scenario | security_waf | msa | Candidate union | f2 conditional current-ruleset Skip and separate managed phase |
| `waf-rewritten-path-current-skip` | Same as scenario | security_waf | ar_jo | Candidate union | f2 conditional current-ruleset Skip and separate managed phase |
| `waf-rewritten-path-current-skip` | Same as scenario | security_waf | ar_en_mixed | Candidate union | f2 conditional current-ruleset Skip and separate managed phase |
| `diag-api-token-permissions` | Same as scenario | general_diagnostics | msa | Candidate union | f1 active token can lack endpoint permissions |
| `diag-api-token-permissions` | Same as scenario | general_diagnostics | ar_jo | Candidate union | f1 active token can lack endpoint permissions |

The two cutoff cases differ from the candidate misses. For English wildcard DNS/TLS, the wildcard passage ranked 18th in BM25 and 27th in fusion. For mixed HTTP 521, the combined branches held the necessary passages but the fused top 20 omitted required support. Both signed-delegation packing misses had a sufficient permitted subset in the fused list. Eligibility was checked independently after packing in the production replay.

## Exact diagnostic ceilings

For each formulation, enumerate one approved passage option per required fact, retaining every owning core chunk and required complement. Exclude chunks disallowed for runtime issuance, count shared whole chunks once, and find the minimum summed estimated cost. A case counts if that minimum fits within 3,000 tokens. The oracle uses frozen mappings after rankings are available. Neither experiment supplied gold passages, labels, or scores to a ranking or packing rule.

| Candidate space | Overall /120 | Straightforward /72 | Multi-document /48 |
| --- | ---: | ---: | ---: |
| Full verified corpus | 120 | 72 | 48 |
| Production depth-20 candidate union | 103 | 70 | 33 |
| Production fused top 20 | 101 | 69 | 32 |
| Depth-30 candidate union | 109 | 70 | 39 |
| Ordinary depth-30 RRF top 20 | 103 | 69 | 34 |
| Production top 16 plus four new tail hits | 104 | 69 | 35 |

These bounds depend on the current corpus, chunking, permitted evidence, rubric, ranking membership, and cost estimator. They describe whether a mapped subset exists. They do not show that an observable runtime rule can find it or that a generator can use it correctly. The depth-30 union has enough mapped evidence to make both preferred targets theoretically possible. Neither fixed ranking tested in the packing experiment does. Increasing the token budget cannot supply evidence outside a fixed ranking.

## Frozen fusion experiment

All five CPU-only arms replayed all 240 formulations with verified saved rankings, 20 fused outputs, the 3,000-token budget, production packing, and existing evidence eligibility. The two controls used depth-20 and depth-30 RRF. One variant retained the production top 16 and filled four slots in depth-30 RRF order using hits absent from the depth-20 union, falling back to remaining production hits when needed. A second filled the four slots in depth-30 RRF order after removing the prefix. The third ranked the depth-30 union by best single-branch rank, breaking ties with depth-30 RRF. The runner and protocol were hashed before scoring.

| Arm | Overall /120 | Straight /72 | Multi-document /48 | EN /30 | MSA /30 | Jordanian /30 | Mixed /30 | Formulation gains / losses | Fact gains / losses |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Production depth 20 | 99 | 69 | 30 | 26 | 24 | 24 | 25 | 0 / 0 | 0 / 0 |
| RRF depth 30 | 99 | 69 | 30 | 26 | 24 | 23 | 26 | 1 / 1 | 1 / 1 |
| Prefix 16 + four new tail slots | 99 | 69 | 30 | 26 | 24 | 24 | 25 | 0 / 0 | 0 / 0 |
| Prefix 16 + four RRF-30 slots | 99 | 69 | 30 | 26 | 24 | 24 | 25 | 0 / 0 | 0 / 0 |
| Depth 30 best branch | 98 | 68 | 30 | 26 | 24 | 24 | 24 | 0 / 1 | 0 / 1 |

| Arm | Candidate union misses | Fusion cutoff | Eligibility | Packing | Changed rank lists /240 | Changed member sets /240 | Changed issued lists /240 | Checked cards / pinned spans |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Production depth 20 | 17 | 2 | 0 | 2 | 0 | 0 | 0 | 3488 / 4362 |
| RRF depth 30 | 11 | 6 | 0 | 4 | 194 | 162 | 179 | 3448 / 4334 |
| Prefix 16 + four new tail slots | 11 | 5 | 0 | 5 | 240 | 240 | 166 | 3485 / 4347 |
| Prefix 16 + four RRF-30 slots | 11 | 7 | 0 | 3 | 172 | 162 | 74 | 3484 / 4358 |
| Depth 30 best branch | 11 | 8 | 0 | 3 | 206 | 84 | 205 | 3508 / 4369 |

Ordinary depth-30 RRF recovered mixed WAF rewrite/Skip but lost Jordanian entry-versus-processing-hop, a net language regression. Best-branch fusion lost mixed HTTP 499, including the caveat that the code alone cannot establish origin fault. Both prefix variants preserved every complete formulation and fact count. Only the new-tail variant moved four of the six newly sufficient depth-30 unions into its top 20, and packing lost all four. Reject both prefix variants for yielding no packed gain, ordinary depth-30 for trading away a Jordanian success, and best-branch fusion for lowering overall and mixed-language coverage.

## Frozen packing experiment

Eight arms paired the production and new-tail rankings with their rank-order control and three deterministic policies. Eligibility-first skipped ineligible chunks before admission. The soft document cap used a first pass capped at one third of the budget per source document, then filled remaining capacity without that cap. The late-rank reserve admitted original ranks 1–12 up to 75% of budget, then let ranks 13–20 use the remaining budget before refilling from the head. Eligible whole chunks kept their original order. The full selection matrix was computed before loading evaluation gold.

| Ranking / packer | Overall /120 | Straight /72 | Multi /48 | EN /30 | MSA /30 | Jordanian /30 | Mixed /30 | Gains / losses vs production | Gains / losses vs own control | Fact gains / losses vs production |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| production_depth20 / rank_order | 99 | 69 | 30 | 26 | 24 | 24 | 25 | 0 / 0 | 0 / 0 | 0 / 0 |
| production_depth20 / eligible_rank_order | 99 | 69 | 30 | 26 | 24 | 24 | 25 | 0 / 0 | 0 / 0 | 0 / 0 |
| production_depth20 / document_soft_cap | 92 | 62 | 30 | 25 | 22 | 22 | 23 | 0 / 7 | 0 / 7 | 0 / 8 |
| production_depth20 / late_rank_reserve | 98 | 68 | 30 | 25 | 24 | 24 | 25 | 1 / 2 | 1 / 2 | 1 / 3 |
| prefix16_new_tail4 / rank_order | 99 | 69 | 30 | 26 | 24 | 24 | 25 | 0 / 0 | 0 / 0 | 0 / 0 |
| prefix16_new_tail4 / eligible_rank_order | 99 | 69 | 30 | 26 | 24 | 24 | 25 | 0 / 0 | 0 / 0 | 0 / 0 |
| prefix16_new_tail4 / document_soft_cap | 92 | 62 | 30 | 25 | 22 | 22 | 23 | 0 / 7 | 0 / 7 | 0 / 7 |
| prefix16_new_tail4 / late_rank_reserve | 98 | 68 | 30 | 25 | 24 | 24 | 25 | 1 / 2 | 1 / 2 | 1 / 3 |

| Ranking / packer | Union | Fusion cutoff | Eligibility | Packing | Issued lists changed vs own control /240 |
| --- | ---: | ---: | ---: | ---: | ---: |
| production_depth20 / rank_order | 17 | 2 | 0 | 2 | 0 |
| production_depth20 / eligible_rank_order | 17 | 2 | 0 | 2 | 78 |
| production_depth20 / document_soft_cap | 17 | 2 | 0 | 9 | 140 |
| production_depth20 / late_rank_reserve | 17 | 2 | 0 | 3 | 175 |
| prefix16_new_tail4 / rank_order | 11 | 5 | 0 | 5 | 0 |
| prefix16_new_tail4 / eligible_rank_order | 11 | 5 | 0 | 5 | 81 |
| prefix16_new_tail4 / document_soft_cap | 11 | 5 | 0 | 12 | 140 |
| prefix16_new_tail4 / late_rank_reserve | 11 | 5 | 0 | 6 | 178 |

The six target misses were rank-order budget failures. Production packed 2,991 and 2,951 tokens on the English and mixed signed-delegation cases, with 2,091 and 1,818 from the largest document. Their minimum permitted witnesses each cost 1,086 tokens. Among the four new-tail targets, the English cache-key/tag-purge case skipped rank 18 at 158 tokens with 15 left, Jordanian cache-rule order skipped rank 17 at 397 with 137 left, English WAF Skip skipped ranks 14 and 19 at 309 and 48 with 97 and 7 left, and mixed WAF Skip skipped rank 17 at 48 with 22 left. English cache-key/tag purge also spent 245 tokens on a restricted hit. None of the six sets had an exact text duplicate or within-document overlapping prepared ranges. Semantic redundancy was unverified, so no deduplication arm was added.

Eligibility-first changed issued lists without changing fact coverage. The cap lost all four HTTP 499 and three ETag formulations and recovered none. The reserve recovered English signed delegation but lost English HTTP 499 and English entry-versus-processing-hop. It reduced English coverage and left multi-document coverage unchanged. No policy recovered any of the four new-tail cases. None met the preferred **108/120 overall**, **39/48 multi-document**, and **at least 69/72 straightforward**, with no net language regression. Zero restriction and citation violations remained strict.

## Historical alternatives and decision

- Depth-20 BM25 + Qwen3 led the five Stage 2 baselines at 2,000 tokens with 93/120. At that budget, the ordinary depth-30 replay fell to 91/120 and section-first packing to 89/120. BGE reranking reduced coverage against its same-depth RRF controls at both depths. [Hybrid comparison](STAGE_2_3_HYBRID.md) · [Depth and packing](STAGE_2_4_RETRIEVAL_SELECTION.md) · [Reranker](STAGE_2_RERANKER_EXPERIMENT.md)
- Multilingual expansion tied the old baseline. Decomposition recovered one English formulation, already recovered by the current budget, while adding hybrid searches. Native-token packing swapped an ETag success between language slices without a net gain. [Independent variants](STAGE_3_3_RETRIEVAL_VARIANTS.md)
- The 2,500 and 4,000 estimates were historical budget-sweep candidates. The accepted Stage 4.1 runtime comparison and promotion covered 2,000 versus 3,000. The later replay added no native latency, capacity, or memory evidence and supplied no candidate for native qualification. [Budget promotion and rollback](STAGE_4_1_RETRIEVAL_RUNTIME.md)

## Reproducibility and citation integrity

Both experiment runners produced byte-identical JSON on two CPU-only runs, including a repeat with `PYTHONHASHSEED=81`. Both packing controls reproduced the corresponding frozen fusion outcomes formulation by formulation. The existing response builder checked issued chunk identity, rank, text, source, license and attribution, pinned commit and source ranges, and eligibility. Across fusion, 17,413 cards and 21,770 pinned spans passed. Across packing, 28,880 cards and 36,070 pinned spans passed. The counts include controls and individual issuances across arms. Both experiments observed zero restriction or citation integrity violations. No new model or index access was required for replay.

## Local evidence and fingerprints

Paths below are relative to the repository root and belong to the ignored `data/processed` tree. Raw experimental rows and runners stay local. The compact tracked receipt contains only aggregate results and provenance. Hashes record the existing bytes checked during closeout. The experiment freeze records separately establish the pre-evaluation protocol, executable, and input identities.

| Local artifact | SHA-256 |
| --- | --- |
| `data/processed/retrieval-failure-audit.py` | `9d6caae037ceeb637308400ee9b1da8d4441df312a45a339c31c60362b7ffdf4` |
| `data/processed/retrieval-failure-audit.json` | `7073e9e8eadc2f4cbb93c342a5e7eede27270e7af384957fdef71ae3982e6752` |
| `data/processed/retrieval-failure-audit.md` | `32c58bcd74e427adaaf2b4cb767faaae284f4053913d4d846a8a84a11ce6f4f0` |
| `data/processed/packing_inspection.py` | `2662eccbe522a89cde16b8619cd3702c7e8330237d27fd3ea23b683e44062c41` |
| `data/processed/packing-inspection.json` | `bc774280e41ce17fd441907c6f2401fe6d4a5990cdca6fba32a7a4c757c955b7` |
| `data/processed/fusion-experiment-plan.json` | `4c3dccf903ea98cef47aadbc20f03239d81180120028383345c69fc4f580d93a` |
| `data/processed/fusion-experiment-freeze.json` | `093387d649c4aa3ce45c1e18839e9a3e855d8670754bb0227dfa65f0c145b93c` |
| `data/processed/fusion-experiment.py` | `fba24e828f71c2a1a580d8b3056af2d142e6cad24e1298e3a6c2dd88da2dd248` |
| `data/processed/fusion-experiment-result.json` | `faa45a9db153bebc7ab695f29af041bd955e973cc74b4233d39e7574659cd132` |
| `data/processed/fusion-experiment-result-repeat.json` | `faa45a9db153bebc7ab695f29af041bd955e973cc74b4233d39e7574659cd132` |
| `data/processed/fusion-experiment-report.md` | `d9e1edad9d78765ee08c707edb55c309a963f3bc7387e81ec7d521e36690ae3f` |
| `data/processed/packing-experiment-plan.json` | `7559e74b47d2a6b227a73848b290e8d9595f96a784c304288af48c76943a4d13` |
| `data/processed/packing-experiment-freeze.json` | `e3294aeb0faa14801910e2968d8587b6247771173a9c38ce6136b04c11df7c2a` |
| `data/processed/packing-experiment.py` | `8b3270c67d7113f62b3e1b86dda27b3bd40c2ed50dbace4eb72dce2d65dd12f0` |
| `data/processed/packing-experiment-result.json` | `a19fd9077341a816b79fbe8a7ebb16fc93a63e7bff84b0fea47a64a8307af435` |
| `data/processed/packing-experiment-result-repeat.json` | `a19fd9077341a816b79fbe8a7ebb16fc93a63e7bff84b0fea47a64a8307af435` |
| `data/processed/packing-experiment-report.md` | `7e1bf7ee8a02b4fcb5d3fbed6369f34e4355a188d3cc3f5648cfee9f1c3b5dce` |
| `data/processed/retrieval/rerank-depth30-v1.json` | `70aa593ece031271bb4c6b97940077f496981248b345744773fce48c25c517ef` |
| `data/processed/retrieval/bm25-final-a.json` | `929e95ba1a1638279d85ecdf7174454700559e129738471e1e4a20cce95f6acb` |
| `data/processed/retrieval/dense-bge-m3-eval-a.json` | `db8aa746d38df9cd372e9ab9b009701d49f6253696688aaa3b1b0a185428a6ab` |
| `data/processed/retrieval/dense-qwen3-0.6b-eval-a.json` | `dbaf795b1fb6b7d2c7330b26a09b4131e80e4091d0777d7e1b41eb98a71073d6` |

## Future research priorities

1. Obtain independent human adjudication using the Stage 4.2 blind packets. Preserve original scores and receipts, version any approved changes, and resolve acceptable alternatives and bilingual equivalence before interpreting small paired changes. [Adjudication protocol](STAGE_4_2_DEVELOPMENT_EVALUATION.md)
2. Keep held-out evaluation deferred until separately approved construction, cross-split screening, protected custody, and sealing are feasible. Use fresh families, freeze the evaluation and success criteria before unsealing, and keep held-out queries and gold outside routine development.
3. Reopen retrieval work only with new evidence and owner approval. The largest deficiency is complementary candidates missing from the union, followed by evidence lost at the fused cutoff. A future bounded study should target those stages first and report paired fact coverage, language and family effects, and strictly verified citations. Reserve native latency and resource verification for a candidate that clears offline quality gates. Keep the two observed production packing misses as diagnostic examples rather than tuning targets.
