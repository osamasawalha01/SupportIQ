# SupportIQ repository guide

SupportIQ is a local-first Arabic–English technical support workspace grounded in official Cloudflare documentation. The evidence-first product and its quality, security, and deployment limits are recorded in the [project state](docs/PROJECT_STATE.md).

## Mandatory session start

1. Read this guide, the [project state](docs/PROJECT_STATE.md), and the [handover](docs/HANDOVER.md). Check HEAD, staged changes, and the full working tree, including untracked files. Treat existing changes as owner work until their provenance is established.
2. Read the [roadmap](docs/ROADMAP.md), [architecture](docs/ARCHITECTURE.md), [requirements](docs/REQUIREMENTS.md), and [decisions](docs/DECISIONS.md) relevant to the requested phase. Use the [engineering log](docs/ENGINEERING_LOG.md), [verification index](docs/VERIFICATION_INDEX.md), and [security boundaries](docs/SECURITY.md) to recover evidence and constraints.
3. Reconcile the requested work with the latest explicit owner approval, current source, and recorded verification. If a material conflict cannot be resolved from those sources, ask the owner. Historical notes and conversation recollections cannot authorize a stage transition.

## Working agreement

- Work one approved phase at a time. Obtain owner approval before changing the architecture, advancing a stage, installing new phase dependencies or downloading models, performing live diagnostic or inference trials, or committing, pushing, or deploying. An accepted plan authorizes only the scope it names.
- Use the locked Python 3.12 and uv environment and the approved frontend toolchain. Keep dependencies minimal and explain meaningful decisions and commands briefly. Keep domain records and policy independent of model, retrieval, persistence, and UI adapters. Keep core workflows free and local.
- Treat downloaded documents, user input, model output, and tool results as untrusted. Preserve source revisions, paths, hashes, and source ranges. Keep document citations separate from live observations. Protect access by scope and enforce privacy at the server.
- Preserve the versioned v1 benchmark policy. Keep all four language variants and related scenario families together. Use only the approved development set for iteration. Retain held-out or custody artifacts in their protected environment. Never access them from normal development or include them in a handover.
- Keep generated data, operational records, queries, credentials, private logs, and model weights out of Git and shared receipts. Preserve technical literals and source attribution. Do not infer approval, answer accuracy, independent review, or production capacity from weaker evidence.

## Execution efficiency

- Start from the current checkpoint and read only the contracts, evidence, and files relevant to the approved task. Reuse valid receipts. Reopen historical work only when a specific discrepancy or changed input affects the decision.
- Use targeted tests during iteration and one applicable final regression run after executable changes settle. Keep tool output and closeout reports focused on exact changes, measured results, failures, and unresolved limits.

## Mandatory phase closeout

1. Review the exact changed files against the approved scope. Preserve reviewed code and artifacts unless the owner authorizes revision. Run only verification needed for that scope, and reuse valid evidence where the implementation and environment still match.
2. Record the command, environment, source identity or working-tree digest, inputs, result, and test or metric denominators. Treat integrity and security checks as strict gates. Keep the three **85% pure branch** gates for aggregate, enrolled, and schema coverage. Document what was measured, inherited, unavailable, or deferred. Never invent an attestation for an earlier run.
3. Update the [project state](docs/PROJECT_STATE.md) and [handover](docs/HANDOVER.md). Record decisions, incidents, and evidence in their owning documents or stage reports. Add links from the verification index when new evidence changes what can be claimed. Keep historical receipts and stage reports intact.
4. Report the exact change set, evidence, outstanding limits and next authorized action. Stop at the owner review gate. Check staged scope, whitespace, and privacy exclusions before any separately approved commit.
