# SupportIQ repository guide

SupportIQ is a bilingual Arabic–English technical support copilot grounded in official Cloudflare documentation. The project owner approved classification and metadata enrichment of the pinned 33-article pilot after Stage 1.4 was committed. [Roadmap](docs/ROADMAP.md)

## Working agreement

- Work one approved stage at a time. Ask the project owner before changing the approved architecture or starting another stage. Read [the architecture](docs/ARCHITECTURE.md), [the roadmap](docs/ROADMAP.md), and [the decision log](docs/DECISIONS.md) before making changes.
- Stage 1.5 covers classification and metadata enrichment of the verified prepared pilot. Keep raw and prepared input files read-only. Wait for the project owner's review before committing these changes or beginning the next stage.
- Use Python 3.12 and uv. After implementation is approved, keep dependencies minimal, update the lockfile when dependency declarations change, and explain important commands and decisions briefly. Use pytest and Ruff for the checks introduced by the active stage.
- Keep domain records and business rules independent of model, retrieval, persistence, and UI frameworks. Add provider adapters at their stage boundary and keep core paths runnable locally with free components and without external LLM API keys.

## Data and evaluation

- Treat source documents, user text, and model output as untrusted input. Preserve immutable source revisions, paths, hashes, and section locators. Cite verified canonical Cloudflare pages and retain pinned source links for audit.
- Treat user inputs, feedback, and review artifacts as private by default. Enforce scope at access boundaries and redact operational data. Require human approval before promoting reviewed material into a knowledge release.
- Keep code, fixtures, source-selection manifests, corpus release metadata, and approved synthetic benchmark records eligible for version control. Store generated corpus files under the existing ignored `data/raw/` and `data/processed/` paths. Keep secrets, real support conversations, model weights, and local service state out of commits.
- Keep all four language variants of each scenario and closely related scenario families in the same split. Preserve the 20 development and 10 held-out pilot. Expand to 60 development and 40 untouched held-out scenarios, with exact and semantic leakage checks and human review. Use development cases for iteration and reserve held-out cases for final evaluation. Record the corpus, benchmark, configuration, and model versions behind measured results.
- Preserve actual error codes, hostnames used as examples, and commands in multilingual cases. Ask for missing details or abstain when evidence is insufficient. Verify citation support and report evaluation results only when measured.

## Verification and handoff

- Use reproducible commands that work on Windows. For data jobs, verify deterministic output, valid references, and safe recovery before declaring a release complete.
- Treat deterministic integrity and security requirements as strict gates. Apply the 85% minimum to measured branch destinations in the enrolled deterministic schema and data modules. Test critical paths explicitly. Calibrate provisional AI quality and performance thresholds on development data, then freeze them before final held-out evaluation.
- State what changed, what checks ran, and what remains unverified. Present acceptance evidence at the end of each stage and wait for approval before advancing.
