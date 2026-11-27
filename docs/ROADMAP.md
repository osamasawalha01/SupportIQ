# SupportIQ roadmap

The project owner approved the Stage 1 plan and authorized Stage 1.1. Each subsequent stage starts after the project owner reviews the preceding stage and approves the transition. The project owner must also approve changes to the architecture before they are implemented.

| Stage | Scope | Evidence for review |
| --- | --- | --- |
| 1. Data engineering and benchmark | Curate official Cloudflare MDX. Build the data pipeline and freeze the corpus and grouped multilingual benchmark. | A reproducible corpus, data quality report, documented rebuild checks, and human-reviewed benchmark. |
| 2. Retrieval engineering | Compare BM25, dense search with BGE-M3 and Qwen3-Embedding-0.6B, hybrid retrieval in conjunction with Qdrant, and optional BGE reranking. | MLflow runs with versioned inputs and settings, Recall@k or rank metrics by language, latency and local resource use, and a justified configuration choice. Use development results for tuning. |
| 3. Local answer workflow | Connect Ollama and Qwen3.5-4B to a LangGraph answer, clarify, or abstain workflow, with structured API responses and citation validation. | Demonstrated workflow outcomes, citation integrity and support checks, and documented failures under missing or insufficient evidence. |
| 4. Evaluation and feedback | Evaluate end-to-end behavior on the held-out split after settings are fixed. Store structured feedback and unanswered cases in PostgreSQL. Cluster recurring gaps for human review and build the initial Streamlit monitoring dashboard. | Measured results by language and outcome, a traceable gap review loop, and dashboard panels for AI quality, data quality, and system health. |
| 5. UI, security, and delivery | Improve the support and review UI, with React and TypeScript as the later UI stack. Harden the FastAPI service and automate checks and deployment using GitHub Actions and Docker Compose. | A repeatable deployment, Arabic and mixed-direction UI checks, scope isolation tests, operational controls, and CI checks. |
| 6. Controlled diagnostics | Add authorized, read-only DNS and SSL/TLS diagnostics through MCP. | Scoped tool access, target restrictions, bounded execution, auditing, and tests that confirm disallowed operations are blocked. |

## Stage 1 implementation plan

### Stage 1.1. Project and schema foundation

Create the Python package and test directories. Select and justify the minimum dependencies for schema validation and automated checks. Define versioned document, metadata, chunk, and benchmark records and test their validation. Review the structure, contracts, dependency choices, and test results with the project owner before moving to acquisition or preprocessing.

### Remaining Stage 1 work

#### 1. Curate and acquire the source snapshot

- Select roughly 10 articles per topic. Prioritize concrete troubleshooting and just enough reference material to interpret it. Review scope overlaps such as TLS-related HTTP errors and assign one primary topic for reporting. The proposed release target is 27–33 distinct retained articles, with at least eight per topic. [DNS troubleshooting](https://developers.cloudflare.com/dns/troubleshooting/dns-issues/) · [SSL/TLS troubleshooting](https://developers.cloudflare.com/ssl/troubleshooting/) · [HTTP status codes](https://developers.cloudflare.com/support/troubleshooting/http-status-codes/)
- Record one full upstream commit SHA and a curated allowlist with repository-relative MDX paths, canonical URLs, topic labels, and selection rationale. Verify that each route resolves to the intended documentation page. Record attribution and license exceptions. Follow only reviewed references needed for content extraction, including supported MDX partials pinned to the same commit. [Official source repository](https://github.com/cloudflare/cloudflare-docs) · [Cloudflare Render component](https://developers.cloudflare.com/style-guide/build-the-page/components/render/)
- Build an explicit acquisition operation that fetches the selected paths and approved dependencies from the official repository, stores original bytes locally, and records SHA-256 checksums. Use timeouts, bounded retries, and path validation. A missing selected file is an acquisition error. Retire a source only when the curated manifest intentionally removes it.
- Track source inputs and release metadata under `data/manifests/`. Use the existing ignored `data/raw/` and `data/processed/` paths for snapshots and generated outputs. After acquisition, the build and fixture checks should run offline from saved inputs. Document how to restore the pinned snapshot and verify its hashes.

#### 2. Profile, parse, and normalize the snapshot

- Produce a small EDA report with source counts by topic and content type, raw and normalized sizes, missing metadata, observed MDX constructs, duplicate candidates, and exclusions. After chunking, add chunk counts, size percentiles, and invalid or oversized record counts. Reconcile the counts from selected sources through final chunks.
- Inspect representative files from all three topics before selecting a parser. Use a small Python extraction path that reads frontmatter, headings, lists, tables, callouts, code blocks, and useful link text and targets. Normalize whitespace without changing technical strings, error codes, code, or ordering. Preserve source locations even when content moves during normalization.
- Handle a documented set of Cloudflare MDX constructs as data. Resolve reviewed literal partial references from the pinned snapshot and record their transitive dependency hashes and source spans. Record unmapped constructs with their locations and review their impact. Block release or substitute another article if omissions would remove or distort evidence. [Cloudflare MDX components](https://developers.cloudflare.com/style-guide/build-the-page/components/)
- Classify each document by a reviewed primary topic and preserve upstream title, description, and content type where present. Add only metadata with an identifiable source or rule. Flag missing required metadata. Record exact byte and normalized-content duplicates, choose a canonical representative with alias provenance, and review near duplicates before merging or excluding anything. Keep distinct pages when their operational guidance differs.

#### 3. Chunk, validate, and export the release

- Validate normalized documents for required metadata, usable text, and source references before chunking. Split on the heading hierarchy and pack related blocks within sections. Set a documented, model-independent size measure and inspect its distribution. Preserve troubleshooting steps, warnings, tables, and fenced code as coherent blocks. Record exceptions when an intact block exceeds the size limit. Keep heading paths and document context with each chunk.
- Define versioned source, document, and chunk record contracts. Include stable IDs, primary topic, canonical URL, source path and revision, raw hash, heading path and source spans, and a verified fragment when available. Save the reviewed route and fragment mappings as build inputs so the offline build uses the same citation targets. Use the canonical page when a published fragment cannot be verified and retain the pinned source locator. Derive document IDs from stable source identity and chunk IDs from deterministic section and content identity. Preserve IDs for unaffected documents and chunks across unrelated changes.
- Export UTF-8 JSONL with stable ordering and line endings. Validate schemas, unique identifiers, nonempty text, references, classification, provenance, canonical routes, and documented exclusions. Record output checksums, counts, source manifest digest, pipeline and schema versions, and extraction settings in the corpus release manifest. Keep volatile run metadata outside the reproducible outputs.
- Use a staged build followed by validation and publication. Reuse per-document transforms when the raw content, relevant partials, selection metadata, and transform settings match. Refresh published provenance when the pinned source revision changes even if a cached transform is reusable. Invalidate affected outputs when content, partials, metadata, or parser settings change. Remove derived records for retired sources. Preserve the previous valid release if a fetch, build, or validation fails.

#### 4. Author and verify the benchmark

- Write 30 synthetic troubleshooting scenarios against the frozen corpus, with a fixed 20-group development split and 10-group held-out split. Keep all four language variants of each scenario in its assigned partition. The distribution below gives each in-domain topic five answerable, two clarification, and two unsupported scenarios overall. Cover each in-domain topic in both splits and review related intents together to avoid leakage across splits.

  | Scenario class | Expected behavior | Development | Held-out | Total |
  | --- | --- | --- | --- | --- |
  | Answerable | Give the supported answer and cite evidence. | 10 | 5 | 15 |
  | Clarification | Ask a focused question that resolves the missing context. | 4 | 2 | 6 |
  | Unsupported in-domain | State the evidence gap and abstain from unsupported instructions. | 4 | 2 | 6 |
  | Out-of-domain | Decline or redirect within the support scope. | 2 | 1 | 3 |
  | **Total** | | **20** | **10** | **30** |

- Give each scenario one stable ID, a topic, a split, an expected action, a case-specific rubric, and four prompt variants. Use English, Modern Standard Arabic, Jordanian Arabic, and mixed Arabic–English. Keep intent, error codes, commands, and constraints consistent while writing natural prompts for each language variant. Use fictional support details.
- Bind each answerable rubric to required factual points and one or more evidence locations in the frozen release. Record the canonical URL, section locator, and pinned source revision. Check that supporting evidence survived extraction and resolves to exported chunks. For clarification, record the missing input and what a useful question should elicit. For unsupported cases, document the coverage check and what evidence is missing. For out-of-domain cases, record the scope boundary and expected handling.
- Validate benchmark schema, counts, language completeness, IDs, class-specific rubrics, evidence references, and split integrity. Have a human verify all 30 scenarios and 120 prompts, including technical grounding and natural Jordanian Arabic and code-switching. Record review status, role, and date against the frozen benchmark and corpus versions. Mark the benchmark manually verified only after sign-off.
- Version scenario inputs and split assignments under `data/benchmark/`. Keep prompts and rubrics out of corpus ingestion. Use development cases for experimentation and reserve held-out cases for evaluation after settings are fixed. Report the initial benchmark as a pilot with its sample counts and coverage limits. Expand and manually verify the benchmark before making production-quality claims.

#### 5. Verify and hand off

- Provide Windows PowerShell instructions for acquiring a pinned snapshot, building or validating it offline, rebuilding from scratch, and checking the benchmark. Explain which inputs each command consumes and where its outputs go. Keep the Stage 1 tooling small and use pytest for pipeline invariants and Ruff for code checks.
- Run targeted fixtures for frontmatter, nested headings, callouts, lists, tables, code blocks, approved partials, unmapped components, duplicate routes and content, malformed records, and non-ASCII text. Exercise unchanged, changed, added, retired, and failed inputs. Include shared-partial and pipeline-setting changes in the incremental tests.
- Present the versioned inputs, data quality report, validation and rebuild results, benchmark sign-off, and any known coverage gaps. Review Stage 1 acceptance with the project owner before requesting approval for Stage 2. Embedding downloads, vector indexing, LLM orchestration, databases, dashboards, and deployment belong to their later stages.

### Stage 1 acceptance criteria

| Area | Pass condition |
| --- | --- |
| Source coverage and attribution | The corpus contains 27–33 unique retained official Cloudflare articles, including at least eight per topic. Every selected source is accounted for as retained, aliased, or excluded with a reason. Every retained source resolves to the pinned commit and has a verified route, content hash, and attribution. |
| Data quality and structure | The EDA report reconciles source, document, and chunk counts. Fixture checks and manual review confirm preservation of support-critical instructions, warnings, tables, code, and heading order. Duplicate decisions, parser omissions, and oversize exceptions are recorded. No unresolved omission can affect support evidence. |
| JSONL validity and provenance | Every exported record passes validation. Document and chunk IDs are unique within their record types. Every chunk is nonempty and resolves to its document and a pinned source location. Every emitted published fragment is verified or falls back to its verified page URL. |
| Reproducibility | Two clean offline builds from identical pinned inputs and settings produce byte-identical JSONL and matching release checksums. Release metadata identifies the data, schemas, and pipeline settings used. |
| Incremental processing | An unchanged run performs zero per-document transforms. Tests demonstrate correct updates for modified and added pages, shared partials, metadata or pipeline settings, and removals. The incremental output matches a clean rebuild byte for byte for the same inputs. Invalid input or acquisition failure leaves the previous valid release available. |
| Benchmark integrity and review | Exactly 30 reviewed groups contain 120 reviewed prompts, four per group. The 20/10 group split has no group or near-duplicate intent leakage. Both splits contain all four outcomes and all three in-domain topics. Every answerable rubric resolves to evidence in the frozen release and every other rubric includes the reason for its expected action. |
| Handoff | The documented commands work on Windows. The agreed pytest and Ruff checks pass. The project owner receives the corpus manifest, EDA report, benchmark review record, and verification results. Stage 2 remains behind its approval gate. |
