# Stage 1.7.2 expanded acquisition and EDA

The separate `cloudflare-expanded` raw snapshot contains all **152 approved primary MDX articles**, **71 text partials**, and **three license and attribution files** at the existing Cloudflare commit. It preserves **945,625 raw bytes** across 226 source files. All 54 pilot inputs matched their recorded Git and SHA-256 identities before reuse. The expanded copy has independent files and the unchanged pilot manifest records still match. [Approved selection](STAGE_1_7_1_EXPANDED_SELECTION.md) · [Closed selection](../data/manifests/cloudflare-expanded.selection.json) · [Verified corpus manifest](../data/manifests/cloudflare-expanded.corpus.json)

## Acquisition and dependency review

The acquisition reused the exact canonical route checks from Stage 1.7.1. The remaining 119 articles and 53 partials were fetched from the pinned repository. Git blob IDs and byte lengths were checked before staging, and acquisition computed SHA-256s from the original bytes. MDX and license files decoded as UTF-8. The raw snapshot and its exports passed offline verification. [Acquisition report](CLOUDFLARE_EXPANDED_ACQUISITION_REPORT.md)

There are 111 literal partial references and 48 primary articles with direct dependencies. The deepest chain is three hops and the final graph has zero missing literal targets. Discovery found 51 partials beyond the 20 provisional entries. Two changes were needed to close the graph safely. The Tunnel guide uses nested literal paths, and two SSL pages refer to the same TLS 1.3 partial using an upstream collection ID with different punctuation from the filename. The scanner accepts nested safe path segments and records the revision-bound alias to the physical file. Absolute paths, traversal, and dynamic `file` or `product` references still fail validation. [Pinned Render implementation](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/components/Render.astro)

The pinned licensing files remain part of the snapshot and the manifest records Cloudflare and contributors attribution. The source scan found zero explicit license notice candidates. Documentation carries CC BY 4.0 subject to upstream exceptions. Repository code carries MIT under the upstream notice. Linked sites, third-party media, and generated materials need their own review before redistribution. [Pinned licensing notice](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/README.md#license-and-legal-notices)

## EDA comparison

Both runs used the pilot settings, including character count divided by four for token estimates, the 1.5 IQR outlier rule, and three-word shingle Jaccard similarity at a 0.30 review threshold. These are lexical and structural measurements. [Expanded configuration](../config/eda/cloudflare-expanded.json) · [Full EDA report](../reports/eda/cloudflare-expanded/report.md) · [Machine-readable results](../reports/eda/cloudflare-expanded/summary.json)

| Measure | Pilot | Expanded |
| --- | ---: | ---: |
| Primary articles | 33 | 152 |
| Primary bytes | 202,925 | 862,404 |
| Median estimated tokens | 1,235 | 967.5 |
| 95th-percentile estimated tokens | 3,777 | 3,828 |
| Largest estimated token count | 6,542 | 9,617 |
| Byte-size outliers | 4 | 12 |
| Headings | 249 | 1,074 |
| Fenced code blocks | 61 | 175 |
| Tables | 10 | 97 |
| Warnings | 11 | 42 |
| Distinct error-code strings | 26 | 46 |
| Distinct command names | 10 | 12 |
| Configuration example matches | 0 | 27 |
| Exact duplicate groups | 0 | 0 |
| Near-duplicate candidates | 0 | 1 |

The 152 primary files use LF and contain no BOMs, replacement characters, or unexpected control characters. The Edge versus cache response bytes article lacks a description. The largest article is WAF rate limiting best practices at 38,480 bytes. The only pair above the near-duplicate threshold is `DNS_PROBE_FINISHED_NXDOMAIN` and `DNS_PROBE_POSSIBLE` at 0.404 across 11,476 comparisons. Keep both for now and check which parts of their shared parameterized templates represent different symptoms.

| Category | Articles | Primary bytes |
| --- | ---: | ---: |
| DNS | 35 | 177,250 |
| SSL/TLS | 32 | 163,468 |
| HTTP and origin | 30 | 115,477 |
| CDN and cache | 20 | 152,684 |
| Security and WAF | 20 | 145,236 |
| General diagnostics | 15 | 108,289 |

## Support-critical items for preprocessing review

The static inventory recorded **43 dynamic-expression flags**, **10 parameterized Render references**, **6 partial parameter declarations**, **28 image or media references**, and **332 external-link flags** across primary articles and partials. Linked pages and media are outside the literal text dependency closure. Review unfamiliar components and all flagged text before promoting it as sufficient answer evidence. The expanded snapshot leaves the four pilot evidence restrictions in effect. [Full source locations](../reports/eda/cloudflare-expanded/documents.jsonl) · [Pilot evidence restrictions](STAGE_1_4_CONTENT_REVIEW.md)

| Source location | Risk and required review |
| --- | --- |
| Tunnel common errors, lines 21 and 28 | Render supplies the status definitions and common-error procedures. The second include passes support and configuration URLs into the partial. Verify parameter substitution and trace the expanded text back to both source files. |
| DNS probe guides, lines 16 and 30 | Shared partials receive the error name. Preserve the distinct browser errors when comparing or deduplicating the guides. |
| TLS 1.3, line 62, and cipher-suite troubleshooting, line 48 | The physical partial supplies the TLS 1.3 cipher limitation. Carry the alias into extraction and verify that the limitation remains in both articles. |
| WAF managed-rule troubleshooting, lines 31 and 70, and network ports, line 73 | `RuleID` carries exact rule identifiers. Preserve their literal values and review generated labels. |
| WAF rate-limiting parameters, lines 21–39 | `Type` supplies data types needed to configure rules. Preserve the type literals with their fields. |
| DNSSEC active migration, lines 45–69, and purge cache key, lines 27–65 | `APIRequest` carries operation details. Verify literal inputs, generated examples, and any missing request context before treating them as executable guidance. |
| Strict SSL-Only Origin Pull, line 25 | The Stream component is a separate media reference. Check claims that depend on the video against verified text or separately reviewed evidence. |

Client mTLS appeared in three primary articles and zone-transfer signals in five. These smaller lexical groups merit scenario-level review. Provider-specific DNS migration, server-specific visitor IP configuration, and advanced Workers diagnostics remain coverage gaps. Category and signal counts measure mentions and selection breadth.

## Reproduce offline

From the repository root, use the account that owns the raw snapshot.

```powershell
uv run --locked --offline python -m supportiq.data.acquire --selection data/manifests/cloudflare-expanded.selection.json --verify
uv run --locked --offline python -m supportiq.data.eda --config config/eda/cloudflare-expanded.json
```

Two offline EDA runs produced byte-identical JSONL, summary, Markdown report, and three PNGs. Pilot EDA hashes stayed identical. If the expanded raw snapshot needs to be restored from upstream, pass `--reuse-selection data/manifests/cloudflare-pilot.selection.json` to the acquisition command without `--verify`. Reuse checks the prior snapshot and validates each copied file against its recorded SHA-256. This stage stops at verified source material and EDA.
