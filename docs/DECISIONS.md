# SupportIQ decision log

Approved entries summarize the project owner's requirements. Proposed entries are design choices for Stage 1 review. When a decision changes, record the reason and affected releases before implementing it.

## Approved direction

| ID | Decision | Rationale and consequence |
| --- | --- | --- |
| D001 | Run core workflows locally with free components from the approved stack and Python 3.12 managed through uv. | Keeps the portfolio reproducible without paid services or external LLM API keys. Introduce packages and services in the stage that needs them. |
| D002 | Ground the first corpus in approximately 30 official Cloudflare MDX articles on DNS, SSL/TLS, and HTTP troubleshooting. | Gives the project a tractable, attributable domain. Preserve source history and record corpus transformations. |
| D003 | Create 30 manually verified scenarios with English, MSA, Jordanian Arabic, and mixed Arabic–English variants. Split at the scenario-group level. | Supports multilingual evaluation and reduces leakage across translations. Include answerable, clarification, unsupported in-domain, and out-of-domain cases. |
| D004 | Use modular provider boundaries, isolated data, versioned evaluation, structured feedback and review, and continuous monitoring. | Allows retrieval and generation changes to be measured while protecting user data and preserving traceability. |
| D005 | Approve architecture changes and stage transitions with the project owner. | Stage 1.1 is authorized. Acquisition and preprocessing require review and approval of Stage 1.1. |

## Approved Stage 1 design

| ID | Decision | Rationale and consequence |
| --- | --- | --- |
| D006 | Freeze acquisition to a Cloudflare repository commit and a curated manifest. Record both canonical URLs and immutable source locators. | Published links serve users. A commit, path, and range identify evidence even when the live page changes. Track relevant partials at the same commit. |
| D007 | Track curated inputs and release metadata in Git. Keep raw snapshots and generated JSONL in the existing ignored directories. | Gives reviewers small, auditable inputs and checksums. Requires a documented way to recreate or restore the pinned raw cache. |
| D008 | Publish deterministic UTF-8 JSONL with versioned schemas and a release manifest. Base incremental reuse on content and transform inputs. | Makes clean and incremental releases comparable. Retire stale records explicitly and publish only validated releases. |
| D009 | Use a pilot split of 20 development and 10 held-out scenarios, with 15 answerable, 6 clarification, 6 unsupported in-domain, and 3 out-of-domain scenarios overall. Keep each scenario's four language variants in a single partition and expand the benchmark before making production-quality claims. | Preserves all outcomes in both splits and prevents translated variants from crossing partitions. Retain frozen split assignments and report the pilot's sample size and limitations. |
| D010 | Extract the Markdown structure and a small, audited subset of Cloudflare MDX constructs. Review unmapped content before publishing. | Preserves support-critical content with a small parser surface. Choose extraction rules and any parser dependency after sampling the selected pages. |

Cloudflare generally publishes its documentation under CC BY 4.0 and repository code under MIT, with exceptions noted upstream. Check the selected files for exceptions and carry attribution and transformation notices in any corpus release. [Cloudflare licensing notices](https://github.com/cloudflare/cloudflare-docs#license-and-legal-notices)

## Open decisions

- Stage 1 will freeze the exact source selection, supported MDX constructs, parser choice, size limits, and benchmark evidence rubric after reviewing the source material. The roadmap records the article range and topic floor.
- Stage 2 will select embedding and retrieval settings after measured development comparisons, including language-level quality, latency, and local resource use.
- Stages 3–6 will finalize workflow thresholds, feedback retention and access, deployment controls, and tool authorization within their own approval gates.
