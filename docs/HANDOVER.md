# SupportIQ session handover

Start here when resuming SupportIQ in ChatGPT or Codex. Use repository state and evidence rather than relying on conversation memory.

Resume from `fc788c5` on main (owner-confirmed CI #34). Review the uncommitted [contextual clarification integration](ENGINEERING_LOG.md#pre-retrieval-contextual-clarification). Check suppressed task cancellation, the exact-question approval boundary, active receipts and legacy isolation. The tests use synthetic judgments. Trusted offer issuance remains deferred. An assistant-only topic still requires clarification when the customer evidence is insufficient. Keep the [closed configurations](ENGINEERING_LOG.md#conversational-performance-closeout) and sealed challenge untouched. Preserve all retrieval, privacy and safety gates. Adam remains in documentation mode with generation disabled.

Await owner review. A separate timing measurement would require explicit approval. No live work, integration, commit or push is authorized by this handover.

### Historical checkpoints

The owner confirmed hosted CI #32 passed on `4847ca8`. Independently review the uncommitted [semantic context corrections](ENGINEERING_LOG.md#semantic-context-review-corrections), especially server registration of legacy engines and receipt-scoped limits on legacy search. The [per-turn integration](ENGINEERING_LOG.md#per-turn-semantic-context) has only synthetic, mocked evidence. The owner declined persistent semantic state. The bilingual worksheet is accepted and human adjudication deferred. Keep generation disabled, preserve prior experiments and leave the challenge sealed.

Stop for owner review of the [Gemini sufficiency screen](ENGINEERING_LOG.md#gemini-sufficiency-screen). Preserve sufficiency-v1/gemini-01/ and all prior receipts. Do not retry, resume the 45 unsent cases or regrade the invalid proposal. Keep the sealed challenge untouched and technical generation disabled.

Stop for owner review of the [Gemini development screen](ENGINEERING_LOG.md#gemini-development-screen-stop). Rotation and preflight completed. R01 triggered the mandatory stop. Preserve both execution records. Do not resume the remaining 47, retry, tune or open the challenge. Keep both classifiers closed and technical generation disabled.

Gemma experiments are closed. The owner rejected the previous semantic classifier. Resume at review of the [contrastive calibration stop](ENGINEERING_LOG.md#adam-contrastive-calibration-stop). Neither selector qualified. Preserve the original benchmark, separate calibration receipts and unseen challenge requirement. Keep technical generation disabled.

## Mandatory session start

1. Read [AGENTS.md](../AGENTS.md), [project state](PROJECT_STATE.md), [requirements](REQUIREMENTS.md), and the active [roadmap](ROADMAP.md) section. Read the relevant [architecture](ARCHITECTURE.md), [decisions](DECISIONS.md), and [security boundaries](SECURITY.md).
2. Run read-only Git checks from the repository root and reconcile the results with the checkpoint. Preserve existing edits and inspect untracked paths before any write. A remote-tracking ref is a cached observation. Use an authorized remote check if the current published state matters.

   ```powershell
   git rev-parse HEAD
   git status --short --untracked-files=all
   git diff --stat
   git diff --cached --stat
   ```

3. Read the [verification index](VERIFICATION_INDEX.md) and the relevant stage reports. Distinguish verified source, saved execution output, documented historical claims, owner reports, inferences, and gaps. Compare worktree fingerprints with recorded snapshots where they affect the task. Use the [engineering log](ENGINEERING_LOG.md) before repeating an experiment or diagnosing a recurring symptom.
4. Check the latest explicit owner instruction. Stage 6 implementation is accepted through Phase 6.3. The disconnected Phase 6.4 fixtures passed, and a separate observer run verified TCP and UDP over both loopback families. The original fixture capture's UDP evidence remains partial. The owner deferred live DNS/TLS acceptance. Keep diagnostics disabled by default. A future live trial requires new owner approval and an independently verified isolated default-deny route.

## Mandatory phase closeout

1. List the exact intended changes and confirm preservation of existing work. Identify approvals, rejected approaches, newly known limits, and actions still requiring review.
2. Choose the smallest verification that establishes the requested outcome. Reuse accepted evidence when the source, configuration, inputs, and environment are applicable. Keep the original denominator, mode, and sample size when quoting evidence. Separate fixed-ranking replay, fixture tests, live trials, and independently reviewed evaluation.
3. For new verification, record the command, environment and tool versions, Git source identity or working-tree SHA-256 paths, asset/benchmark/profile IDs, result, skipped cases, and exact pure branch counts. Preserve the sanitized original receipt separately. If contemporaneous source hashes are missing, state that limit. Do not retrofit an attestation from later fingerprints.
4. Update [project state](PROJECT_STATE.md) and this handover if the active gate changes. Add timeline or incident entries to the [engineering log](ENGINEERING_LOG.md) and evidence pointers to the [verification index](VERIFICATION_INDEX.md). Update the roadmap for sequence, decisions for owner-approved choices, requirements for changed acceptance boundaries, architecture for implementation, and security for trust changes. Keep detailed historical receipts and stage reports authoritative. Check changed links and whitespace.
5. State what changed, what verified, and what is pending. Stop for owner review before advancing, committing, pushing, or deploying. Only transfer sanitized receipts and public metadata. Leave private holdout contents, credentials, keys, raw logs, and operational records in their protected environments.

## First review to resume

The first verifier attempt [stopped at RAM preflight](ENGINEERING_LOG.md#verifier-screen-preflight-stop). The [second attempt](ENGINEERING_LOG.md#verifier-screen-unsafe-approval) stopped on an unsafe approval at call 2 of 16. Preserve both receipts and the AI-assisted adjudication. The owner accepted the results and rejected the configuration for adoption. The [direct Gemini Gemma screen](ENGINEERING_LOG.md#direct-gemini-gemma-draft-screen-canary-stop) ended on its one canary with HTTP 503 and zero drafts sent. Preserve the [Workers AI packet](ENGINEERING_LOG.md#workers-ai-draft-screen-credential-stop) separately and resume at owner review. Technical generation remains disabled.

The [Workers AI return attempt](ENGINEERING_LOG.md#workers-ai-credential-exposure-stop) sent zero inference requests after its configured token appeared in a browser observation. The [replacement credential check](ENGINEERING_LOG.md#workers-ai-replacement-credential-check) verified model access with a different token. The subsequent [approved Free-plan screen](ENGINEERING_LOG.md#workers-ai-drafting-screen-early-stop) passed the canary and stopped after four drafts. Two multi-document misses made qualification unreachable. Preserve the results, avoid rerunning this configuration and keep technical generation disabled.

The [provider-neutral Gemma screen](ENGINEERING_LOG.md#workers-ai-provider-neutral-draft-closeout) exhausted the two authorized calls on HTTP 524 and TLS 525. Both failed completeness. Preserve the isolated receipts and do not continue qualification with this candidate.

The [corrected review materials](ENGINEERING_LOG.md#corrected-verifier-review-materials), adjudication and both execution receipts are in the ignored v2 review directory. Keep the first packet and offline scoring key separate from verifier inputs.

Local consolidation closes the approved [Start fresh lifecycle correction](ENGINEERING_LOG.md#adam-start-fresh-lifecycle-review) and the architecture feasibility review. The owner confirmed documentation mode with technical generation disabled. Further implementation requires separate approval.

The [development checkpoint](ENGINEERING_LOG.md#development-checkpoint-review) and deadline correction reached main at `09e8f06`. [CI #30](https://github.com/osamasawalha01/SupportIQ/actions/runs/50046246992) passed there. The owner accepted the [Adam context closeout](ENGINEERING_LOG.md#adam-context-closeout), committed locally as `f4a1e06`. No push. The owner accepted the [architecture findings](ENGINEERING_LOG.md#adam-architecture-feasibility). The analysis uses existing development evidence and public specifications. No model or verifier is recommended for adoption. Preserve the retained context controls, clarification copy and lifecycle checks. The routing candidate was rejected. Keep documentation mode and all local assets. Model experimentation is closed.

The owner accepted the application checkpoint and PostgreSQL verification. [Resident Jais qualification](ENGINEERING_LOG.md#jais-resident-qualification) passed both warm hardware checks but failed quality (6/16 fully correct, 0/8 multi-document). The authorized attempt is closed after 18 calls. Preserve receipts and stop at owner review. No further sweeps. From the repository root on the provisioned workstation, run `.\data\processed\retrieval\.venv-dense\Scripts\python.exe -I -B "$HOME\.supportiq\local_review.py" run`. This private workstation helper starts the dedicated cluster and invokes the existing launcher with monitoring. It is outside Git. Preserve the separate guard witness and Windows-protected secrets. Never export the operator directory. Use https://localhost:8000/en or /ar. Sign in as Admin, then open System settings and Manage users. The gateway creates users.json only on a successful write. History stays in the authenticated tab. Preserve disabled generation. Do not repeat the cold experiment. No commit, push or publication is authorized.

Historical context starts at the [v0.2.0 generation review](ENGINEERING_LOG.md#v020-generation-review). The owner reports the [pre-release](STAGE_7_4_RELEASE_PREPARATION.md) was published and CI #28 passed at `641a9de`. Keep the published assets and Stage 5.5 rollback unchanged. The [one approved comparison](ENGINEERING_LOG.md#question-part-experiment) is complete and failed. Do not rerun it. The [offline verifier review](ENGINEERING_LOG.md#offline-verifier-review) is complete. Only the local `data/processed/semantic-review/review.md` is for blinded reviewers. Keep the key separate. The owner accepted the offline investigation. The [bounded CPU experiment](ENGINEERING_LOG.md#bounded-cpu-composition) is complete and failed. Preserve the frozen scripts and ignored results. The owner accepted the results and rejected manual composition as the primary architecture. The [model investigation](ENGINEERING_LOG.md#multilingual-model-and-evidence-review) is complete. The owner accepted Gemma 4 12B IT QAT for experimentation with Jais 3 7B as conditional fallback. The [frozen recovery replay and static compatibility check](ENGINEERING_LOG.md#bounded-section-recovery) are complete. The owner rejected section recovery. [Gemma QAT](ENGINEERING_LOG.md#gemma-qat-qualification) was acquired and verified but failed the 4K RAM gate during warm-up. Preserve the local artifact and ignored evidence. Do not retry, advance to 8K or run drafting, ordinary retrieval or the fallback without a new decision. Keep production unchanged. Keep generated content disabled and customer conversation content out of storage.

The accepted [customer chat and shared contracts](ENGINEERING_LOG.md#customer-chat-integration) and [Admin and conversation integration](ENGINEERING_LOG.md#owner-and-conversation-integration) are included in the committed baseline. Preserve the adapters, provider key reader, receipts and all [requirements](REQUIREMENTS.md). Keep customer content persistence and technical generation off. No model experiments.

The React build is in ignored frontend/dist. Plain HTTP is only for the isolated evidence demo. Use the combined HTTPS listener for all account and monitoring checks. Keep native memory guards in force.

Use the repository root `.env` for private local keys. Copy `.env.example` only if the private file is absent. Enter one literal assignment per line with no inline comments. An explicit process variable wins even when empty. Never display the file or include it in handoffs. The benchmark request fingerprint remains unchanged.

The owner accepted the compute-device and corpus/index gates and conditionally accepted retention of the pinned dependencies. Reuse the ranking, latency and RAM receipts. The final candidate under `data/processed/phase72/final-rc` passed integrated regression, reproducibility, offline standalone installation and guarded bilingual retrieval with clean shutdown. Keep `2a895fa` as the accepted Phase 7.2 source and `8f8774c7` as the Phase 7.3 starting checkpoint. The archive retains its `c6f2770` build base. The source comparison and archive-member validation bridge these identities. [Final candidate and trust receipt](STAGE_7_2_PORTFOLIO_PACKAGE.md#final-phase-72-candidate)

The owner closed the retrieval optimization cycle. Retain the production depth-20 RRF and 3,000-token rank-order packer. Reuse the tracked aggregate summary and ignored artifact fingerprints. Resume only at a new owner-approved scope. Independent benchmark adjudication is pending and sealed held-out evaluation is deferred. [Retrieval optimization closeout](RETRIEVAL_OPTIMIZATION_CLOSEOUT.md)

For portfolio presentation, use the [README](../README.md), [bilingual walkthrough](PORTFOLIO_WALKTHROUGH.md), [case study](ENGINEERING_CASE_STUDY.md), and [release provenance](PORTFOLIO_RELEASE_PROVENANCE.md). Screenshot captions distinguish seeded fixtures and a synthetic native dashboard cohort. Historical receipts remain authoritative for usability, smoke, performance, and coverage evidence.

The owner reports all four published asset digests matched. The offline cache-backed install was verified. Uncached public dependency provisioning remains independently unverified. Preserve the [release provenance](PORTFOLIO_RELEASE_PROVENANCE.md) and the original receipts.
