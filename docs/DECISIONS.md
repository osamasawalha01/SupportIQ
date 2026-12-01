# SupportIQ decision log

Approved entries summarize the project owner's requirements. When a decision changes, record the reason and affected releases before implementing it.

## Approved direction

| ID | Decision | Rationale and consequence |
| --- | --- | --- |
| D001 | Run core workflows locally with free components from the approved stack and Python 3.12 managed through uv. | Keeps the portfolio reproducible without paid services or external LLM API keys. Introduce packages and services in the stage that needs them. |
| D002 | Ground the corpus in official Cloudflare MDX. The original approximately 30-article proposal focused on DNS, SSL/TLS, and HTTP troubleshooting. | D011 revises the corpus size and category targets. Preserve source history and record corpus transformations. |
| D003 | Create 30 manually verified scenarios with English, MSA, Jordanian Arabic, and mixed Arabic–English variants. Split at the scenario-group level. | Supports multilingual evaluation and reduces leakage across translations. Include answerable, clarification, unsupported in-domain, and out-of-domain cases. |
| D004 | Use modular provider boundaries, isolated data, versioned evaluation, structured feedback and review, and continuous monitoring. | Allows retrieval and generation changes to be measured while protecting user data and preserving traceability. |
| D005 | Approve architecture changes and stage transitions with the project owner. | The project owner approved Stage 1.4 after verifying commit `c701766`. Stage 1.4 remains open for review before commit. |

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
| D013 | Use pytest-cov in the development group and apply an initial 85% branch-only minimum across the enrolled deterministic schema and data modules. Require explicit regression tests for critical behavior. | Report statement and branch counts independently. Treat integrity and security as strict gates, and finalize provisional AI quality and performance thresholds from development baselines before opening the final holdout. |

Cloudflare generally publishes its documentation under CC BY 4.0 and repository code under MIT, with exceptions noted upstream. Check the selected files for exceptions and carry attribution and transformation notices in any corpus release. [Cloudflare licensing notices](https://github.com/cloudflare/cloudflare-docs#license-and-legal-notices)

## Stage 1.4 implementation decisions

- Use PyYAML with a constrained safe loader for front matter and markdown-it-py for CommonMark structure. Apply a small set of inert MDX transformations and record remaining site-generated or visual content in the review inventory.
- Write a separate whole-article prepared contract using the six existing acquisition categories and one-based output-to-source line mappings. Keep the existing v1 corpus and benchmark contracts compatible.
- Verify the pinned source snapshot before and after processing. Bind preprocessing to the acquisition manifest, keep duplicates and outliers for review, and separate working exports from future release promotion. [Stage 1.4 notes](STAGE_1_4_PREPROCESSING.md)
- Preserve source-level evidence restrictions in prepared records. Verify the completed artifact set against its manifest. Require atomic promotion and a tested rollback before publishing the expanded retrieval-ready corpus. [Semantic review](STAGE_1_4_CONTENT_REVIEW.md)
- Build immutable local candidates and derive the release ID from the canonical manifest. Reuse a document only after verifying its baseline and matching the pinned source, recursive dependency, evidence-review, and transform fingerprints. Activation and rollback share an exclusive writer lock and require the expected current release ID. [Release design and operation](STAGE_1_7_4_RELEASES.md)
- Keep the expanded benchmark in separate v2 partition records while preserving the pilot v1 contract. Review facts and alternative joint evidence at pinned source ranges, keep the final holdout in independent custody, and freeze the evaluation configuration and thresholds before opening it. The repository audit found no verifiable custody record for a prior pilot holdout, so plan 40 fresh expanded held-out groups. [Benchmark protocol](STAGE_1_8_1_BENCHMARK_PROTOCOL.md)

## Open decisions

- Later Stage 1 work will decide chunk size and the benchmark evidence rubric after reviewing the prepared data.
- Stage 2 will select embedding and retrieval settings after measured development comparisons, including language-level quality, latency, and local resource use.
- Stages 3–6 will finalize workflow thresholds, feedback retention and access, deployment controls, and tool authorization within their own approval gates.
