# cloudflare-expanded exploratory data analysis

Snapshot `cloudflare-expanded` at commit `be75601da344ef0b015d0c3b6d31b97b26f684cd`. Raw SHA-256 verification: **passed**.
This report and its figures summarize Cloudflare Developer Documentation by Cloudflare and contributors under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). [Pinned source and notices](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/README.md#license-and-legal-notices).

## Snapshot reconciliation

| Source role | Files | Bytes |
| --- | --- | --- |
| Primary articles | 152 | 862,404 |
| Supporting MDX partials | 71 | 61,669 |
| License and attribution files | 3 | 21,552 |
| Total | 226 | 945,625 |

## Corpus coverage and size

Article counts and length distributions describe primary sources. Byte counts use the original files. Character counts use decoded Unicode, including a BOM when present. Lines are physical source lines. Words are Unicode `\w+` matches. Word counts and token estimates include MDX markup and metadata.

![Article count and source size per acquisition category](category-volume.png)

| Category | Articles | Bytes | Words | Estimated tokens |
| --- | --- | --- | --- | --- |
| CDN and caching | 20 | 152,684 | 21,960 | 38,135 |
| DNS | 35 | 177,250 | 25,423 | 44,296 |
| General diagnostics | 15 | 108,289 | 15,607 | 27,058 |
| HTTP and origin | 30 | 115,477 | 16,617 | 28,866 |
| Security and WAF | 20 | 145,236 | 18,824 | 36,307 |
| SSL/TLS | 32 | 163,468 | 22,799 | 40,841 |

![Histograms of primary article sizes and token estimates](document-sizes.png)

| Metric | n | Min | Q1 | Median | Mean | Q3 | P95 | Max | Std dev | Total |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Bytes | 152 | 721 | 2,271.5 | 3,871.5 | 5,673.71 | 6,615.5 | 15,319.85 | 38,480 | 5,534.36 | 862,404 |
| Characters | 152 | 721 | 2,271.5 | 3,869.5 | 5,669.69 | 6,611 | 15,308.25 | 38,468 | 5,530.88 | 861,793 |
| Words | 152 | 96 | 338.25 | 563.5 | 797.57 | 957.75 | 2,316.1 | 4,013 | 723.98 | 121,230 |
| Lines | 152 | 21 | 44 | 69 | 101.28 | 121.5 | 246.8 | 582 | 97.89 | 15,394 |
| Estimated tokens | 152 | 181 | 568 | 967.5 | 1,417.78 | 1,652.75 | 3,827.7 | 9,617 | 1,382.71 | 215,503 |

Estimated tokens round up at 4.0 characters per token. Confirm actual token lengths once a tokenizer is selected. Standard deviations are sample estimates. Quartile fences flag candidates for review using 1.5× the interquartile range.

### Size outliers

| Metric | Lower fence | Upper fence | Article | Value |
| --- | --- | --- | --- | --- |
| Bytes | -4,244.5 | 13,131.5 | `src/content/docs/cache/concepts/cache-control.mdx` | 21,416 |
| Bytes | -4,244.5 | 13,131.5 | `src/content/docs/cache/how-to/cache-rules/settings.mdx` | 25,879 |
| Bytes | -4,244.5 | 13,131.5 | `src/content/docs/cache/troubleshooting/investigating-uncached-responses.mdx` | 14,272 |
| Bytes | -4,244.5 | 13,131.5 | `src/content/docs/dns/manage-dns-records/reference/dns-record-types.mdx` | 20,544 |
| Bytes | -4,244.5 | 13,131.5 | `src/content/docs/dns/zone-setups/troubleshooting/pending-nameservers.mdx` | 13,808 |
| Bytes | -4,244.5 | 13,131.5 | `src/content/docs/fundamentals/reference/http-headers.mdx` | 14,133 |
| Bytes | -4,244.5 | 13,131.5 | `src/content/docs/speed/troubleshooting/slow-website.mdx` | 21,555 |
| Bytes | -4,244.5 | 13,131.5 | `src/content/docs/ssl/edge-certificates/changing-dcv-method/troubleshooting.mdx` | 16,482 |
| Bytes | -4,244.5 | 13,131.5 | `src/content/docs/support/troubleshooting/general-troubleshooting/gathering-information-for-troubleshooting-sites.mdx` | 26,177 |
| Bytes | -4,244.5 | 13,131.5 | `src/content/docs/waf/analytics/security-analytics.mdx` | 14,369 |
| Bytes | -4,244.5 | 13,131.5 | `src/content/docs/waf/rate-limiting-rules/best-practices.mdx` | 38,480 |
| Bytes | -4,244.5 | 13,131.5 | `src/content/docs/waf/rate-limiting-rules/parameters.mdx` | 23,536 |
| Characters | -4,237.75 | 13,120.25 | `src/content/docs/cache/concepts/cache-control.mdx` | 21,380 |
| Characters | -4,237.75 | 13,120.25 | `src/content/docs/cache/how-to/cache-rules/settings.mdx` | 25,873 |
| Characters | -4,237.75 | 13,120.25 | `src/content/docs/cache/troubleshooting/investigating-uncached-responses.mdx` | 14,200 |
| Characters | -4,237.75 | 13,120.25 | `src/content/docs/dns/manage-dns-records/reference/dns-record-types.mdx` | 20,530 |
| Characters | -4,237.75 | 13,120.25 | `src/content/docs/dns/zone-setups/troubleshooting/pending-nameservers.mdx` | 13,796 |
| Characters | -4,237.75 | 13,120.25 | `src/content/docs/fundamentals/reference/http-headers.mdx` | 14,129 |
| Characters | -4,237.75 | 13,120.25 | `src/content/docs/speed/troubleshooting/slow-website.mdx` | 21,555 |
| Characters | -4,237.75 | 13,120.25 | `src/content/docs/ssl/edge-certificates/changing-dcv-method/troubleshooting.mdx` | 16,466 |
| Characters | -4,237.75 | 13,120.25 | `src/content/docs/support/troubleshooting/general-troubleshooting/gathering-information-for-troubleshooting-sites.mdx` | 26,167 |
| Characters | -4,237.75 | 13,120.25 | `src/content/docs/waf/analytics/security-analytics.mdx` | 14,361 |
| Characters | -4,237.75 | 13,120.25 | `src/content/docs/waf/rate-limiting-rules/best-practices.mdx` | 38,468 |
| Characters | -4,237.75 | 13,120.25 | `src/content/docs/waf/rate-limiting-rules/parameters.mdx` | 23,534 |
| Words | -591 | 1,887 | `src/content/docs/cache/concepts/cache-control.mdx` | 2,892 |
| Words | -591 | 1,887 | `src/content/docs/cache/how-to/cache-rules/settings.mdx` | 3,363 |
| Words | -591 | 1,887 | `src/content/docs/cache/troubleshooting/investigating-uncached-responses.mdx` | 2,168 |
| Words | -591 | 1,887 | `src/content/docs/dns/manage-dns-records/reference/dns-record-types.mdx` | 2,880 |
| Words | -591 | 1,887 | `src/content/docs/fundamentals/reference/http-headers.mdx` | 2,272 |
| Words | -591 | 1,887 | `src/content/docs/speed/troubleshooting/slow-website.mdx` | 3,061 |
| Words | -591 | 1,887 | `src/content/docs/ssl/edge-certificates/changing-dcv-method/troubleshooting.mdx` | 2,370 |
| Words | -591 | 1,887 | `src/content/docs/support/troubleshooting/general-troubleshooting/gathering-information-for-troubleshooting-sites.mdx` | 3,986 |
| Words | -591 | 1,887 | `src/content/docs/waf/analytics/security-analytics.mdx` | 2,047 |
| Words | -591 | 1,887 | `src/content/docs/waf/rate-limiting-rules/best-practices.mdx` | 4,013 |
| Words | -591 | 1,887 | `src/content/docs/waf/rate-limiting-rules/parameters.mdx` | 2,710 |
| Lines | -72.25 | 237.75 | `src/content/docs/cache/concepts/cache-control.mdx` | 343 |
| Lines | -72.25 | 237.75 | `src/content/docs/cache/how-to/cache-response-rules/settings.mdx` | 249 |
| Lines | -72.25 | 237.75 | `src/content/docs/cache/how-to/cache-rules/settings.mdx` | 558 |
| Lines | -72.25 | 237.75 | `src/content/docs/dns/dnssec/troubleshooting.mdx` | 240 |
| Lines | -72.25 | 237.75 | `src/content/docs/dns/manage-dns-records/reference/dns-record-types.mdx` | 479 |
| Lines | -72.25 | 237.75 | `src/content/docs/speed/troubleshooting/slow-website.mdx` | 485 |
| Lines | -72.25 | 237.75 | `src/content/docs/ssl/edge-certificates/changing-dcv-method/troubleshooting.mdx` | 241 |
| Lines | -72.25 | 237.75 | `src/content/docs/ssl/edge-certificates/custom-certificates/troubleshooting.mdx` | 245 |
| Lines | -72.25 | 237.75 | `src/content/docs/support/troubleshooting/general-troubleshooting/gathering-information-for-troubleshooting-sites.mdx` | 582 |
| Lines | -72.25 | 237.75 | `src/content/docs/waf/analytics/security-analytics.mdx` | 241 |
| Lines | -72.25 | 237.75 | `src/content/docs/waf/rate-limiting-rules/best-practices.mdx` | 480 |
| Lines | -72.25 | 237.75 | `src/content/docs/waf/rate-limiting-rules/parameters.mdx` | 275 |
| Estimated tokens | -1,059.12 | 3,279.88 | `src/content/docs/cache/concepts/cache-control.mdx` | 5,345 |
| Estimated tokens | -1,059.12 | 3,279.88 | `src/content/docs/cache/how-to/cache-rules/settings.mdx` | 6,469 |
| Estimated tokens | -1,059.12 | 3,279.88 | `src/content/docs/cache/troubleshooting/investigating-uncached-responses.mdx` | 3,550 |
| Estimated tokens | -1,059.12 | 3,279.88 | `src/content/docs/dns/manage-dns-records/reference/dns-record-types.mdx` | 5,133 |
| Estimated tokens | -1,059.12 | 3,279.88 | `src/content/docs/dns/zone-setups/troubleshooting/pending-nameservers.mdx` | 3,449 |
| Estimated tokens | -1,059.12 | 3,279.88 | `src/content/docs/fundamentals/reference/http-headers.mdx` | 3,533 |
| Estimated tokens | -1,059.12 | 3,279.88 | `src/content/docs/speed/troubleshooting/slow-website.mdx` | 5,389 |
| Estimated tokens | -1,059.12 | 3,279.88 | `src/content/docs/ssl/edge-certificates/changing-dcv-method/troubleshooting.mdx` | 4,117 |
| Estimated tokens | -1,059.12 | 3,279.88 | `src/content/docs/support/troubleshooting/general-troubleshooting/gathering-information-for-troubleshooting-sites.mdx` | 6,542 |
| Estimated tokens | -1,059.12 | 3,279.88 | `src/content/docs/waf/analytics/security-analytics.mdx` | 3,591 |
| Estimated tokens | -1,059.12 | 3,279.88 | `src/content/docs/waf/rate-limiting-rules/best-practices.mdx` | 9,617 |
| Estimated tokens | -1,059.12 | 3,279.88 | `src/content/docs/waf/rate-limiting-rules/parameters.mdx` | 5,884 |

### Coverage signals

These lexical signals identify places to inspect for technical evidence. Verify candidate support by reading the relevant source sections.

| Signal | Documents | Nonzero category counts |
| --- | --- | --- |
| Cache purge | 7 | CDN and caching (5), DNS (1), Security and WAF (1) |
| Cdn cache status | 18 | CDN and caching (10), HTTP and origin (3), General diagnostics (4), Security and WAF (1) |
| Client mtls | 3 | SSL/TLS (3) |
| Diagnostic evidence | 16 | Security and WAF (3), HTTP and origin (7), General diagnostics (5), SSL/TLS (1) |
| Dns delegation | 21 | DNS (16), General diagnostics (1), SSL/TLS (4) |
| Dns ttl or resolution cache | 24 | CDN and caching (11), DNS (12), General diagnostics (1) |
| Dnssec validation | 13 | DNS (12), SSL/TLS (1) |
| Origin connectivity | 11 | CDN and caching (1), DNS (1), HTTP and origin (6), SSL/TLS (2), General diagnostics (1) |
| Origin tls validation | 12 | General diagnostics (2), SSL/TLS (8), HTTP and origin (2) |
| Rate limiting | 21 | General diagnostics (2), CDN and caching (3), Security and WAF (10), DNS (1), HTTP and origin (4), SSL/TLS (1) |
| Secondary dns transfers | 5 | DNS (5) |
| Waf block or challenge | 38 | General diagnostics (7), Security and WAF (19), CDN and caching (3), DNS (1), HTTP and origin (7), SSL/TLS (1) |

## Metadata and encoding

| Field | Missing article count | Affected paths |
| --- | --- | --- |
| `article_id` | 0 | — |
| `category` | 0 | — |
| `canonical_url` | 0 | — |
| `source_url` | 0 | — |
| `blob_id` | 0 | — |
| `sha256` | 0 | — |
| `metadata.title` | 0 | — |
| `metadata.description` | 1 | `src/content/docs/cache/troubleshooting/edge-vs-cache-response-bytes.mdx` |
| `metadata.pcx_content_type` | 0 | — |

| Encoding or newline signal | Count |
| --- | --- |
| LF | 152 |
| Files with a UTF-8 BOM | 0 |
| Replacement character occurrences | 0 |
| Control character occurrences | 0 |

## MDX structure and technical literals

The primary article inventory uses lexical matches on inert MDX. Features can overlap, such as a command inside a fenced code block. Inspect examples before using the counts to define parser behavior.
Error codes can come from titles or the source body. Component totals sum distinct names per file, including imported names. Configuration examples count only recognized fenced language tags.

![Observed MDX features by files containing them and total occurrences](mdx-structure.png)

| Structure | Files containing it | Occurrences |
| --- | --- | --- |
| Code blocks | 47 | 175 |
| Component types | 88 | 208 |
| Heading jumps | 4 | 4 |
| Headings | 145 | 1074 |
| Links | 148 | 1863 |
| Tables | 36 | 97 |
| Unclosed fences | 0 | 0 |
| Warnings | 33 | 42 |

Configuration example matches: **27**. The table shows up to 12 of the most frequent distinct strings in each group. Inspect individual occurrences before treating them as actionable instructions.

| Signal | Literal | Occurrences |
| --- | --- | --- |
| Error code | `502` | 13 |
| Error code | `ERR_SSL_VERSION_OR_CIPHER_MISMATCH` | 8 |
| Error code | `SERVFAIL` | 8 |
| Error code | `524` | 7 |
| Error code | `500` | 6 |
| Error code | `1016` | 5 |
| Error code | `526` | 5 |
| Error code | `NXDOMAIN` | 5 |
| Error code | `503` | 4 |
| Error code | `522` | 4 |
| Error code | `DNS_PROBE_FINISHED_NXDOMAIN` | 4 |
| Error code | `DNS_PROBE_POSSIBLE` | 4 |
| Command | `host` | 76 |
| Command | `dig` | 69 |
| Command | `curl` | 52 |
| Command | `mtr` | 37 |
| Command | `traceroute` | 33 |
| Command | `openssl` | 25 |
| Command | `cloudflared` | 9 |
| Command | `ping` | 9 |
| Command | `nslookup` | 6 |
| Command | `grep` | 5 |
| Command | `Resolve-DnsName` | 2 |
| Command | `tracert` | 2 |

## Partial dependencies and review items

The static inventory records 111 literal references to 71 distinct partials. 48 primary articles use partials. Unresolved literal paths: 0.

| Shared partial | Primary articles |
| --- | --- |
| `src/content/partials/analytics/case-sensitivity-note.mdx` | ['src/content/docs/analytics/account-and-zone-analytics/zone-analytics.mdx', 'src/content/docs/waf/analytics/security-analytics.mdx'] |
| `src/content/partials/dns/a-aaaa-definition.mdx` | ['src/content/docs/dns/manage-dns-records/reference/dns-record-types.mdx', 'src/content/docs/dns/manage-dns-records/troubleshooting/records-with-same-name.mdx'] |
| `src/content/partials/dns/api-field-definitions.mdx` | ['src/content/docs/dns/manage-dns-records/how-to/create-subdomain.mdx', 'src/content/docs/dns/manage-dns-records/how-to/create-zone-apex.mdx', 'src/content/docs/dns/manage-dns-records/reference/dns-record-types.mdx'] |
| `src/content/partials/dns/cname-definition.mdx` | ['src/content/docs/dns/manage-dns-records/reference/dns-record-types.mdx', 'src/content/docs/dns/manage-dns-records/troubleshooting/records-with-same-name.mdx'] |
| `src/content/partials/dns/dns-errors-ts-action.mdx` | ['src/content/docs/dns/troubleshooting/dns-probe-finished-nxdomain.mdx', 'src/content/docs/dns/troubleshooting/dns-probe-possible.mdx'] |
| `src/content/partials/dns/dns-errors-ts-intro.mdx` | ['src/content/docs/dns/troubleshooting/dns-probe-finished-nxdomain.mdx', 'src/content/docs/dns/troubleshooting/dns-probe-possible.mdx'] |
| `src/content/partials/dns/dns-record-steps.mdx` | ['src/content/docs/dns/manage-dns-records/how-to/create-subdomain.mdx', 'src/content/docs/dns/manage-dns-records/how-to/create-zone-apex.mdx'] |
| `src/content/partials/rules/configuration-rule-promotion.mdx` | ['src/content/docs/ssl/edge-certificates/additional-options/automatic-https-rewrites.mdx', 'src/content/docs/ssl/origin-configuration/ssl-modes/index.mdx'] |
| `src/content/partials/ssl/change-encryption-mode-api.mdx` | ['src/content/docs/ssl/origin-configuration/ssl-modes/flexible.mdx', 'src/content/docs/ssl/origin-configuration/ssl-modes/full-strict.mdx', 'src/content/docs/ssl/origin-configuration/ssl-modes/full.mdx', 'src/content/docs/ssl/origin-configuration/ssl-modes/index.mdx', 'src/content/docs/ssl/origin-configuration/ssl-modes/off.mdx', 'src/content/docs/ssl/origin-configuration/ssl-modes/ssl-only-origin-pull.mdx'] |
| `src/content/partials/ssl/change-encryption-mode-dash.mdx` | ['src/content/docs/ssl/origin-configuration/ssl-modes/flexible.mdx', 'src/content/docs/ssl/origin-configuration/ssl-modes/full-strict.mdx', 'src/content/docs/ssl/origin-configuration/ssl-modes/full.mdx', 'src/content/docs/ssl/origin-configuration/ssl-modes/index.mdx', 'src/content/docs/ssl/origin-configuration/ssl-modes/off.mdx', 'src/content/docs/ssl/origin-configuration/ssl-modes/ssl-only-origin-pull.mdx'] |
| `src/content/partials/ssl/origin-ca-pause-error.mdx` | ['src/content/docs/ssl/origin-configuration/origin-ca/index.mdx', 'src/content/docs/ssl/origin-configuration/origin-ca/troubleshooting.mdx'] |
| `src/content/partials/ssl/ssl-mode-errors.mdx` | ['src/content/docs/ssl/origin-configuration/ssl-modes/flexible.mdx', 'src/content/docs/ssl/origin-configuration/ssl-modes/full-strict.mdx', 'src/content/docs/ssl/origin-configuration/ssl-modes/full.mdx', 'src/content/docs/ssl/origin-configuration/ssl-modes/ssl-only-origin-pull.mdx'] |
| `src/content/partials/ssl/ssl-mode-no-aop.mdx` | ['src/content/docs/ssl/origin-configuration/ssl-modes/flexible.mdx', 'src/content/docs/ssl/origin-configuration/ssl-modes/off.mdx'] |
| `src/content/partials/ssl/test-tls-version.mdx` | ['src/content/docs/ssl/edge-certificates/additional-options/cipher-suites/troubleshooting.mdx', 'src/content/docs/ssl/edge-certificates/additional-options/minimum-tls.mdx'] |
| `src/content/partials/ssl/tls-1.3-cipher-limitations.mdx` | ['src/content/docs/ssl/edge-certificates/additional-options/cipher-suites/troubleshooting.mdx', 'src/content/docs/ssl/edge-certificates/additional-options/tls-13.mdx'] |
| `src/content/partials/waf/analytics-dataset-limits.mdx` | ['src/content/docs/waf/analytics/security-analytics.mdx', 'src/content/docs/waf/analytics/security-events.mdx'] |

### Supporting MDX profile

Each supporting file is counted once in the following profile, independent of how many files reference it.

The supporting files include 4 distinct error-code strings, 5 distinct command names, and 3 configuration example matches.

| Structure in partials | Files containing it | Occurrences |
| --- | --- | --- |
| Code blocks | 5 | 18 |
| Component types | 16 | 29 |
| Heading jumps | 2 | 2 |
| Headings | 4 | 22 |
| Links | 52 | 177 |
| Tables | 8 | 9 |
| Warnings | 4 | 4 |

### Manual review inventory

| Review signal | Occurrences | Affected MDX files |
| --- | --- | --- |
| Render params requires review | 10 | 8 |
| dynamic MDX expression requires review | 43 | 17 |
| external link | 332 | 107 |
| image or media reference | 28 | 14 |
| partial params require review | 6 | 6 |
| pinned Render slug alias | 2 | 2 |

The table shows the first 40 locations. The full inventory is in [summary.json](summary.json) and [documents.jsonl](documents.jsonl).

| Source | Review example |
| --- | --- |
| `src/content/docs/cache/concepts/cache-control.mdx` | line 18: external link |
| `src/content/docs/cache/concepts/cache-control.mdx` | line 38: external link |
| `src/content/docs/cache/concepts/cache-control.mdx` | line 75: external link |
| `src/content/docs/cache/concepts/cache-control.mdx` | line 79: external link |
| `src/content/docs/cache/concepts/cache-control.mdx` | line 114: external link |
| `src/content/docs/cache/concepts/cache-control.mdx` | line 133: external link |
| `src/content/docs/cache/concepts/cache-control.mdx` | line 224: external link |
| `src/content/docs/cache/concepts/cache-responses.mdx` | line 13: external link |
| `src/content/docs/cache/concepts/default-cache-behavior.mdx` | line 43: external link |
| `src/content/docs/cache/concepts/default-cache-behavior.mdx` | line 65: Render params requires review |
| `src/content/docs/cache/concepts/revalidation.mdx` | line 26: external link |
| `src/content/docs/cache/concepts/revalidation.mdx` | line 27: external link |
| `src/content/docs/cache/concepts/revalidation.mdx` | line 28: external link |
| `src/content/docs/cache/concepts/revalidation.mdx` | line 40: external link |
| `src/content/docs/cache/concepts/revalidation.mdx` | line 57: external link |
| `src/content/docs/cache/how-to/cache-keys.mdx` | line 119: external link |
| `src/content/docs/cache/how-to/cache-response-rules/settings.mdx` | line 113: external link |
| `src/content/docs/cache/how-to/cache-rules/settings.mdx` | line 469: external link |
| `src/content/docs/cache/how-to/purge-cache/purge-by-single-file.mdx` | line 82: external link |
| `src/content/docs/cache/how-to/purge-cache/purge-cache-key.mdx` | line 27: dynamic MDX expression requires review |
| `src/content/docs/cache/how-to/purge-cache/purge-cache-key.mdx` | line 33: external link |
| `src/content/docs/cache/how-to/purge-cache/purge-cache-key.mdx` | line 46: dynamic MDX expression requires review |
| `src/content/docs/cache/how-to/purge-cache/purge-cache-key.mdx` | line 52: external link |
| `src/content/docs/cache/how-to/purge-cache/purge-cache-key.mdx` | line 65: dynamic MDX expression requires review |
| `src/content/docs/cache/how-to/purge-cache/purge-cache-key.mdx` | line 71: external link |
| `src/content/docs/cache/how-to/tiered-cache.mdx` | line 95: image or media reference |
| `src/content/docs/cache/how-to/tiered-cache.mdx` | line 101: dynamic MDX expression requires review |
| `src/content/docs/cache/how-to/tiered-cache.mdx` | line 114: dynamic MDX expression requires review |
| `src/content/docs/cache/how-to/tiered-cache.mdx` | line 128: dynamic MDX expression requires review |
| `src/content/docs/cache/how-to/tiered-cache.mdx` | line 159: dynamic MDX expression requires review |
| `src/content/docs/cache/how-to/tiered-cache.mdx` | line 166: dynamic MDX expression requires review |
| `src/content/docs/cloudflare-challenges/concepts/clearance.mdx` | line 91: external link |
| `src/content/docs/cloudflare-one/networks/connectors/cloudflare-tunnel/troubleshoot-tunnels/common-errors.mdx` | line 28: Render params requires review |
| `src/content/docs/dns/cname-flattening/set-up-cname-flattening.mdx` | line 57: external link |
| `src/content/docs/dns/cname-flattening/set-up-cname-flattening.mdx` | line 58: external link |
| `src/content/docs/dns/dnssec/dnssec-active-migration.mdx` | line 24: external link |
| `src/content/docs/dns/dnssec/dnssec-active-migration.mdx` | line 43: external link |
| `src/content/docs/dns/dnssec/dnssec-active-migration.mdx` | line 45: dynamic MDX expression requires review |
| `src/content/docs/dns/dnssec/dnssec-active-migration.mdx` | line 53: external link |
| `src/content/docs/dns/dnssec/dnssec-active-migration.mdx` | line 55: dynamic MDX expression requires review |

## Duplicate and overlap screening

Raw SHA-256 exact groups: **0**. Near-duplicate screening compared 11,476 pairs across 152 eligible articles. It used Jaccard similarity of 3-word shingles over case-folded body prose, with at least 30 words per article and a match threshold of 0.30. Near candidates: **1**.

| Exact group digest | Article paths |
| --- | --- |
| — | — |

Pairs at or above the threshold are shown for review.

| Left article | Right article | Similarity |
| --- | --- | --- |
| `src/content/docs/dns/troubleshooting/dns-probe-finished-nxdomain.mdx` | `src/content/docs/dns/troubleshooting/dns-probe-possible.mdx` | 0.404 |

## Prioritized preprocessing recommendations

1. **Resolve inline evidence before publishing derived text.** The snapshot records 111 literal references, used by 48 primary articles, with 0 unresolved paths. Resolve approved text partials transitively and preserve their origin files and line ranges. Inspect generated, dynamic, and asset-related review items for evidence that needs a documented representation or exclusion.
2. **Preserve semantic blocks and technical literals.** Base extraction fixtures on 175 code blocks, 1,074 headings, 97 tables, 42 warnings. Verify heading order, intact fenced code, and table semantics against the source. Check exact spelling against 46 distinct error-code strings and 12 distinct command names in the inventory.
3. **Validate metadata and carry source identity through parsing.** Missing fields: metadata.description (1). Preserve the pinned source path, commit, digest, and canonical URL alongside extracted text. Record whether a field came from upstream or an explicit rule. Check source-to-output line mapping when normalizing text. The primary sources contain 0 BOMs, 0 replacement characters, and 0 control characters outside standard line and tab controls.
4. **Tune block packing on the size tail.** The primary article median estimate is 967.5 tokens and p95 is 3,827.7. Inspect the largest articles and any IQR flags before choosing chunk limits. Pack within headings, review oversized atomic blocks, and measure actual tokenizer lengths when a tokenizer is selected.
5. **Review potential overlap before deduplicating.** The profile found 0 exact groups and 1 near pairs at the configured text threshold. Retain distinct troubleshooting decisions and their provenance, even where pages use similar terminology.
6. **Use the expanded corpus to test coverage.** The smallest category count is 15 (General diagnostics). Use the recorded coverage signals and approved expansion plan to guide selection and verify coverage with scenario-level evidence.
