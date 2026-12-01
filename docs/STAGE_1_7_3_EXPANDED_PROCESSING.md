# Stage 1.7.3 expanded data processing

The offline pipeline uses the verified `cloudflare-expanded` snapshot and writes separate working outputs for 152 prepared documents, their enrichment records, and chunks. Every stage records its parent checksums. This is the review bundle for expanded processing. [Raw acquisition and EDA](STAGE_1_7_2_EXPANDED_ACQUISITION_EDA.md)

## Preservation and evidence

- The extended MDX rules accept flat literal string parameters. They substitute only direct `props.name` lookups in prose, inline code, and approved documentation links. Function calls, spreads, unsafe URL schemes, and duplicate keys fail closed or are flagged. Require the literal Render target to match the verified dependency and preserve the existing depth, cycle, and size limits. Nested call sites record their parameter values and source ranges. Rendered lines retain the template’s source position.
- The pinned TLS partial alias resolves to its verified physical file. Inline Render call sites keep the surrounding prose and lists, including the primary and secondary TSIG guidance. Literal `RuleID` values, WAF `Type` values, and escaped cipher identifiers retain exact casing and values. Embedded table markup stays inert to keep rows and cells intact. Static API form inputs survive as data, while generated client samples remain outside the prepared text.
- The per-article preservation ledger passes protected code, Markdown evidence, and verified source-map checks for all 152 articles. All 12 EDA size outliers were retained because their diagnostics, reference tables, and ordered procedures carry useful evidence. The missing description for the cache response bytes article remains absent.
- Both DNS probe guides remain. Their shared partials introduce similar troubleshooting steps, but their exact browser errors and explanations differ. `DNS_PROBE_FINISHED_NXDOMAIN` describes a completed lookup that returned a negative result. `DNS_PROBE_POSSIBLE` describes a resolver failure to find records for the requested hostname. The prepared documents retain distinct source records and substituted error names.

The reviewed inventory contains 55 exclusions and 24 retained table entries. The original four restrictions carry forward unchanged. The 19 new restrictions cover claims about complete runnable requests where generated client examples were omitted. The preserved literal inputs can support their own narrower claims. Nine articles require complementary evidence, and every chunk from those articles inherits the full policy. No automatic clearance is inferred from a different heading, split, or overlap. [Content preservation](../reports/preprocessing/cloudflare-expanded/quality.md) · [Exclusion inventory](../reports/preprocessing/cloudflare-expanded/unresolved-content.json) · [Dependency bindings](../reports/preprocessing/cloudflare-expanded/dependencies.json)

## Licensing and quarantine

Verified the recorded path, source digest, CC BY 4.0 license, and Cloudflare and contributors attribution for all 223 primary articles and partials. The pinned source inventory showed no file-level license notice candidates. The three licensing and attribution files remain part of the raw snapshot. Images, video, and their third-party assets remain outside the working dataset pending separate rights review. Captions, video titles, and source locators remain available for that review. The normalized data contains no unresolved text-rights entries. [Pinned license notice](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/README.md#license-and-legal-notices)

## Enrichment and chunking

The expanded taxonomy retains the pilot rules and adds eight labels for observed error codes and context-bound WAF rule IDs. It also maps four upstream content-type values found in the expansion. The evaluation sample contains 33 inherited pilot reviews and 13 reviewed additions. Document type agreed on 44 of 46 articles. Across 165 judged article-label pairs, precision was 100% and recall was 99.17%. The miss was the implied HTTP protocol in the error-header article. Extraction accuracy outside those judgments remains unmeasured.

The Tunnel common-errors and zone-apex guides remain classified as reference by upstream metadata. Their reviewed task-oriented labels disagree, so the report shows both. The SSL protocol error guide links to the cipher mismatch error using its exact name. The related code is a grounded mention. [Reviewed metadata and quality report](../reports/enrichment/cloudflare-expanded/report.md)

The unchanged 512/768/64 baseline produced 1,243 chunks with a median of 130 estimated tokens, seven oversized protected blocks, and 252 chunks below 64 estimated tokens. Three chunks overlap, with a maximum of 25 estimated tokens. Five exact duplicate groups remain traceable to repeated source passages. For example, the Tunnel status table appears directly in the guide and again in its nested Error 1033 partial. All 886,554 prepared characters are represented in ordered, contiguous chunk cores. [Chunk quality report](../reports/chunking/cloudflare-expanded/report.md)

## Reproduce offline

From the repository root, use the account that can read the verified raw snapshot.

```powershell
uv run --locked --offline python -m supportiq.data.preprocess --config config/preprocess/cloudflare-expanded.json
uv run --locked --offline python -m supportiq.data.enrichment --config config/enrichment/cloudflare-expanded.json
uv run --locked --offline python -m supportiq.data.chunking --config config/chunking/cloudflare-expanded.json
```

The normalized JSONL and manifest are in `data/processed/cloudflare-expanded/`, the enrichment bundle in `data/processed/enrichment/cloudflare-expanded/`, and the chunk bundle in `data/processed/chunks/cloudflare-expanded/`. Their matching report directories contain machine-readable metrics. Two offline builds produced 15 byte-identical artifacts. All 33 prepared pilot records and baseline artifact checksums matched. The complete suite passed 374 tests and reached 91.84% branch coverage against the 85% floor.

The raw snapshot and pilot artifacts are inputs only. Approval for Stage 1.7.4 is required before release activation, incremental processing, and rollback work.
