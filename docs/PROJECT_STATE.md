# SupportIQ project state

Use this page for the active product and review checkpoint. The [roadmap](ROADMAP.md) owns future sequence, the [decision log](DECISIONS.md) owns durable decisions, and the [handover](HANDOVER.md) defines how to refresh this page.

## Current checkpoint

| Item | Recorded checkpoint |
| --- | --- |
| Stage 5 release baseline | Stage 5 closed at `9e4558b2fabab102e485270f251a1b448a4e5948`. Public main and hosted CI #19 were verified in the accepted continuity audit. The released application archive retains this identity. |
| Stage 5.5 rollback archive | Native Windows application archive `supportiq-9e4558b-windows.zip`; exact digests and verification are in the [verification index](VERIFICATION_INDEX.md#stage-55-final-release). |
| Phase 6.1 | The owner accepted the continuity baseline, permanent documentation, and deterministic diagnostic implementation after independent review of the [source-bound verification](VERIFICATION_INDEX.md#phase-61-source-bound-owner-acceptance). Acceptance covers closeout, commit, push, and verification of hosted CI for that commit. |
| Current gate | Phase 7.3 is accepted and committed at `cd06d67aa3ed36be5e1a9be86920cb08ee70c3e1`. The owner accepted Phase 7.4, including the `v0.1.0` GitHub pre-release configuration and four assets, and reported independently verifying hosted CI #27 on the fixed tag target. Manual documentation commit preparation is complete. Publication, tagging and distribution await final verification and explicit authorization. [Release preparation](STAGE_7_4_RELEASE_PREPARATION.md) [Walkthrough](PORTFOLIO_WALKTHROUGH.md) ? [Case study](ENGINEERING_CASE_STUDY.md) ? [Release provenance](PORTFOLIO_RELEASE_PROVENANCE.md) |
| Stage 6 acceptance | Stage 6 implementation is complete and owner-accepted through Phase 6.3 at `93c2d66`, with CI #22 independently verified. Phase 6.4 passed the disconnected fixture and resource checks. A separate observer run qualified all four loopback controls. The original fixture capture's UDP evidence remains partial. The owner deferred controlled live acceptance because no independently verified, isolated default-deny network is available. [Stage 6 closeout](STAGE_6_4_NATIVE_ACCEPTANCE.md) · [Deferred trial](STAGE_6_4_LIVE_ACCEPTANCE_PLAN.md) |

## Capability status

| Status | Capability |
| --- | --- |
| Implemented and supported | Trusted local evidence search with bilingual React and Streamlit fallback, source-mapped Cloudflare excerpts, verified index, 3,000-estimated-token profile, and one active search with explicit busy responses. |
| Implemented, opt-in | Native PostgreSQL operations and structured feedback, owner knowledge-gap review with deterministic buckets, CPU dashboard with historical receipts and guarded operational aggregates, and bounded redacted telemetry. |
| Implemented and owner-accepted | Phase 6.1 v1 diagnostic contracts and deterministic policy. |
| Implemented and owner-accepted | Phase 6.2 optional DNS/TLS adapters and single-worker supervision, plus the Phase 6.3 private MCP bridge and bilingual owner Diagnostics panel. Diagnostics remain disabled by default. |
| Experimental | Retained offline LangGraph/Ollama and opt-in Groq evaluation paths, dense model comparisons, alternative retrieval variants, and custody tooling. These preserve reproducibility. |
| Rejected for adoption | Tested BGE reranking, tested automated incident merging, and tested generation or synthesis configurations that missed their gates. Reopen only with new evidence and owner approval. |
| Disabled or deferred | Generated answers and safe answer streaming are disabled. Expanded held-out construction, cross-split verification, sealing, independent benchmark adjudication, and Docker deployment are deferred. |
| Accepted synthetic and observer evidence | Phase 6.4 passed the disconnected fixtures. A separate targeted capture qualified TCP and UDP loopback visibility for both IP families. |
| Deferred | Controlled live DNS/TLS acceptance and external-interface evidence. A new owner decision and a verified restricted route are required to resume. HTTPS HEAD remains a separate future decision. |
| Retrieval optimization | The owner accepted the failure audit and bounded CPU-only fusion and packing experiments. The cycle is closed. Production remains depth-20 RRF with whole-chunk rank-order packing at 3,000 estimated tokens. No experimental arm was promoted. [Retrieval optimization closeout](RETRIEVAL_OPTIMIZATION_CLOSEOUT.md) |
| Stage 7 | Portfolio release approved. Phase 7.1 readiness accepted. Phase 7.2 is accepted and frozen at `2a895fa10689189323d3e9edc9c048ce295e4f9f`, with hosted CI #25 passed as reported by the owner. The owner accepted the compute and corpus/index gates and conditionally accepted the retained pins for the restricted local profile. The final Phase 7.2 candidate passed reproducible packaging, integrated regression, standalone installation and guarded bilingual retrieval smoke. The Stage 5.5 archive remains the rollback baseline. [Final candidate](STAGE_7_2_PORTFOLIO_PACKAGE.md#final-phase-72-candidate) |

## Active inputs and limits

- Public corpus release `cf-1c3060114ded4dc19eb6b2240709aaaabf5e3796b3094a4b8064d084284b9249` contains 152 articles and 1,243 chunks from Cloudflare upstream `be75601da344ef0b015d0c3b6d31b97b26f684cd`. The promoted retrieval profile is BM25 + Qwen3 with RRF at `k=60`, 20 candidates per branch, 20 fused outputs, and 3,000 estimated tokens. The 2,000-token profile is the historical baseline and explicit rollback. [Release manifest](../data/manifests/cloudflare-expanded.release.json) · [Promoted profile](../config/retrieval/cloudflare-stage41-budget3000.json)
- Owner-accepted development benchmark `cloudflare-v2.0.0` has 60 scenarios, 48 families, and 240 paired formulations. The promoted profile packed all required evidence on 99/120 answerable formulations and 30/48 multi-document formulations in fixed-ranking replay. These metrics describe evidence coverage. Independent human review, held-out performance, and runtime generated-answer quality remain unavailable. [Evaluation receipt](../reports/evaluation/stage-4-2/retrieval-receipt.json)
- The disconnected acceptance trial measured one active search on the Windows laptop. Concurrent feedback or dashboard workloads, multi-user capacity, arbitrary native-library egress, and manual bilingual screen-reader verification are outside that evidence. Database restore and disclosure recovery depend on trusted operator procedures. [Acceptance matrix](STAGE_5_5_NATIVE_RELEASE.md#acceptance-evidence) · [Security guide](SECURITY.md)
