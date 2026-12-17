# SupportIQ decision log

Approved entries summarize the project owner's requirements. When a decision changes, record the reason and affected releases before implementing it.

## Approved direction

| ID | Decision | Rationale and consequence |
| --- | --- | --- |
| D001 | Run core workflows locally with free components from the approved stack and Python 3.12 managed through uv. | Keeps the portfolio reproducible without paid services or external LLM API keys. Introduce packages and services in the stage that needs them. |
| D002 | Ground the corpus in official Cloudflare MDX. The original approximately 30-article proposal focused on DNS, SSL/TLS, and HTTP troubleshooting. | D011 revises the corpus size and category targets. Preserve source history and record corpus transformations. |
| D003 | Create 30 manually verified scenarios with English, MSA, Jordanian Arabic, and mixed Arabic–English variants. Split at the scenario-group level. | Supports multilingual evaluation and reduces leakage across translations. Include answerable, clarification, unsupported in-domain, and out-of-domain cases. |
| D004 | Use modular provider boundaries, isolated data, versioned evaluation, structured feedback and review, and continuous monitoring. | Allows retrieval and generation changes to be measured while protecting user data and preserving traceability. |
| D005 | Approve architecture changes and stage transitions with the project owner. | Stage 1 is closed for development under D014. The current stage and review gate are tracked in the roadmap. |

## Approved Stage 1 design

| ID | Decision | Rationale and consequence |
| --- | --- | --- |
| D006 | Freeze acquisition to a Cloudflare repository commit and a curated manifest. Record both canonical URLs and immutable source locators. | Published links serve users. A commit, path, and range identify evidence even when the live page changes. Track relevant partials at the same commit. |
| D007 | Track curated inputs and release metadata in Git. Keep raw snapshots and generated JSONL in the existing ignored directories. | Gives reviewers small, auditable inputs and checksums. Requires a documented way to recreate or restore the pinned raw cache. |
| D008 | Publish deterministic UTF-8 JSONL with versioned schemas and a release manifest. Base incremental reuse on content and transform inputs. | Makes clean and incremental releases comparable. Retire stale records explicitly and publish only validated releases. |
| D009 | Preserve the versioned pilot split of 20 development and 10 held-out scenarios, with 15 answerable, 6 clarification, 6 unsupported in-domain, and 3 out-of-domain overall. DNS, SSL/TLS, and HTTP each appear in both splits and each has five answerable, two clarification, and two unsupported scenarios overall. | The original topic policy is explicit and independent of later taxonomy expansion. Keep all four variants together, retain frozen split assignments, and report the pilot's limits. |
| D010 | Extract the Markdown structure and a small, audited subset of Cloudflare MDX constructs. Review unmapped content before publishing. | Preserves support-critical content with a small parser surface. Choose extraction rules and any parser dependency after sampling the selected pages. |
| D011 | Validate the pipeline with 33 primary articles across six categories, including DNS Proxy Status, DNS TTL, and SSL/TLS Encryption Modes. Expand to about 150 curated articles before serious retrieval experiments. | The flexible expansion targets are 35 DNS, 30 SSL/TLS, 30 HTTP and origin connectivity, 20 CDN and caching, 20 security and WAF, and 15 general diagnostics. Keep the existing pin, licensing, attribution, and integrity requirements. |
| D012 | Expand evaluation to 100 scenario groups with four language variants, 60 development and 40 untouched held-out, while preserving D009 as a separate pilot policy. | Screen exact and semantic duplicates, group related scenario families, and require human-reviewed rubrics and pinned source-level evidence. D014 defers the held-out work. |
| D013 | Use pytest-cov in the development group and apply an initial 85% branch-only minimum across the enrolled deterministic schema and data modules. Require explicit regression tests for critical behavior. | Report statement and branch counts independently. Treat integrity and security as strict gates, and finalize provisional AI quality and performance thresholds from development baselines before opening the final holdout. |

Cloudflare generally publishes its documentation under CC BY 4.0 and repository code under MIT, with exceptions noted upstream. Check the selected files for exceptions and carry attribution and transformation notices in any corpus release. [Cloudflare licensing notices](https://github.com/cloudflare/cloudflare-docs#license-and-legal-notices)

## Stage 1.4 implementation decisions

- Use PyYAML with a constrained safe loader for front matter and markdown-it-py for CommonMark structure. Apply a small set of inert MDX transformations and record remaining site-generated or visual content in the review inventory.
- Write a separate whole-article prepared contract using the six existing acquisition categories and one-based output-to-source line mappings. Keep the existing v1 corpus and benchmark contracts compatible.
- Verify the pinned source snapshot before and after processing. Bind preprocessing to the acquisition manifest, keep duplicates and outliers for review, and separate working exports from future release promotion. [Stage 1.4 notes](STAGE_1_4_PREPROCESSING.md)
- Preserve source-level evidence restrictions in prepared records. Verify the completed artifact set against its manifest. Require atomic promotion and a tested rollback before publishing the expanded retrieval-ready corpus. [Semantic review](STAGE_1_4_CONTENT_REVIEW.md)
- Build immutable local candidates and derive the release ID from the canonical manifest. Reuse a document only after verifying its baseline and matching the pinned source, recursive dependency, evidence-review, and transform fingerprints. Activation and rollback share an exclusive writer lock and require the expected current release ID. [Release design and operation](STAGE_1_7_4_RELEASES.md)
- Keep the expanded benchmark in separate v2 partition records while preserving the pilot v1 contract. Review facts and alternative joint evidence at pinned source ranges. The strict independent-custody path and the approved single-owner portfolio path remain available for future work. The repository audit found no verifiable custody record for a prior pilot holdout, so the design calls for 40 fresh expanded held-out groups. [Benchmark protocol](STAGE_1_8_1_BENCHMARK_PROTOCOL.md)

## Stage 1.8 closeout

**D014 · December 2, 2026.** The project owner deferred Stage 1.8.3 and closed Stage 1 for development purposes. Repeated local generation failures and the custody workflow were consuming time disproportionate to the project's learning, engineering, and portfolio objectives. The owner reported this latest generation blocker.

> Slot could not be filled after four attempts; saved checkpoint remains usable (split_validation=4).

Keep the committed custody infrastructure, validators, tests, and sealing mechanisms available. Preserve the private checkpoint in custody. Held-out construction, cross-split leakage verification, sealing, and independent human validation remain incomplete. Use the 60 owner-accepted, AI-assisted development groups and their 240 formulations for development comparisons. Those results describe the development set. Held-out performance and independent generalization require a separately approved evaluation that meets the original isolation, review, sealing, and freeze requirements. [Custody status](STAGE_1_8_3_HOLDOUT_READINESS.md) · [Development benchmark quality report](../reports/benchmark/development-v2/quality.md)

## Stage 3.1 implementation decision

Use the installed Ollama runtime and its native tokenizer with the pinned Qwen3.5-4B model. Verify the complete rendered chat before generation and use independent prompt-count telemetry as a cross-check. Keep the generation contract independent of Ollama and preserve the selected Stage 2 retrieval configuration. The owner approved 8,192 tokens as the provisional default with a configurable 4,096-token fallback and a 512-token output reserve at either setting. Both profiles produced 29 valid drafts out of 30. The larger context doubled capacity for 210 MiB more sampled peak board VRAM (5.58%). Stage 3.2 will confirm the default against combined retrieval and generation memory, latency, and reliability. Evidence budget changes belong to the separate retrieval experiments. [Stage 3 plan](STAGE_3_PLAN.md) · [Local generation controls](STAGE_3_1_LOCAL_GENERATION.md)

## Stage 3.2 closeout and sequencing

Retain the original grounded workflow and each later experiment with its measured results. The owner accepted the engineering and hardware measurements and declined runtime adoption of the corrective and alternative model configurations. Pause generator selection and prompt tuning. Stage 3.3 evaluates multilingual expansion and decomposition independently against the committed retrieval baseline with the existing budget. The evidence-first MVP that follows reuses scoped retrieval, evidence restrictions, and verified citations. It is an intermediate milestone toward grounded answer generation, which retains its quality and safety gates. [Closeout evidence](STAGE_3_2_GROUNDED_RAG.md#closeout) · [Revised Stage 3 plan](STAGE_3_PLAN.md)

## Stage 3.3 retrieval closeout

The owner accepted the independent experiments and retained BM25 + Qwen3-Embedding-0.6B with equal-weight RRF at `k=60`, 20 candidates per branch, 20 fused results, and rank-order packing under 2,000 estimated tokens. Expansion left packed coverage unchanged. Decomposition reached 94/120 overall and 27/48 multi-document, short of 96/120 and 29/48. Native-cost packing traded a mixed-language gain for a Jordanian Arabic loss. All variants passed the one-second warm p95 gate. Preserve the variants and experiment records for reproducibility. The retained configuration is the retrieval baseline for the planned evidence-first MVP, and generator selection remains paused. [Detailed results and commands](STAGE_3_3_RETRIEVAL_VARIANTS.md)

## Stage 3.5 generator feasibility and retrieval budget

The owner accepted the negative local and Groq feasibility results and directed that the seven remaining Qwen drafts stay unsent. Retain the evidence-first MVP with generated answers disabled. Preserve experimental adapters, validation, reproducible measurements, and the frozen benchmark. Grounded generation and safe streaming remain deferred under the existing quality and safety gates. Stage 4 will include independent adjudication of flagged development cases.

Stage 3.5 retained the 2,000-estimated-token runtime pending separate acceptance of the fixed-ranking 3,000-token candidate. The replay reached 99/120 overall and 30/48 multi-document with no language regression. [Closeout and Stage 4 handoff](STAGE_3_5_CLOSEOUT.md) · [Audit findings and reproduction](STAGE_3_5_ARCHITECTURE_DATA_AUDIT.md)

## Stage 4.1 evidence budget promotion

The owner accepted the paired development and runtime results and promoted the 3,000-estimated-token evidence budget. The candidate changed only packing budget, gained six complete-evidence cases and stayed below the one-second warm HTTP p95 gate. The 2,000-token profile and Stage 2 evaluation receipt are preserved. Use `--profile selected` to roll back. Generated answers remain disabled. [Acceptance report and reproduction](STAGE_4_1_RETRIEVAL_RUNTIME.md)

## Stage 4.2 evaluation closeout

The owner accepted the reproducible development replay and local MLflow tracking. The receipt uses the frozen benchmark rubric and records denominators for complete-evidence coverage. Evidence availability is recorded separately across all formulations. The seven-case blind packet is ready for independent human adjudication, which remains pending. Record any later approved rubric revisions separately from the original scores. [Evaluation and review procedure](STAGE_4_2_DEVELOPMENT_EVALUATION.md)

## Stage 4.3 optional native persistence

The owner approved native PostgreSQL 17.12 based on database-only feasibility, then accepted the combined runtime trial and a separate PostgreSQL-free cold start. Use separate schema-owner and application roles with scoped repository operations. Expire observations after 30 days and unlink feedback before retaining it for up to 90 days. Keep persistence opt-in and treat structured feedback as signals for human review. [Persistence design](STAGE_4_3_PERSISTENCE.md) · [Runtime closeout](STAGE_4_3_FEEDBACK.md#stage-43-closeout)

## Stage 4.4 knowledge-gap review

The owner accepted deterministic review buckets and explicit manual incident merging. The frozen metadata candidate reached 46.15% merge precision on the AI-assisted synthetic acceptance split, below the 90% gate. Retain the dataset, experiment, and performance receipts for reproduction. Independent validation of the synthetic labels remains pending. Require a verifiable reproduction and pinned source evidence before an owner can confirm a corpus gap. Withdraw review records when supporting operational records are deleted or expire. [Synthetic evaluation](STAGE_4_4_PHASE_2.md) · [Owner review closeout](STAGE_4_4_PHASE_3.md)

## Stage 4.5 owner dashboard

The owner accepted the separate CPU-only bilingual dashboard for trusted loopback deployment. Use short-lived owner sessions and a dedicated read-only PostgreSQL role for operational aggregates. Preserve verified historical views with PostgreSQL disabled. Keep operational results within fixed UTC cohorts and release at most one aggregate per cohort. Withdraw it after a membership change without publishing replacement counts. Restore and rollback require the trusted-operator procedure so previously decided cohorts stay closed. [API and recovery](STAGE_4_5_PHASE_2.md) · [Acceptance results](STAGE_4_5_CLOSEOUT.md)

## Stage 4.6 evidence-first integration closeout

The owner accepted the local integration of evidence search, secure feedback, review, and dashboard reporting. The trial used frozen rankings, real HTTP APIs, and disposable PostgreSQL. It verified that deletion withdraws a review case, revokes its capability, and suppresses a previously disclosed cohort without replacing its counts. After restoring the current schema, the trial replayed deletion and retention before activating a new guard. Preserve the trusted-operator recovery requirement for uncertain restore history. [Stage 4 acceptance](STAGE_4_6_ACCEPTANCE.md)

Keep the earlier live retrieval and serial performance receipts as their own evidence. Controlled overlap checks establish transaction and disclosure behavior. At Stage 4.6, concurrent-load measurements remained open. Stage 5.5 later measured bounded evidence-search contention. Manual bilingual screen-reader verification, independent benchmark validation, and generated-answer quality remain open.

## Stage 5.1 native-first frontend foundation

The owner accepted React, React Router, Vite, and Tailwind for the local bilingual shell. Pin Node and npm with strict engine and peer checks. Use TypeScript 6.0.3 within the supported lint range and verify generated browser types against the existing FastAPI contracts in CI. Keep the build-only `cross-spawn` and `js-yaml` overrides until compatible upstream pins address the documented advisories. Stage 5.1 accepted the initial Windows checks while Ubuntu verification awaited CI. The latest verified hosted run for the Stage 5 release is CI #19. Streamlit remains a supported fallback. [Pinned dependencies](STAGE_5_1_FRONTEND.md) · [Hosted verification](VERIFICATION_INDEX.md#stage-55-final-release)

## Stage 5.2 same-origin evidence workspace

The owner accepted the bilingual React evidence workspace. Host the build through the existing loopback listener and keep capability authorization in the feedback repository. Keep the promoted 3,000-token retrieval profile and Streamlit fallback. The Stage 5.2 live smoke verified retrieval and fallback with persistence disabled. React feedback verification used browser fixtures and API tests at that stage. Stage 5.3 later verified a live PostgreSQL-enabled React feedback workflow. [Stage 5.2 closeout](STAGE_5_2_EVIDENCE_WEB.md) · [Stage 5.3 closeout](STAGE_5_3_OWNER_WEB.md)

## Stage 5.3 React owner dashboard and live feedback

The owner accepted the four bilingual React dashboard pages and the loopback HTTPS gateway. Keep browser sessions opaque and server-side, and use passive probes for automatic revalidation. The dashboard API retains authority for verified receipts and operational disclosure. The guarded live feedback trial verified exactly one persisted row after React retried the same payload. The cause of the initial missing grant remains unresolved. The first guarded shutdown smoke with the bounded listener settings exited cleanly. [Closeout and verification](STAGE_5_3_OWNER_WEB.md)

## Stage 5.4 local observability

The owner accepted opt-in local diagnostics with bounded queues, rotation, and seven-day retention. Keep grant issuance independent of browser receipt and preserve unknown and unconfirmed-commit outcomes. Telemetry stays outside application decisions and uses fixed, redacted event fields. The original missing grant remains unresolved. The accepted overhead profile isolates instrumentation using frozen CPU evidence and synthetic persistence. Earlier live receipts remain the reference for retrieval and PostgreSQL performance. [Closeout and verification](STAGE_5_4_OBSERVABILITY.md)

## Stage 6.1 diagnostic contracts and policy

The owner approved an opt-in local diagnostic worker through MCP stdio in a later phase. Phase 6.1 uses operator-configured target IDs, exact approved DNS aliases, a single public resolver, and an explicit destination policy. Keep admission and result delivery tied to trusted owner session state. Keep fixture execution out of the production configuration and preserve typed observations separately from evidence citations. The initial limits are five seconds end to end, 32 KiB per result, and 192 MiB incremental combined working set. [Contracts, policy limits, and acceptance boundaries](STAGE_6_1_DIAGNOSTIC_POLICY.md)

## Stage 5.5 release and continuity decisions

The owner closed Stage 5 on the verified native Windows release from commit `9e4558b`. Preserve the package identity, accepted single-active-search capacity, explicit busy responses, and independent app, corpus, and PostgreSQL rollback. Retain the original disconnected trial and finite scope of the Python socket audit. Docker Compose remains deferred. [Native release](STAGE_5_5_NATIVE_RELEASE.md) · [Release identity](VERIFICATION_INDEX.md#stage-55-final-release)

The owner accepted the reconstructed continuity baseline, permanent documentation, and Phase 6.1 deterministic implementation after independently reviewing the final source-bound verification package. The repository handover is the session entry point. Preserve the earlier audit-time fingerprints and their historical attestation limitations alongside the later receipt. The approved closeout covers commit, push, and hosted verification. Live integration remains at a separate approval gate. [Handover](HANDOVER.md) · [Owner acceptance](VERIFICATION_INDEX.md#phase-61-source-bound-owner-acceptance)

## Phase 6.2 bounded diagnostic adapters

The owner approved optional `dnspython==2.9.2` for message encoding and parsing, explicit socket I/O, and the standard-library TLS verifier with platform trust and DNS SAN verification. Use one supervised worker and one deterministic numeric peer. A server-owned catalog generation and call ID bind permission and final publication. Keep live targets disabled by default and retain the approval gates for external trials and application integration. [Adapters and verification](STAGE_6_2_DIAGNOSTIC_ADAPTERS.md)

The owner accepted the implementation and F62-01 and F62-02 after independent review. Control frames have a separate 4 KiB limit, and unconfirmed cleanup suppresses results and retains worker capacity. This approval covers publication and hosted verification. Live trials and Phase 6.3 require separate approval. [Owner acceptance](VERIFICATION_INDEX.md#phase-62-owner-acceptance)

## Phase 6.3 private MCP bridge

The owner approved MCP 2.3.0 with bounded private stdio and a same-origin owner panel. A one-shot child lease confines each call to its original deadline and authorized target and operation. A separate cancellation marker and contained process cleanup preserve the supervisor's authority when protocol delivery fails. [Design and verification](STAGE_6_3_PRIVATE_MCP.md)

## Phase 6.4 controlled live acceptance deferral

The owner deferred the approved DNS/TLS trial on 2026-12-10 because an independently verified isolated default-deny route is unavailable. The owner declined the temporary host firewall path requiring full snapshot restoration. Preserve the accepted implementation, successful disconnected fixtures, separate loopback observer qualification, and original trace limitations. Keep diagnostics disabled by default. Require a new owner decision, a verified restricted route, fresh resource preflight and observer controls, and the original security, resource, and cleanup gates before any future live acceptance. HTTPS HEAD requires its own decision. [Stage 6 closeout](STAGE_6_4_NATIVE_ACCEPTANCE.md) · [Preserved trial contract](STAGE_6_4_LIVE_ACCEPTANCE_PLAN.md)

## Retrieval optimization closeout

The owner accepted the failure audit and the bounded CPU-only fusion and packing experiments. Retain depth-20 RRF and 3,000-estimated-token whole-chunk rank-order packing. Neither experiment produced an adoption candidate. Preserve the historical 2,000-token rollback. Reopen only with new evidence and owner approval. [Retrieval optimization closeout](RETRIEVAL_OPTIMIZATION_CLOSEOUT.md)

## v0.2.0 documentation mode

On 2026-12-17 the owner accepted the [resident qualification results](ENGINEERING_LOG.md#jais-resident-qualification), rejected Jais 3 7B Q4_K_M in the tested configuration for production generation and closed this experimentation cycle. Preloading resolved the warm hardware check. Sufficient-evidence drafting still scored 6/16 overall and 0/8 multi-document. Preserve the installed models, isolated adapters and evidence. No generator is qualified. Provider preference cannot activate inference or fallback.

Retain Adam in documentation mode on the authenticated local workspace. Progress events, references and a synthetic verified-stream test do not establish conversational AI readiness. Preserve all [product requirements](REQUIREMENTS.md), the accepted retrieval profile and the published v0.1.0 assets. Product acceptance remains open.

On 2026-12-17 the owner approved the retained [context and lifecycle improvements](ENGINEERING_LOG.md#adam-context-closeout) as a local development checkpoint only (`f4a1e06`). The numeric routing change was rejected. Approval for the [architecture investigation](ENGINEERING_LOG.md#adam-architecture-feasibility) covers analysis only. No design adoption, further experiment or push was approved. The owner subsequently accepted the feasibility findings as evidence for keeping technical generation disabled and approved the [Start fresh lifecycle correction](ENGINEERING_LOG.md#adam-start-fresh-lifecycle-review) and continuity records for local consolidation.

## Open decisions

- Phase 7.2 preserves the accepted CUDA-built index for both query devices. CPU changes the inference precision for query encoding. The pinned corpus, model, index, release and retrieval settings remain authoritative. Preserve the Stage 5.5 archive for rollback. Handle the Python advisory findings and corpus/index redistribution clearance in the publication review. [Phase 7.2 review](STAGE_7_2_PORTFOLIO_PACKAGE.md)

On 2026-12-12 the owner accepted the corpus/index distribution results and conditionally accepted residual risk from retaining Torch `2.10.0` and Transformers `4.57.6` for the restricted local portfolio release. The disposition relies on independently verified artifacts, a private local workspace, offline loading and the fixed Qwen inference allowlist. Arbitrary model sources, custom code, checkpoints, and adapters are outside the supported scope. The eight advisory dispositions remain open findings against the retained versions where applicable. Dependency modernization is a separate milestone. Any proposed upgrade requires encoder and index compatibility validation and owner approval. [Advisory dispositions](STAGE_7_2_ACCEPTANCE_GATES.md#advisory-dispositions)
- Later stages will finalize workflow thresholds, feedback access, retention scheduling, deployment controls, and tool authorization within their own approval gates.
