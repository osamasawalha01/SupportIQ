# SupportIQ architecture

This document describes the supported native evidence workspace, its experimental components, and the optional diagnostic integration. The [project state](PROJECT_STATE.md) identifies the active versions and review gate. The [security guide](SECURITY.md) distinguishes enforced controls from later integration requirements.

Stage 1.4 uses the verified acquisition artifact as its trust boundary. It expands literal, allowlisted partials at the same revision and records which output lines came from which source file and inclusive line range. The prepared document contract carries the acquisition category and preserves compatibility with the existing v1 document and benchmark contracts. [Preprocessing design and commands](STAGE_1_4_PREPROCESSING.md)

## Authenticated application

The combined HTTPS listener maps a session to either the existing upstream Admin grant or an active local user record. Replacing a user record invalidates its session bindings. Browser chat uses bounded POSTs, CSRF and newline-delimited JSON. The server issues handles and maps them to private operational scopes before storage. It accepts no client-supplied role, account ID or database scope. Only the separate evidence demo returns excerpts.

The authenticated customer workflow uses server-side greeting and clarification decisions. The tab supplies bounded context from completed searches in that conversation. It can explicitly continue the issue or start afresh with replacement details. Follow-up cues remain narrow. Resolution closes that context segment and cancellation withdraws delivery while an admitted native worker keeps its slot until it finishes. The combined query limit remains 2,000 characters. The standalone evidence demo retains its own local fallback. The [local comparison](ENGINEERING_LOG.md#adam-context-comparison) did not qualify semantic routing.

A qualified engine would route intent, draft against issued passages, check language and safety, and assess the complete answer before any claim frame. There is no installed semantic router or qualified engine. Missing-detail feedback is a human review signal. The customer interface offers support contact guidance. Live handoff is outstanding.

The Admin provider preference is local configuration only. The server checks for a matching local tag or the presence of a provider credential. Neither proves access, free quota, performance or qualification. The application registers no generation engine. Cloud evaluation runners remain separate from serving.

With monitoring enabled, migration `0005_conversation_events` combines redacted events and review signals in a reviewer-only view. The Admin conversation panel summarizes up to 50 recent conversations in 30 days. The separate fixed-cohort aggregate path retains its disclosure guard. A completed response here is a recorded greeting, clarification or successful search including an empty result. The mean search time averages recorded retrieval milliseconds over successful searches only. Browser elapsed time includes request and delivery overhead. None of these counters establishes answer quality or customer receipt. Raw message content stays out of PostgreSQL.

## Offline data and release pipeline

```mermaid
flowchart LR
    MDX["Pinned Cloudflare MDX and curated selection"] --> RAW["Verify raw snapshot and dependencies"]
    RAW --> PREP["Parse without execution, normalize and enrich"]
    PREP --> CHUNK["Structure-aware chunks and source ranges"]
    CHUNK --> REL["Immutable corpus release"]
    REL --> INDEX["Build and verify local index"]
    REL --> MAP["Map required facts to pinned source ranges"]
    DEV["AI-assisted development scenarios and paired languages"] --> MAP
    INDEX --> RANK["Saved retrieval rankings"]
    RANK --> REPLAY["Offline replay and evidence scorer"]
    MAP --> REPLAY
    REPLAY --> REP["Evaluation receipts and local MLflow"]
```

Benchmark mappings inform offline scoring only. The owner accepted the development set. Independent human adjudication is pending, and the sealed holdout is deferred.

The ingestion manifest records the upstream commit and selected files. Extracted sections link back to a source path and location. Each chunk preserves its document identity, heading path, and source references. A citation can display a verified canonical URL and retain an immutable upstream revision and source locator for evaluation and debugging. Referenced partials that contribute evidence carry their own lineage. The roadmap defines the release and incremental rebuild checks. [Cloudflare docs repository conventions](https://github.com/cloudflare/cloudflare-docs/blob/production/AGENTS.md)

The 33-article pilot validated the pipeline across the six approved categories. The active expanded release contains 152 articles and 1,243 chunks. Acquisition categories describe the corpus. The original benchmark policy fixes DNS, SSL/TLS, and HTTP independently of taxonomy growth. Immutable releases use manifest-based change detection and verified pointer rollback. [Corpus release](STAGE_1_7_4_RELEASES.md)

The public knowledge release and benchmark are independent data products. Benchmark prompts, rubrics, and review records stay outside ingestion and search indexes. Preserve the 30-scenario v1 policy and the owner-accepted AI-assisted v2 development set of 60 groups in 48 families with four formulations per group. Forty held-out groups remain planned and deferred. Independent human adjudication, cross-split verification, and sealing remain pending. Evaluation maps reviewed source ranges to the active chunks and records both release identities. [Benchmark protocol](STAGE_1_8_1_BENCHMARK_PROTOCOL.md) · [Development evaluation](STAGE_4_2_DEVELOPMENT_EVALUATION.md)

## Supported request path

```mermaid
flowchart TD
    UI["Bilingual React or Streamlit"] --> API["Loopback evidence API and server-selected scope"]
    API --> W["One retrieval worker"]
    W --> BM["BM25"]
    W --> D["Auto / CPU / CUDA query encoder and verified local Qdrant"]
    BM --> RRF["RRF top 20"]
    D --> RRF
    RRF --> PACK["Whole-chunk rank-order pack, 3,000 estimated tokens"]
    PACK --> CARD["Eligibility checks and pinned citations"]
    CARD --> UI
    CARD -. "Optional observation and structured feedback" .-> PG["Native PostgreSQL"]
    PG --> REV["Separate authorized reviewer workflow"]
    PG --> GUARD["Read-only aggregate access and disclosure guard"]
    GUARD --> DASH["CPU dashboard API"]
    REC["Verified historical and synthetic receipts"] --> DASH
    DASH --> OWNER["Admin HTTPS gateway or Streamlit dashboard"]
```

Use simple provider-neutral records for chunks, scoped queries, evidence, citations, and outcomes. Keep provider types in adapters and validate external boundaries with Pydantic. Introduce interfaces where the active stage has an implementation or a concrete need to swap providers.

The initial local workflow uses a server-configured public corpus scope. A deployment that exposes user data or private corpora derives access scope from authenticated identity before it can retrieve evidence or load conversation state.

| Boundary | Implementation and responsibility |
| --- | --- |
| Embedding and retrieval | BM25 and PyTorch Qwen3-Embedding-0.6B with local Qdrant supply active retrieval. BGE-M3 is a retained comparator. BGE reranking was rejected for runtime adoption. Scoring remains outside the runtime path. |
| Answer workflow | LangGraph, LangChain, Ollama, and opt-in Groq paths are retained for experiment reproduction. Generated answers are disabled. Verified grounded answers, clarification, abstention, and buffered answer streaming remain deferred. |
| Operational storage | Native PostgreSQL is optional. Provider-independent repositories store scoped observations, structured feedback, redacted unanswered signals and development receipt identities. MLflow retains experiment metrics. Keep corpus files independently rebuildable. [Persistence design](STAGE_4_3_PERSISTENCE.md) |
| Evaluation and monitoring | Local MLflow records versioned experiment results. The CPU dashboard distinguishes verified historical metrics, synthetic evaluations, privacy-protected operational aggregates, and unavailable runtime quality. |
| Delivery and deployment | React and TypeScript are the primary local workspace. Streamlit remains a verified fallback. Windows is the native release target. GitHub Actions checks CPU portability and frontend builds on Ubuntu. Docker Compose is deferred. [Native release](STAGE_5_5_NATIVE_RELEASE.md) |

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
- Keep Stage 6 diagnostics disabled by default and outside the search path. An explicitly configured HTTPS Admin gateway binds one catalog target and operation to a private MCP peer. The peer delegates to the existing one-shot DNS/TLS supervisor. The gateway retains the slot until it confirms the peer and its descendants have exited. The React owner panel presents diagnostic observations separately from pinned evidence. The implementation passed disconnected synthetic acceptance, and a separate capture qualified loopback observation. Live acceptance is deferred pending renewed owner approval and a verified isolated default-deny route. [Diagnostic policy](STAGE_6_1_DIAGNOSTIC_POLICY.md) · [Phase 6.2 worker](STAGE_6_2_DIAGNOSTIC_ADAPTERS.md) · [Private bridge](STAGE_6_3_PRIVATE_MCP.md) · [Stage 6 closeout](STAGE_6_4_NATIVE_ACCEPTANCE.md)
- Resolve the evidence query encoder device at service startup and expose its effective value through readiness. Verify the original index as built and use the same release, model, encoder code, tokenizer limits and backend versions for CPU query encoding. CPU inference uses FP32 with the verified CUDA-built vectors. Device selection does not change the retrieval interface, evidence restrictions or ranking configuration. [Phase 7.2 review](STAGE_7_2_PORTFOLIO_PACKAGE.md)

## Feedback and continuous monitoring

Optional request telemetry uses a bounded in-process queue and a background writer for each listener. Fixed event fields cover readiness, latency, worker saturation, and grant diagnostics without storing request payloads, capabilities, or protected operational metrics. The server records grant issuance and leaves browser receipt unobserved. Ambiguous commits and unclassified failures retain explicit outcomes. Startup and idle maintenance enforce retention under normal operation. The three supported writer prefixes together allow up to 24 MiB of logs. [Observability runbook](STAGE_5_4_OBSERVABILITY.md)

Capture structured feedback and redacted unanswered signals with release and retrieval profile identities and scoped evidence references. The optional PostgreSQL review repository groups signals deterministically outside the evidence search path. A shared-source bucket is a review queue. Incident merges require explicit owner authorization and release and profile compatibility. Confirm a corpus gap only after reviewing a reproducible public or synthetic case and resolving the pinned source. Deletion or expiry withdraws dependent review state. Corpus changes follow the separate release process. [Owner review and verification](STAGE_4_4_PHASE_3.md)

The dashboard authenticates the Admin server-side and binds the authorized review domain to its dedicated database. Feedback capabilities and browser-selected values confer no Admin scope. Typed aggregates use fixed, nonoverlapping UTC cohorts with suppression. The release guard withdraws a previously disclosed cohort without replacement when deletion or expiry changes membership. Review differencing risk before any expansion of windows, filters, or exports. Keep raw records and credentials out of dashboard exports and logs. [Aggregate privacy limitation](STAGE_4_4_PHASE_3.md#aggregate-differencing-limitation)

The dashboard receipt views distinguish historical development metrics, synthetic evaluations, and unavailable runtime generation metrics. Operational reporting uses fixed cohorts and explicit disclosure states. Each metric carries a definition, denominator, and evaluation or observation window. The dashboard uses a separate read-only database login. Review mutations remain under the reviewer credential. [Dashboard metric catalogue and privacy contract](STAGE_4_5_PHASE_1.md)

The legacy Streamlit dashboard uses the secret-only sign-in flow and calls the typed dashboard API from its server process. It keeps the Admin bearer in session memory and revalidates active views without caching operational counts. Use the React HTTPS workspace for named accounts. The legacy flow cannot sign in to a service configured for a local Admin account. [Legacy dashboard UI](STAGE_4_5_PHASE_3.md)

The React Admin gateway runs on a trusted HTTPS loopback origin, either on a CPU-only listener or on the evidence listener. It maps opaque browser sessions to upstream Admin credentials in bounded server memory. Exact-origin and Fetch Metadata checks protect browser routes, with session-bound CSRF validation for logout and operational disclosure. Passive revalidation preserves the idle deadlines at both session layers. The dashboard API makes disclosure decisions through the existing read-only PostgreSQL role and SQLite guard. [React Admin gateway](STAGE_5_3_OWNER_WEB.md)

Stage 4.6 exercised the real HTTP and persistence boundaries with frozen CPU rankings at the retrieval input. The evidence API applied its normal packing, eligibility, and provenance checks. The trial followed the same observation through scoped feedback, owner review, dashboard disclosure, deletion, and restore. On restore, the operator must replay deletion and retention and initialize a fresh guard before serving operational counts. Use the earlier live retrieval receipts for latency and resource measurements. The controlled overlap tests cover correctness under lock contention. [Integration acceptance](STAGE_4_6_ACCEPTANCE.md) · [Live retrieval acceptance](STAGE_4_1_RETRIEVAL_RUNTIME.md)

Integrity and security checks are release gates. AI quality and performance targets are provisional until measured on development data. Freeze the targets before evaluating the final held-out set. The roadmap assigns unit, component, integration, and end-to-end checks to the stages that own their boundaries.
