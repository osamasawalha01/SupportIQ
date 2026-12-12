# SupportIQ session handover

Start here when resuming SupportIQ in ChatGPT or Codex. Use repository state and evidence rather than relying on conversation memory.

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

Start with the [Phase 7.2 package report](STAGE_7_2_PORTFOLIO_PACKAGE.md), [reviewer quickstart](../QUICKSTART.md), and [Stage 5.5 release identity](VERIFICATION_INDEX.md#stage-55-final-release). Phase 7.1 was accepted. Phase 7.2 is accepted and frozen at `2a895fa`. Phase 7.3 began at `8f8774c7`. The owner accepted Phase 7.3 and committed it at `cd06d67aa3ed36be5e1a9be86920cb08ee70c3e1`. The [Phase 7.4 release preparation](STAGE_7_4_RELEASE_PREPARATION.md) is the current handoff. Tagging, distribution, and publication require separate approval. Keep the verified Stage 5.5 archive available for rollback. Preserve the [Stage 6 fixtures and observer evidence](STAGE_6_4_NATIVE_ACCEPTANCE.md) and the disabled trial catalog. Controlled live diagnostics remain deferred.

The owner accepted the compute-device and corpus/index gates and conditionally accepted retention of the pinned dependencies. Reuse the ranking, latency and RAM receipts. The final candidate under `data/processed/phase72/final-rc` passed integrated regression, reproducibility, offline standalone installation and guarded bilingual retrieval with clean shutdown. Keep `2a895fa` as the accepted Phase 7.2 source and `8f8774c7` as the Phase 7.3 starting checkpoint. The archive retains its `c6f2770` build base. The source comparison and archive-member validation bridge these identities. [Final candidate and trust receipt](STAGE_7_2_PORTFOLIO_PACKAGE.md#final-phase-72-candidate)

The owner closed the retrieval optimization cycle. Retain the production depth-20 RRF and 3,000-token rank-order packer. Reuse the tracked aggregate summary and ignored artifact fingerprints. Resume only at a new owner-approved scope. Independent benchmark adjudication is pending and sealed held-out evaluation is deferred. [Retrieval optimization closeout](RETRIEVAL_OPTIMIZATION_CLOSEOUT.md)

For portfolio presentation, use the [README](../README.md), [bilingual walkthrough](PORTFOLIO_WALKTHROUGH.md), [case study](ENGINEERING_CASE_STUDY.md), and [release provenance](PORTFOLIO_RELEASE_PROVENANCE.md). Screenshot captions distinguish seeded fixtures and a synthetic native dashboard cohort. Historical receipts remain authoritative for usability, smoke, performance, and coverage evidence.

The owner accepted `v0.1.0` as a GitHub portfolio pre-release at fixed target `cd06d67`, reported independently verifying hosted CI #27, and accepted the four-file inventory. Reuse the original application and corpus/index ZIPs. The offline cache-backed install was verified. Uncached public dependency provisioning is documented and remains independently unverified. The [release checklist](STAGE_7_4_RELEASE_PREPARATION.md) identifies the exact installer copy, public-safe receipt, and approvals still needed.
