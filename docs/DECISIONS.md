# SupportIQ decision log

Approved entries summarize the project owner's requirements. When a decision changes, record the reason and affected releases before implementing it.

## Approved direction

| ID | Decision | Rationale and consequence |
| --- | --- | --- |
| D001 | Run core workflows locally with free components from the approved stack and Python 3.12 managed through uv. | Keeps the portfolio reproducible without paid services or external LLM API keys. Introduce packages and services in the stage that needs them. |
| D002 | Ground the corpus in official Cloudflare MDX. The original approximately 30-article proposal focused on DNS, SSL/TLS, and HTTP troubleshooting. | D011 revises the corpus size and category targets. Preserve source history and record corpus transformations. |
| D003 | Create 30 manually verified scenarios with English, MSA, Jordanian Arabic, and mixed Arabic–English variants. Split at the scenario-group level. | Supports multilingual evaluation and reduces leakage across translations. Include answerable, clarification, unsupported in-domain, and out-of-domain cases. |
| D004 | Use modular provider boundaries, isolated data, versioned evaluation, structured feedback and review, and continuous monitoring. | Allows retrieval and generation changes to be measured while protecting user data and preserving traceability. |
| D005 | Approve architecture changes and stage transitions with the project owner. | Stage 1.1 hardening is committed. The project owner authorized the pinned 33-article acquisition and will review Stage 1.2 before it is committed or processing begins. |

## Approved Stage 1 design

| ID | Decision | Rationale and consequence |
| --- | --- | --- |
| D006 | Freeze acquisition to a Cloudflare repository commit and a curated manifest. Record both canonical URLs and immutable source locators. | Published links serve users. A commit, path, and range identify evidence even when the live page changes. Track relevant partials at the same commit. |
| D007 | Track curated inputs and release metadata in Git. Keep raw snapshots and generated JSONL in the existing ignored directories. | Gives reviewers small, auditable inputs and checksums. Requires a documented way to recreate or restore the pinned raw cache. |
| D008 | Publish deterministic UTF-8 JSONL with versioned schemas and a release manifest. Base incremental reuse on content and transform inputs. | Makes clean and incremental releases comparable. Retire stale records explicitly and publish only validated releases. |
| D009 | Preserve the versioned pilot split of 20 development and 10 held-out scenarios, with 15 answerable, 6 clarification, 6 unsupported in-domain, and 3 out-of-domain overall. DNS, SSL/TLS, and HTTP each appear in both splits and each has five answerable, two clarification, and two unsupported scenarios overall. | The original topic policy is explicit and independent of later taxonomy expansion. Keep all four variants together, retain frozen split assignments, and report the pilot's limits. |
| D010 | Extract the Markdown structure and a small, audited subset of Cloudflare MDX constructs. Review unmapped content before publishing. | Preserves support-critical content with a small parser surface. Choose extraction rules and any parser dependency after sampling the selected pages. |
| D011 | Validate the pipeline with 33 primary articles across six categories, including DNS Proxy Status, DNS TTL, and SSL/TLS Encryption Modes. Expand to about 150 curated articles before serious retrieval experiments. | The flexible expansion targets are 35 DNS, 30 SSL/TLS, 30 HTTP and origin connectivity, 20 CDN and caching, 20 security and WAF, and 15 general diagnostics. Keep the existing pin, licensing, attribution, and integrity requirements. |
| D012 | Expand evaluation to 100 independent scenarios with four language variants, 60 development and 40 untouched held-out, while preserving D009 as a separate pilot policy. | Screen exact and semantic duplicates, group related scenario families, and require human-reviewed rubrics and pinned source-level evidence. Reuse pilot held-out scenarios only if they stayed out of tuning and pass review against the expanded corpus. |
| D013 | Use pytest-cov in the development group and apply an initial 85% branch-only minimum to deterministic schema modules. Require explicit regression tests for critical behavior. | Report statement and branch counts independently. Treat integrity and security as strict gates, and finalize provisional AI quality and performance thresholds from development baselines before opening the final holdout. |

Cloudflare generally publishes its documentation under CC BY 4.0 and repository code under MIT, with exceptions noted upstream. Check the selected files for exceptions and carry attribution and transformation notices in any corpus release. [Cloudflare licensing notices](https://github.com/cloudflare/cloudflare-docs#license-and-legal-notices)

## Open decisions

- Later Stage 1 work will decide the supported MDX constructs, parser, size limits, and benchmark evidence rubric after reviewing the acquired source material.
- Stage 2 will select embedding and retrieval settings after measured development comparisons, including language-level quality, latency, and local resource use.
- Stages 3–6 will finalize workflow thresholds, feedback retention and access, deployment controls, and tool authorization within their own approval gates.
