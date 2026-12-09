# SupportIQ architecture

This document describes the approved direction and component boundaries. Stage 1.1 contains versioned schema contracts and unit tests. Stage 1.2 captured the approved shortlist as original pinned bytes with a provenance manifest. The committed Stage 1.3 analysis informs Stage 1.4, which prepares whole articles with source maps and review artifacts.

Stage 1.4 uses the verified acquisition artifact as its trust boundary. It expands literal, allowlisted partials at the same revision and records which output lines came from which source file and inclusive line range. The prepared document contract carries the acquisition category and preserves compatibility with the existing v1 document and benchmark contracts. [Preprocessing design and commands](STAGE_1_4_PREPROCESSING.md)

## Offline data and release pipeline

```text
Official Cloudflare MDX at a pinned commit + curated source manifest
  -> verified raw snapshot -> read-only EDA and review
  -> parse, clean, classify, enrich, deduplicate
  -> validate documents -> chunk by structure -> validate JSONL and provenance
  -> versioned corpus release -> eligible input for retrieval indexing

Human-authored scenarios + frozen corpus release
  -> grouped language variants and expected outcomes -> human review
  -> versioned development and held-out benchmark
```

The ingestion manifest records the upstream commit and selected files. Extracted sections link back to a source path and location. Each chunk preserves its document identity, heading path, and source references. A citation can display a verified canonical URL and retain an immutable upstream revision and source locator for evaluation and debugging. Referenced partials that contribute evidence carry their own lineage. The roadmap defines the release and incremental rebuild checks. [Cloudflare docs repository conventions](https://github.com/cloudflare/cloudflare-docs/blob/production/AGENTS.md)

Validate the full pipeline with 33 primary articles across the six approved categories. Expand to approximately 150 curated articles from the same pinned revision before comparing retrieval configurations. The acquisition categories describe the corpus. The original benchmark policy fixes DNS, SSL/TLS, and HTTP independently of future taxonomy growth. Plan immutable releases with manifest-based change and removal detection, and retain a verified prior release for rollback.

The public knowledge release and benchmark are independent data products. Benchmark prompts, rubrics, and review records stay outside ingestion and search indexes. Preserve the versioned 30-scenario pilot and group the expanded benchmark's 100 scenarios by intent family, with 60 development and 40 untouched held-out groups. Keep all four language variants of a scenario together. Human reviewers verify expected behavior and source-level gold evidence anchored to a commit, path, and section or line range. A later release check maps that evidence to the active chunks. Evaluation runs identify the exact corpus and benchmark release used.

## Planned request path

```text
React or Streamlit UI -> FastAPI -> server-resolved request scope
  -> LangGraph workflow -> scoped retrieval -> evidence selection
  -> local generation when needed -> response and citation validation
  -> answer, clarification request, or abstention
```

Use simple provider-neutral records for chunks, scoped queries, evidence, citations, and outcomes. Keep provider types in adapters and validate external boundaries with Pydantic. Introduce interfaces where the active stage has an implementation or a concrete need to swap providers.

The initial local workflow uses a server-configured public corpus scope. A deployment that exposes user data or private corpora derives access scope from authenticated identity before it can retrieve evidence or load conversation state.

| Boundary | Planned implementation and responsibility |
| --- | --- |
| Embedding and retrieval | Compare BGE-M3 and Qwen3-Embedding-0.6B on the same corpus. Use PyTorch and FlagEmbedding where applicable, Qdrant for dense search, and BM25 for lexical search. Compare hybrid fusion and optional BGE-Reranker-v2-M3 on development data. Keep scoring and thresholds outside the domain contract. |
| Answer workflow | Use LangGraph for routing and LangChain adapters where useful. Run Qwen3.5-4B locally in Ollama for supported generation. Choose clarification for materially missing context and abstention for insufficient evidence or scope. Validate that citations resolve to retrieved evidence within the active scope and check that the evidence supports the response. |
| Operational storage | Native PostgreSQL is optional. Provider-independent repositories store scoped observations, structured feedback, redacted unanswered signals and development receipt identities. MLflow retains experiment metrics. Keep corpus files independently rebuildable. [Persistence design](STAGE_4_3_PERSISTENCE.md) |
| Evaluation and monitoring | Use MLflow to track corpus and benchmark IDs, model revisions, retrieval and generation settings, measured metrics, and run artifacts. Surface AI quality, data quality, and system health in the dashboard. |
| Delivery and deployment | Use Streamlit for the initial UI, then React and TypeScript. Use Docker Compose for a reproducible local deployment and GitHub Actions for automated checks. |

The development RTX 3060 Laptop GPU has 6 GiB of VRAM. Profile embedding and generation separately, begin with single-request concurrency and bounded context, and select precision and model residency from measured quality, latency, and memory use.

The pinned loopback Ollama adapter checks the fully rendered prompt against the native tokenizer and verifies token telemetry before accepting a draft. The experimental typed LangGraph workflow uses provider-neutral contracts to retrieve scoped evidence, issue citation IDs, and route answers, clarifications, and abstentions. It checks citation provenance independently from semantic support and keeps execution failures separate. Restricted evidence needs a verified complement before it may be used. The evidence-first MVP reuses deterministic retrieval and evidence checks while generator adoption remains paused. [Local generation controls](STAGE_3_1_LOCAL_GENERATION.md) · [Grounded workflow closeout](STAGE_3_2_GROUNDED_RAG.md#closeout)

The selected retrieval path uses the original query, scoped BM25 and Qwen3 dense search, reciprocal rank fusion, and rank-order whole-chunk packing. The evidence API defaults to the 3,000-estimated-token profile. That profile pins the original retrieval configuration and changes only its packing budget. The 2,000-token configuration remains the evaluation baseline and explicit rollback profile. Expansion, decomposition, and native-cost packing remain development experiments. The evidence-first path runs with Ollama stopped. [Default profile](../config/retrieval/cloudflare-stage41-budget3000.json) · [Baseline configuration](../config/retrieval/cloudflare-selected.json)

The evidence MVP exposes typed FastAPI contracts over loopback. A single worker owns the verified corpus, encoder, and Qdrant index. The service filters restricted passages, issues source references, and distinguishes empty evidence from transport and retrieval errors. Optional structured feedback uses a separate, bounded PostgreSQL worker and a short-lived capability issued only after persistence. [Evidence MVP](STAGE_3_4_EVIDENCE_MVP.md) · [Structured feedback](STAGE_4_3_FEEDBACK.md)

With `--frontend`, the evidence listener serves the built React workspace on the same origin as its API. Explicit page routes and a confined asset mount keep frontend navigation separate from API responses. Browser POSTs undergo origin and Fetch Metadata checks before the existing handlers. The feedback repository independently checks capability validity and citation ownership. The browser bounds response reads, checks response shapes and citation destinations, and keeps results and grants in memory. The contract build verifies TypeScript types against the FastAPI definitions. Streamlit provides a fallback for search and feedback. [React workspace](STAGE_5_2_EVIDENCE_WEB.md) · [Contract build](STAGE_5_1_FRONTEND.md)

Stage 4.1 accepted and promoted the larger evidence pack after verifying the same retrieval inputs, eligible evidence, serial latency, and rollback. Generated answers remain disabled following the Stage 3.5 feasibility results. Experimental generation adapters remain outside the evidence MVP. A future streaming workflow may emit processing statuses immediately and must buffer answer content until grounding and citations pass verification. [Stage 4.1 closeout](STAGE_4_1_RETRIEVAL_RUNTIME.md)

## Trust boundaries

- Separate public Cloudflare content from user requests, conversation state, telemetry, and feedback. If private corpora are introduced, assign each a scope and enforce it before retrieval across dense and lexical paths and through caches, persistence, exports, and review tools. Derive access scope on the server.
- Treat retrieved text and user input as untrusted data. Constrain source acquisition to the approved upstream and selected files. Parse MDX without executing imports, JSX, or expressions. Validate inputs, outputs, and citation identifiers at each boundary.
- Restrict telemetry and review access. Redact secrets and personal data, limit stored content and retention, and keep the feedback workflow separate from corpus publishing. A reviewer approves any knowledge change before a new release.
- Before deployment, verify authentication, authorization, secret handling, rate limits, least privilege, logging and retention, transport security, and isolation between scopes. Keep development and evaluation artifacts out of runtime discovery and indexing.
- Introduce MCP only after approval for Stage 6. Use explicitly authorized, read-only DNS and SSL/TLS operations with bounded input, target and egress restrictions, timeouts, and audit records. Tool responses remain separate from document evidence.

## Feedback and continuous monitoring

Optional request telemetry uses a bounded in-process queue and a background writer for each listener. Fixed event fields cover readiness, latency, worker saturation, and grant diagnostics without storing request payloads, capabilities, or protected operational metrics. The server records grant issuance and leaves browser receipt unobserved. Ambiguous commits and unclassified failures retain explicit outcomes. Startup and idle maintenance enforce retention under normal operation. The three supported writer prefixes together allow up to 24 MiB of logs. [Observability runbook](STAGE_5_4_OBSERVABILITY.md)

Capture structured feedback and redacted unanswered signals with release and retrieval profile identities and scoped evidence references. The optional PostgreSQL review repository groups signals deterministically outside the evidence search path. A shared-source bucket is a review queue. Incident merges require explicit owner authorization and release and profile compatibility. Confirm a corpus gap only after reviewing a reproducible public or synthetic case and resolving the pinned source. Deletion or expiry withdraws dependent review state. Corpus changes follow the separate release process. [Owner review and verification](STAGE_4_4_PHASE_3.md)

Stage 4.5 must authenticate the owner server-side and bind the authorized review domain to its dedicated database. Keep the dashboard credential server-side and deny owner access based on a feedback capability or browser-selected scope. Use typed aggregates with fixed, nonoverlapping UTC cohorts, controlled dimensions, and complementary suppression. Revalidate a disclosed cohort on refresh and withdraw it without replacement when deletion or expiry changes the contributing population. Test whether comparing windows, filters, or snapshots reveals individual outcomes before broadening access or offering exports. Keep raw records and credentials out of dashboard exports and logs. [Aggregate privacy limitation](STAGE_4_4_PHASE_3.md#aggregate-differencing-limitation)

The dashboard receipt views distinguish historical development metrics, synthetic evaluations, and unavailable runtime generation metrics. Operational reporting uses fixed cohorts and explicit disclosure states. Each metric carries a definition, denominator, and evaluation or observation window. The dashboard uses a separate read-only database login. Review mutations remain under the reviewer credential. [Dashboard metric catalogue and privacy contract](STAGE_4_5_PHASE_1.md)

The bilingual Streamlit dashboard calls the typed dashboard API from its server process. It keeps the owner bearer in session memory and revalidates active views without caching operational counts. Historical and synthetic results come from verified receipt views. Evidence search runs independently. [Dashboard UI and trusted recovery](STAGE_4_5_PHASE_3.md)

The React owner gateway runs on a trusted HTTPS loopback origin, either on a CPU-only listener or on the evidence listener. It maps opaque browser sessions to upstream owner credentials in bounded server memory. Exact-origin and Fetch Metadata checks protect browser routes, with session-bound CSRF validation for logout and operational disclosure. Passive revalidation preserves the idle deadlines at both session layers. The dashboard API makes disclosure decisions through the existing read-only PostgreSQL role and SQLite guard. [React owner gateway](STAGE_5_3_OWNER_WEB.md)

Stage 4.6 exercised the real HTTP and persistence boundaries with frozen CPU rankings at the retrieval input. The evidence API applied its normal packing, eligibility, and provenance checks. The trial followed the same observation through scoped feedback, owner review, dashboard disclosure, deletion, and restore. On restore, the operator must replay deletion and retention and initialize a fresh guard before serving operational counts. Use the earlier live retrieval receipts for latency and resource measurements. The controlled overlap tests cover correctness under lock contention. [Integration acceptance](STAGE_4_6_ACCEPTANCE.md) · [Live retrieval acceptance](STAGE_4_1_RETRIEVAL_RUNTIME.md)

Integrity and security checks are release gates. AI quality and performance targets are provisional until measured on development data. Freeze the targets before evaluating the final held-out set. The roadmap assigns unit, component, integration, and end-to-end checks to the stages that own their boundaries.
