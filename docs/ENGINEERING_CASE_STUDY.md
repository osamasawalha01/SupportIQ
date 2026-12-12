# SupportIQ engineering case study

## Ground the support workspace before enabling answers

The goal was to make official Cloudflare documentation accessible from English and Arabic support questions on a Windows laptop with 16 GiB RAM and an RTX 3060 Laptop GPU with 6 GiB VRAM. The supported product returns ranked excerpts with exact source references. Local and opt-in cloud generation trials did not meet their quality gates, so generated answers and answer streaming remain disabled. The reviewer can still inspect evidence, report a problem, and follow the resulting signal through an authorized knowledge review. [Generator feasibility](STAGE_3_5_CLOSEOUT.md) · [Product walkthrough](PORTFOLIO_WALKTHROUGH.md)

## Build a traceable corpus and a small runtime

The ingestion pipeline pins the upstream revision, verifies the selected articles and transitively required partials, parses supported MDX without executing upstream code, and preserves provenance through normalization, metadata enrichment, and chunking. The immutable release contains 152 articles and 1,243 chunks. Each card retains a canonical source and pinned source ranges. Evidence eligibility is checked before issuance.

A single worker owns the BM25 index, Qwen3-Embedding-0.6B query encoder, and persisted local Qdrant index. Equal-weight RRF with `k=60` combines 20 candidates per branch into 20 fused results. Whole chunks are packed in rank order within 3,000 estimated tokens. CPU and CUDA query modes use the same verified CUDA-built index. Provider-independent contracts isolate data and business logic from retrieval, persistence, and UI adapters. React is the primary interface and Streamlit remains a fallback. [Architecture](ARCHITECTURE.md) · [Preferred profile](../config/retrieval/cloudflare-stage41-budget3000.json)

## Evaluate evidence with pinned facts

The AI-assisted, owner-accepted development benchmark contains 60 scenarios, 48 families, and 240 formulations in English, Modern Standard Arabic, Jordanian Arabic, and mixed Arabic-English. The 120 answerable formulations are the denominator for complete evidence. Scoring maps required facts to pinned passage sets, permits approved alternatives, and requires joint evidence where applicable. The four formulations per scenario are paired. Gold mappings remain outside runtime selection.

| Experiment | Complete overall | Complete multi-document | Outcome |
| --- | ---: | ---: | --- |
| Stage 2 BM25 at 2,000 estimates | 84/120 | 25/48 | Lexical control |
| Stage 2 BM25 + Qwen3 at 2,000 | 93/120 | 26/48 | Selected hybrid |
| Stage 4.1 budget promotion to 3,000 | **99/120** | **30/48 (62.5%)** | Six paired gains, zero losses, no language regression |
| Final depth-30 and prefix fusion variants at 3,000 | 98–99/120 | 30/48 | No variant promoted |
| Final packing variants at 3,000 | 92–99/120 | 30/48 | No variant promoted |

The promoted profile reached 69/72 on straightforward questions. English, MSA, Jordanian, and mixed results were 26/30, 24/30, 24/30, and 25/30. These are development evidence scores. Independent adjudication is pending, and sealed held-out evaluation is deferred. [Evaluation receipt](STAGE_4_2_DEVELOPMENT_EVALUATION.md) · [Historical comparison](STAGE_2_4_RETRIEVAL_SELECTION.md)

The failure audit assigned 17 of 21 misses to the candidate union, two to the fusion cutoff, and two to packing. Depth 30 exposed six additional complete unions. Its permitted gold-assisted union ceiling was 109/120 overall and 39/48 multi-document, while the tested new-tail top 20 could reach only 104/120 and 35/48 even with ideal packing. Ordinary depth-30 RRF gained a mixed WAF case and lost a Jordanian diagnostic case. The late-rank reserve recovered one English signed-delegation case and displaced two existing successes. The document cap lost seven. Tests of BGE reranking, multilingual expansion, decomposition, and native-token packing also failed to justify adoption under their respective protocols. The final CPU replays reproduced byte-identical outputs and observed zero citation or restriction violations. Retaining depth-20 rank-order packing limits complexity and preserves measured behavior. [Failure attribution and experiment records](RETRIEVAL_OPTIMIZATION_CLOSEOUT.md)

## Interpret each performance result in its own scope

| Verification mode | Measured result | Scope |
| --- | --- | --- |
| Native CPU/CUDA comparison | 200.299 ms CPU and 126.768 ms CUDA serial retrieval p95, 12 requests per device. All paired rankings matched. CUDA peak board VRAM was 1,293 MiB. | Specific workstation and pinned queries, model, index and profile. |
| Separate native memory trial | Interpreter lifetime peak working set was 3,987.2 MiB CPU and 3,286.9 MiB CUDA. Peak sampled owned process-tree working set was 3,787.6 MiB CPU and 3,231.0 MiB CUDA. | One cold process start, warm-up, and one query per device. The OS lifetime peak and sampled tree peak use different measurement boundaries. |
| Historical disconnected service trial | 30 successful searches, 30 busy responses, zero unexpected failures, and 109 ms p95 for successful requests. | Two clients on the Stage 5.5 package. Supports one active search. Combined or multi-user capacity was unmeasured. |
| Final standalone package smoke | Readiness in 125.875 s. Verified 11 English and 12 Arabic evidence cards, CPU indication in both locales, and clean shutdown. | Fresh CPU installation on a connected host, with one request per language. The Python socket guard does not observe arbitrary native traffic. |
| Historical dashboard validation | 149.8 ms action-to-render p95, 109.66 MiB incremental API/gateway working set above the shell baseline. | 30 serial transitions on Windows Edge with disposable PostgreSQL. Browser RAM was measured separately. |
| Synthetic diagnostics | 30 disconnected serial fixtures passed the five-second, 32 KiB, and 192 MiB gates. A separate observer trial qualified TCP/UDP loopback in both address families. | The original capture has partial UDP evidence. Controlled live DNS/TLS remains deferred. |

The first device benchmark accidentally attributed memory to the Windows Python launcher. It preserved valid ranking and latency results, while the targeted follow-up bound the actual interpreter and its descendants to a Windows Job Object, reconciled the CPython helper, and verified cleanup. This separates latency evidence from the corrected memory evidence. [Device trials](STAGE_7_2_ACCEPTANCE_GATES.md) · [Disconnected trial](STAGE_5_5_NATIVE_RELEASE.md#acceptance-evidence) · [Dashboard trial](STAGE_5_3_OWNER_WEB.md#native-dashboard-trial) · [Diagnostic acceptance](STAGE_6_4_NATIVE_ACCEPTANCE.md)

## Make verification and privacy part of delivery

- **Authenticated assets.** Setup checks archive and manifest hashes from an independently trusted receipt. The application binds the corpus and index to its embedded asset manifest and verifies persisted files before opening Qdrant. It binds the index to the model specification and verifies the pinned safetensors and tokenizer before initialization. Supported loading is offline with remote code disabled. This depends on a private local workspace without untrusted writers. [Release provenance](PORTFOLIO_RELEASE_PROVENANCE.md)
- **Scoped feedback and review.** Short-lived capabilities bind structured feedback to a stored observation and eligible citation. PostgreSQL outages leave evidence search available. A separate owner HTTPS gateway authenticates opaque sessions with expiry, revocation, and CSRF checks. A read-only dashboard role and SQLite disclosure guard control operational cohorts. Deletion or expiry can withdraw a disclosed cohort, and backup recovery requires trusted operator reconciliation. Review buckets support human investigation. Failed synthetic merge precision kept automated incident merging out of production. [Security boundaries](SECURITY.md) · [Integration acceptance](STAGE_4_6_ACCEPTANCE.md) · [Clustering comparison](STAGE_4_4_PHASE_2.md)
- **Restricted dependency risk.** Torch 2.10.0 and Transformers 4.57.6 remain pinned under the owner's limited residual-risk acceptance. The eight advisory dispositions remain documented. The supported workflow excludes arbitrary model repositories, checkpoints, adapters, and custom code. Compatibility testing of a modernized encoder and index is a separate milestone. [Advisory dispositions](STAGE_7_2_ACCEPTANCE_GATES.md#advisory-dispositions)

The next evidence priorities are independent benchmark adjudication and a separately approved sealed held-out evaluation. Manual bilingual screen-reader verification, broader network containment evidence, live diagnostic acceptance, and generated-answer quality remain open. The portfolio package demonstrates a local evidence workflow within its measured operating limits. [Verification index](VERIFICATION_INDEX.md)
