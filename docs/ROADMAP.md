# SupportIQ roadmap

**Current gate.** The owner confirmed hosted CI #34 on `fc788c5`. [Contextual clarification](ENGINEERING_LOG.md#pre-retrieval-contextual-clarification) awaits independent review. Bounded history and server-controlled context selection are integrated. Both tested conversational configurations are closed. See the [performance decision](ENGINEERING_LOG.md#conversational-performance-closeout). Adam remains in documentation mode. Reliable multilingual understanding, independent acceptance, grounded generation, verified delivery, authorized handoff and integrated performance remain open. Preserve the accepted retrieval profile and deferred live diagnostics.

Stages 1 and 2 are complete for development purposes. The active Cloudflare release has 152 articles and 1,243 chunks. The owner-accepted development benchmark has 60 scenario groups, 48 scenario families, and 240 multilingual formulations. The project owner deferred Stage 1.8.3 on December 2, 2026. Stage 3 delivered the evidence-first local MVP and closed generator feasibility as a negative result. Stage 4.1 promoted the 3,000-estimated-token budget while preserving the 2,000-token rollback. Stage 4.2 reproduced the development evaluation and prepared the independent review materials. Human adjudication remains pending. [Holdout decision](DECISIONS.md#stage-18-closeout) · [Stage 4.1 closeout](STAGE_4_1_RETRIEVAL_RUNTIME.md) · [Stage 4.2 evaluation](STAGE_4_2_DEVELOPMENT_EVALUATION.md)

| Stage | Scope | Evidence for review |
| --- | --- | --- |
| 1. Data engineering and benchmark | Complete for development. The 33-article pilot and 152-article release support the versioned development benchmark. The 40-group holdout is deferred. | Verified release, provenance, offline rebuild parity and rollback evidence, and owner acceptance of the AI-assisted development benchmark. Independent human validation remains pending. |
| 2. Retrieval engineering | Complete for development. Selected BM25 + Qwen3-Embedding-0.6B with reciprocal rank fusion and rank-order packing. | Reproducible local MLflow runs compare lexical, dense, hybrid, and reranked configurations. The selected run packed all required evidence on 93/120 answerable development formulations. |
| 3. Local assistant | The bilingual evidence-first local MVP uses the committed retriever. Grounded generation and buffered, verified answer streaming remain deferred. | Paired retrieval evaluation across 240 formulations and local evidence MVP checks for scope, provenance, and evidence restrictions. |
| 4. Evaluation and feedback | Engineering complete for the evidence-first MVP. Delivered development evaluation, scoped feedback, redacted unanswered signals, deterministic review, and the Admin dashboard. Independent benchmark adjudication and held-out evaluation remain pending. | Accepted live retrieval, feedback, and dashboard measurements remain separate from the frozen-retrieval end-to-end acceptance. Retain the generated-answer quality measures for a future grounded workflow. [Stage 4 closeout](STAGE_4_6_ACCEPTANCE.md) |
| 5. UI, security, and delivery | Closed with the bilingual React workspace and Admin dashboard, Streamlit fallback, bounded telemetry, pinned hosted CPU CI, and native Windows release tooling. Docker Compose remains deferred. | Verified package, startup, shutdown, app/corpus/database rollback evidence, and disconnected evidence trial. Supports one active search with explicit busy responses. [Stage 5.5 closeout](STAGE_5_5_NATIVE_RELEASE.md) |
| 6. Controlled diagnostics | Implementation complete. Typed contracts, bounded DNS and TLS adapters, and private owner-only MCP are accepted. Synthetic acceptance and loopback observer qualification passed. Controlled live acceptance is deferred. | Preserve target authorization, numeric-peer and DNS bounds, session withdrawal, deadlines, child cleanup, and audit redaction. Keep diagnostics disabled by default. [Stage 6 closeout](STAGE_6_4_NATIVE_ACCEPTANCE.md) |

Deterministic integrity and security gates are strict. AI quality and performance thresholds remain provisional through development baselines, then freeze before the final held-out run. Record measured memory, cold and warm latency, and failure counts on the 6 GiB RTX 3060 Laptop GPU. Stage 3 includes an initial target of zero out-of-memory failures in 30 representative serial requests.

### Stage 4 status

- **4.3 complete.** Optional native PostgreSQL supports scoped operational records and structured English and Arabic feedback. Owner acceptance covered the 30-pair combined workload, outage recovery, retention, deletion, and a separate PostgreSQL-free cold start. [Stage 4.3 closeout](STAGE_4_3_FEEDBACK.md#stage-43-closeout)
- **4.4 complete.** The optional PostgreSQL review repository uses deterministic buckets, controlled review states, and explicit owner-authorized merges. The rejected metadata merge experiment and frozen synthetic evaluation are preserved. [Owner review](STAGE_4_4_PHASE_3.md) · [Rejected merge experiment](STAGE_4_4_PHASE_2.md)
- **4.5 complete.** The owner accepted the bilingual dashboard after the 10,000-observation CPU profile, live database recovery and withdrawal checks, and PostgreSQL-free API check passed. Manual screen-reader verification remains pending. [Dashboard UI](STAGE_4_5_PHASE_3.md) · [Acceptance report](STAGE_4_5_CLOSEOUT.md)
- **4.6 complete.** The owner accepted nine integrated checks covering secure feedback, source-linked review, controlled overlaps, outage recovery, deletion-driven suppression, and a disposable restore of the current schema. The evidence API consumed frozen rankings. Live retrieval and serial performance retain their earlier receipts. Concurrent-load performance and manual bilingual screen-reader verification remain open. [Stage 4 acceptance matrix](STAGE_4_6_ACCEPTANCE.md)

### Stage 5 status

- **5.1 complete.** The owner accepted the bilingual React shell, pinned local toolchain, and generated API types. Hosted CI #13 passed. [Frontend foundation and runbook](STAGE_5_1_FRONTEND.md)
- **5.2 complete.** The owner accepted React search, evidence presentation, and capability-scoped feedback. Warm browser rendering reached **49.8 ms p95** across 30 fixtures. The live smoke verified retrieval and Streamlit fallback with persistence disabled. Browser fixtures and API tests cover feedback. [Evidence workspace and closeout](STAGE_5_2_EVIDENCE_WEB.md)
- **5.3 complete.** The owner accepted the bilingual React dashboard, HTTPS Admin sessions, privacy withdrawal, and live PostgreSQL-enabled feedback. Dashboard rendering reached **28.7 ms p95** after response completion and added **109.66 MiB** of application working set in the native trial. Streamlit remains the fallback. [Admin dashboard and closeout](STAGE_5_3_OWNER_WEB.md)
- **5.4 complete.** The owner accepted bounded local telemetry and feedback diagnostics. Controlled faults verified that the service distinguishes grant issuance from browser receipt and preserves ambiguous outcomes. The original missing-grant cause remains unresolved. [Observability runbook and verification](STAGE_5_4_OBSERVABILITY.md)
- **5.5 complete.** The final native archive was verified against the accepted commit and a separately trusted manifest digest. CI #19 passed. The disconnected trial accepted one active search. The trial did not measure concurrent feedback, dashboard loads, or multi-user operation. [Release identity](VERIFICATION_INDEX.md#stage-55-final-release)

## Stage 6 controlled diagnostics

| Phase | Scope and gate |
| --- | --- |
| 6.1 | Pure diagnostic contracts, owner and scope checks, destination and alias policy, and synthetic fixtures. Implemented and owner-accepted after source-bound offline verification. |
| 6.2 | Owner-accepted bounded DNS and certificate-verifying TLS adapters, including per-family DNS outcomes, numeric-peer checks, frame limits, cancellation, and bounded worker cleanup. [Phase 6.2 record](STAGE_6_2_DIAGNOSTIC_ADAPTERS.md) |
| 6.3 | Owner-accepted bounded private MCP bridge and bilingual owner Diagnostics panel. Hosted CI #22 was independently verified by the owner at `93c2d66`. [Phase 6.3 record](STAGE_6_3_PRIVATE_MCP.md) |
| 6.4 | Thirty disconnected Windows fixtures passed the five-second, 32 KiB and 192 MiB gates. A separate ETW run qualified IPv4 and IPv6 TCP and UDP loopback visibility. The original fixture capture retains partial egress evidence. The owner deferred the controlled live trial because no independently verified, isolated default-deny network is available. [Fixture and observer evidence](STAGE_6_4_NATIVE_ACCEPTANCE.md) · [Deferred trial](STAGE_6_4_LIVE_ACCEPTANCE_PLAN.md) |

HTTPS HEAD requires a separate decision after DNS and TLS acceptance. Grounded generation and streaming, independent benchmark adjudication, the expanded holdout, manual bilingual screen-reader verification, and multi-user capacity remain deferred or pending. [Security obligations](SECURITY.md#stage-6-integration-obligations)

## Stage 7 portfolio release

Prepare a portfolio release and reproducible walkthrough of the evidence-first product already supported on native Windows. A reviewer should be able to launch the verified package, run an English and an Arabic support query, open a pinned source citation, and see an Admin dashboard built from approved historical receipts or clearly labeled synthetic data. Document the release commit and package checksums, expected hardware, setup and rollback. Preserve the verified Stage 5.5 archive identity if using that package. A package representing a later commit needs its own integrity verification. [Native package and operator runbook](STAGE_5_5_NATIVE_RELEASE.md)

Pair the walkthrough with a short engineering case study. Show the multilingual retrieval comparisons, the promoted 3,000-estimated-token profile, the development evidence coverage of 99/120 overall and 30/48 for multi-document formulations, and one example where measured results prevented adoption. Label single-active-search capacity, deferred live diagnostics and generation, and pending independent review. Keep the package and demo free of private records and unapproved assets. [Development receipt](STAGE_4_2_DEVELOPMENT_EVALUATION.md) · [Generator and retrieval audit](STAGE_3_5_CLOSEOUT.md)

- **7.1 accepted.** Rehash the Stage 5.5 baseline and retain it for rollback. Prepare a separate reviewer package for current source.
- **7.2 accepted and frozen.** Startup compute selection, separate authenticated assets, locked CPU-only setup and the reviewer materials passed candidate verification. The accepted dependency risk is limited to the restricted local profile. [Final candidate](STAGE_7_2_PORTFOLIO_PACKAGE.md#final-phase-72-candidate)
- **7.3 accepted.** The GitHub walkthrough, engineering case study, and release provenance map explain the supported product and tie the unchanged Phase 7.2 archives to accepted source bytes. Publication, distribution, and tagging require separate approval. [Walkthrough](PORTFOLIO_WALKTHROUGH.md) ? [Case study](ENGINEERING_CASE_STUDY.md) ? [Provenance](PORTFOLIO_RELEASE_PROVENANCE.md)
- **7.4 accepted.** The owner approved `v0.1.0` as a GitHub portfolio pre-release at `cd06d67` with four unchanged release assets. Hosted CI #27 passed according to the owner's independent verification. The checksum receipt and manual draft, upload and publication procedure are ready for the owner. [Release preparation](STAGE_7_4_RELEASE_PREPARATION.md)
- **Future dependency modernization requires separate approval.** Establish compatible patched wheels and a refreshed lock, then validate model and tokenizer loading, CPU/CUDA encoding, index identity, and ranking parity before considering adoption. [Patched dependency evaluation](STAGE_7_2_ACCEPTANCE_GATES.md#patched-dependency-evaluation)

The completed retrieval optimization cycle retains the promoted profile. Prioritize independent adjudication and separately authorized sealed held-out evaluation before a new optimization cycle. [Retrieval optimization closeout](RETRIEVAL_OPTIMIZATION_CLOSEOUT.md)

## Stage 1 implementation plan

### Stage 1.1. Project and schema foundation

Create the Python package and test directories. Select and justify the minimum dependencies for schema validation and automated checks. Define versioned document, metadata, chunk, and benchmark records and test their validation. Review the structure, contracts, dependency choices, and test results with the project owner before moving to acquisition or preprocessing.

The approved hardening pass covers portable Windows source paths, UTF-8 text, citation anchors, and the original benchmark topic quotas. Measure statements and branches before and after with pytest-cov. Require at least 85% branch coverage across deterministic schemas and explicit regression tests for critical behavior.

### Stage 1 work packages

#### 1. Curate and acquire the source snapshot

- Review the [revised shortlist](STAGE_1_2_ACQUISITION.md) of 33 primary articles across DNS, SSL/TLS, HTTP and origin connectivity, CDN and caching, security and WAF, and general diagnostics. Include DNS Proxy Status, DNS TTL, and SSL/TLS Encryption Modes. Assign one primary acquisition category per article. After proving the pipeline, expand to approximately 150 from the same pin before serious retrieval experiments. The flexible targets in that order are 35, 30, 30, 20, 20, and 15. Prioritize distinct diagnostic decisions and retain reviewed dependencies outside the primary article counts.
- Record one full upstream commit SHA and a curated allowlist with repository-relative MDX paths, canonical URLs, topic labels, and selection rationale. Verify that each route resolves to the intended documentation page. Record attribution and license exceptions. Follow only reviewed references needed for content extraction, including supported MDX partials pinned to the same commit. [Official source repository](https://github.com/cloudflare/cloudflare-docs) · [Cloudflare Render component](https://developers.cloudflare.com/style-guide/build-the-page/components/render/)
- Build an explicit acquisition operation that fetches the selected paths and approved dependencies from the official repository, stores original bytes locally, and records SHA-256 checksums. Use timeouts, bounded retries, and path validation. A missing selected file is an acquisition error. Retire a source only when the curated manifest intentionally removes it.
- Track source inputs and release metadata under `data/manifests/`. Use the existing ignored `data/raw/` and `data/processed/` paths for snapshots and generated outputs. After acquisition, the build and fixture checks should run offline from saved inputs. Document how to restore the pinned snapshot and verify its hashes.

#### 2. Profile the verified snapshot

- Use a portable config to generate document-level records, summary metrics, charts, and a review report. Measure raw sizes, encoding, metadata completeness, MDX structure, flagged dependencies, lexical technical signals, and potential duplicates. Separate primary article statistics from partials and license notices. Verify the pinned raw snapshot before and after EDA.

#### 3. Parse, normalize, and export after EDA review
- Inspect representative files across the six acquisition categories before selecting a parser. Use a small Python extraction path that reads frontmatter, headings, lists, tables, callouts, code blocks, and useful link text and targets. Normalize whitespace without changing technical strings, error codes, code, or ordering. Preserve source locations even when content moves during normalization.
- Handle a documented set of Cloudflare MDX constructs as data. Resolve reviewed literal partial references from the pinned snapshot and record their transitive dependency hashes and source spans. Record unmapped constructs with their locations and review their impact. Block release or substitute another article if omissions would remove or distort evidence. [Cloudflare MDX components](https://developers.cloudflare.com/style-guide/build-the-page/components/)
- Classify each document by a reviewed primary topic and preserve upstream title, description, and content type where present. Add only metadata with an identifiable source or rule. Flag missing required metadata. Record exact byte and normalized-content duplicates, choose a canonical representative with alias provenance, and review near duplicates before merging or excluding anything. Keep distinct pages when their operational guidance differs.

##### Chunking and release validation

- Validate normalized documents for required metadata, usable text, and source references before chunking. Split on the heading hierarchy and pack related blocks within sections. Set a documented, model-independent size measure and inspect its distribution. Preserve troubleshooting steps, warnings, tables, and fenced code as coherent blocks. Record exceptions when an intact block exceeds the size limit. Keep heading paths and document context with each chunk.
- Define versioned source, document, and chunk record contracts. Include stable IDs, primary topic, canonical URL, source path and revision, raw hash, heading path and source spans, and a verified fragment when available. Save the reviewed route and fragment mappings as build inputs so the offline build uses the same citation targets. Use the canonical page when a published fragment cannot be verified and retain the pinned source locator. Derive document IDs from stable source identity and chunk IDs from deterministic section and content identity. Preserve IDs for unaffected documents and chunks across unrelated changes.
- Export UTF-8 JSONL with stable ordering and line endings. Validate schemas, unique identifiers, nonempty text, references, classification, provenance, canonical routes, and documented exclusions. Record output checksums, counts, source manifest digest, pipeline and schema versions, and extraction settings in the corpus release manifest. Keep volatile run metadata outside the reproducible outputs.
- Use a staged build followed by validation and publication. Reuse per-document transforms when the raw content, relevant partials, selection metadata, and transform settings match. Refresh published provenance when the pinned source revision changes even if a cached transform is reusable. Invalidate affected outputs when content, partials, metadata, or parser settings change. Remove derived records for retired sources. Preserve the previous valid release if a fetch, build, or validation fails. Prove the checks on the 33-article pilot, then rerun them on the expanded release before indexing.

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
- Version the original scenario inputs and split assignments under `data/benchmark/`. Keep prompts and rubrics out of corpus ingestion. Report the initial benchmark as a pilot with its sample counts and coverage limits.

- The expanded design allocates 100 scenario groups and 400 prompts, with related scenarios grouped into families. Development is complete for iteration. The held-out allocation below remains a future requirement. Keep the four workflow outcomes and distinguish straightforward and multi-document answerable cases.

  | Scenario class | Development | Untouched held-out |
  | --- | ---: | ---: |
  | Straightforward answerable | 18 | 12 |
  | Multi-document answerable | 12 | 8 |
  | Clarification | 12 | 8 |
  | Unsupported in-domain | 12 | 8 |
  | Out-of-domain | 6 | 4 |
  | **Total** | **60** | **40** |

- Screen exact duplicates and have reviewers adjudicate semantically similar scenarios before freezing the split. Assign each scenario family and all four variants to one partition. Reuse the original ten held-out groups only if they stayed out of tuning and pass review against the expanded corpus. Otherwise curate 40 fresh held-out groups. Keep the final holdout out of normal experiments until configuration and thresholds are frozen.
- Bind verified gold evidence to pinned source-level locations and required facts. Record joint and alternative evidence for multi-document cases, map locations to each build's chunks, and recheck unsupported cases after corpus expansion. Require human review of evidence, expected behavior, and all four prompt variants. Report by scenario and language before making production-quality claims.
- Use the Stage 1.8.1 topic allocation, v2 partition contract, evidence validation and custody protocol before authoring either expanded split. [Benchmark design and evaluation protocol](STAGE_1_8_1_BENCHMARK_PROTOCOL.md)

#### 5. Verify and hand off

- Provide Windows PowerShell instructions for acquiring a pinned snapshot, building or validating it offline, rebuilding from scratch, and checking the benchmark. Explain which inputs each command consumes and where its outputs go. Keep the Stage 1 tooling small and use pytest for pipeline invariants and Ruff for code checks.
- Run targeted fixtures for frontmatter, nested headings, callouts, lists, tables, code blocks, approved partials, unmapped components, duplicate routes and content, malformed records, and non-ASCII text. Exercise unchanged, changed, added, retired, and failed inputs. Include shared-partial and pipeline-setting changes in the incremental tests.
- Use the versioned corpus, data quality and rebuild results, and development benchmark acceptance record for the development handoff. Held-out construction, cross-split leakage verification, sealing, and independent human validation remain incomplete. Embedding downloads, vector indexing, LLM orchestration, databases, dashboards, and deployment belong to their later stages.

### Stage 1 acceptance criteria

| Area | Pass condition |
| --- | --- |
| Source coverage and attribution | The pilot contains 33 unique primary articles with all six categories represented. The expanded corpus has about 150 curated primary articles. Every selected source and dependency has a recorded disposition. Every retained source resolves to the pinned commit and has a verified route where applicable, content hash, and attribution. |
| Data quality and structure | The EDA report reconciles source, document, and chunk counts. Fixture checks and manual review confirm preservation of support-critical instructions, warnings, tables, code, and heading order. Duplicate decisions, parser omissions, and oversize exceptions are recorded. No unresolved omission can affect support evidence. |
| JSONL validity and provenance | Every exported record passes validation. Document and chunk IDs are unique within their record types. Every chunk is nonempty and resolves to its document and a pinned source location. Every emitted published fragment is verified or falls back to its verified page URL. |
| Reproducibility | Two clean offline builds from identical pinned inputs and settings produce byte-identical JSONL and matching release checksums. Release metadata identifies the data, schemas, and pipeline settings used. |
| Incremental processing | An unchanged run performs zero per-document transforms. Tests demonstrate correct updates for modified and added pages, shared partials, metadata or pipeline settings, and removals. The incremental output matches a clean rebuild byte for byte for the same inputs. Invalid input or acquisition failure leaves the previous valid release available, and a rollback drill restores it. |
| Benchmark integrity and review | Preserve the original 30-scenario, 20/10 pilot policy and three-topic quotas. Use the 60 owner-accepted development groups and 240 formulations for development. Retain the 60/40 allocation, verified evidence mapping, applicable reviewer sign-offs, and zero unresolved exact or semantic leakage as gates for a future held-out evaluation. |
| Handoff | The documented commands work on Windows. The agreed pytest and Ruff checks pass. The project owner receives the corpus manifest, EDA report, benchmark review record, and verification results. Stage 2 remains behind its approval gate. |

Before publishing the expanded retrieval-ready corpus, validate and promote all release artifacts as one bundle. Verify that an interrupted promotion leaves the previous release usable, then demonstrate rollback to that verified release. Preserve and enforce evidence restrictions in downstream artifacts and sufficiency checks. [Stage 1.4 evidence review](STAGE_1_4_CONTENT_REVIEW.md)
