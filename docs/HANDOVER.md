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
4. Check the latest explicit owner instruction. The owner accepted Phase 6.1 and authorized its closeout, publication, and hosted CI verification. Check the result for the exact closeout commit. Wait for separate Phase 6.2 architecture approval before any new implementation, installation, live diagnostics, or deployment.

## Mandatory phase closeout

1. List the exact intended changes and confirm preservation of existing work. Identify approvals, rejected approaches, newly known limits, and actions still requiring review.
2. Choose the smallest verification that establishes the requested outcome. Reuse accepted evidence when the source, configuration, inputs, and environment are applicable. Keep the original denominator, mode, and sample size when quoting evidence. Separate fixed-ranking replay, fixture tests, live trials, and independently reviewed evaluation.
3. For new verification, record the command, environment and tool versions, Git source identity or working-tree SHA-256 paths, asset/benchmark/profile IDs, result, skipped cases, and exact pure branch counts. Preserve the sanitized original receipt separately. If contemporaneous source hashes are missing, state that limit. Do not retrofit an attestation from later fingerprints.
4. Update [project state](PROJECT_STATE.md) and this handover if the active gate changes. Add timeline or incident entries to the [engineering log](ENGINEERING_LOG.md) and evidence pointers to the [verification index](VERIFICATION_INDEX.md). Update the roadmap for sequence, decisions for owner-approved choices, requirements for changed acceptance boundaries, architecture for implementation, and security for trust changes. Keep detailed historical receipts and stage reports authoritative. Check changed links and whitespace.
5. State what changed, what verified, and what is pending. Stop for owner review before advancing, committing, pushing, or deploying. Only transfer sanitized receipts and public metadata. Leave private holdout contents, credentials, keys, raw logs, and operational records in their protected environments.

## First review to resume

Open the [Phase 6.1 threat model](STAGE_6_1_DIAGNOSTIC_POLICY.md), the [source-bound owner acceptance receipt](VERIFICATION_INDEX.md#phase-61-source-bound-owner-acceptance), and the [live integration obligations](SECURITY.md#stage-6-integration-obligations). The historical ten-file checkpoint retains its original attestation limits. Use the later receipt for the exact Windows-tested source and the commit-specific Actions result for hosted verification.
