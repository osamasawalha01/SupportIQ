# SupportIQ architecture

This document describes the approved direction and planned component boundaries. The repository is currently a Python and uv scaffold. Stage 1 begins with an offline data pipeline and a benchmark. Later stages add the runtime one boundary at a time.

## Offline data and release pipeline

```text
Official Cloudflare MDX at a pinned commit + curated source manifest
  -> verified raw snapshot -> parse, clean, classify, enrich, deduplicate
  -> validate documents -> chunk by structure -> validate JSONL and provenance
  -> versioned corpus release -> eligible input for retrieval indexing

Human-authored scenarios + frozen corpus release
  -> grouped language variants and expected outcomes -> human review
  -> versioned development and held-out benchmark
```

The ingestion manifest records the upstream commit and selected files. Extracted sections link back to a source path and location. Each chunk preserves its document identity, heading path, and source references. A citation can display a verified canonical URL and retain an immutable upstream revision and source locator for evaluation and debugging. Referenced partials that contribute evidence carry their own lineage. The roadmap defines the release and incremental rebuild checks. [Cloudflare docs repository conventions](https://github.com/cloudflare/cloudflare-docs/blob/production/AGENTS.md)

The public knowledge release and benchmark are independent data products. Benchmark prompts, rubrics, and review records stay outside ingestion and search indexes. Assign the split at the scenario level so all four language variants move together. Evaluation runs identify the exact corpus and benchmark release used.

## Planned request path

```text
Streamlit or later React UI -> FastAPI -> server-resolved request scope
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
| Operational storage | Use PostgreSQL for scoped feedback, unanswered cases, review records, and release references. Keep corpus files independently rebuildable. |
| Evaluation and monitoring | Use MLflow to track corpus and benchmark IDs, model revisions, retrieval and generation settings, measured metrics, and run artifacts. Surface AI quality, data quality, and system health in the dashboard. |
| Delivery and deployment | Use Streamlit for the initial UI, then React and TypeScript. Use Docker Compose for a reproducible local deployment and GitHub Actions for automated checks. |

## Trust boundaries

- Separate public Cloudflare content from user requests, conversation state, telemetry, and feedback. If private corpora are introduced, assign each a scope and enforce it before retrieval across dense and lexical paths and through caches, persistence, exports, and review tools. Derive access scope on the server.
- Treat retrieved text and user input as untrusted data. Constrain source acquisition to the approved upstream and selected files. Parse MDX without executing imports, JSX, or expressions. Validate inputs, outputs, and citation identifiers at each boundary.
- Restrict telemetry and review access. Redact secrets and personal data, limit stored content and retention, and keep the feedback workflow separate from corpus publishing. A reviewer approves any knowledge change before a new release.
- Before deployment, verify authentication, authorization, secret handling, rate limits, least privilege, logging and retention, transport security, and isolation between scopes. Keep development and evaluation artifacts out of runtime discovery and indexing.
- Introduce MCP only after approval for Stage 6. Use explicitly authorized, read-only DNS and SSL/TLS operations with bounded input, target and egress restrictions, timeouts, and audit records. Tool responses remain separate from document evidence.

## Feedback and continuous monitoring

Capture structured feedback with outcome, reason, run and corpus IDs, and evidence references. Route abstentions and unanswered cases into review after redaction. Cluster recurring issues, let reviewers distinguish missing documentation from retrieval or workflow failures, and record the resulting change and release. The dashboard will track quality by language and expected outcome, corpus validation and freshness, and operational measures such as latency and errors. Each metric will carry a definition, denominator, and evaluation or observation window.
