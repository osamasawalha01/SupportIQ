# Cloudflare pilot exploratory data analysis

Snapshot `cloudflare-pilot` at commit `be75601da344ef0b015d0c3b6d31b97b26f684cd`. Raw SHA-256 verification: **passed**.
This report and its figures summarize Cloudflare Developer Documentation by Cloudflare and contributors under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). [Pinned source and notices](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/README.md#license-and-legal-notices).

## Snapshot reconciliation

| Source role | Files | Bytes |
| --- | --- | --- |
| Primary articles | 33 | 202,925 |
| Supporting MDX partials | 18 | 8,205 |
| License and attribution files | 3 | 21,552 |
| Total | 54 | 232,682 |

## Corpus coverage and size

Article counts and length distributions describe primary sources. Byte counts use the original files. Character counts use decoded Unicode, including a BOM when present. Lines are physical source lines. Words are Unicode `\w+` matches. Word counts and token estimates include MDX markup and metadata.

![Article count and source size per acquisition category](category-volume.png)

| Category | Articles | Bytes | Words | Estimated tokens |
| --- | --- | --- | --- | --- |
| CDN and caching | 1 | 14,272 | 2,168 | 3,550 |
| DNS | 10 | 59,593 | 8,742 | 14,888 |
| General diagnostics | 1 | 26,177 | 3,986 | 6,542 |
| HTTP and origin | 10 | 31,003 | 4,553 | 7,749 |
| Security and WAF | 1 | 11,676 | 1,716 | 2,919 |
| SSL/TLS | 10 | 60,204 | 8,631 | 15,044 |

![Histograms of primary article sizes and token estimates](document-sizes.png)

| Metric | n | Min | Q1 | Median | Mean | Q3 | P95 | Max | Std dev | Total |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Bytes | 33 | 1,637 | 2,441 | 4,937 | 6,149.24 | 6,680 | 15,156 | 26,177 | 5,286.22 | 202,925 |
| Characters | 33 | 1,625 | 2,441 | 4,937 | 6,143.15 | 6,678 | 15,106.4 | 26,167 | 5,280.21 | 202,724 |
| Words | 33 | 225 | 360 | 683 | 902.91 | 973 | 2,248.8 | 3,986 | 786.27 | 29,796 |
| Lines | 33 | 30 | 42 | 70 | 107.79 | 134 | 240.4 | 582 | 105.21 | 3,557 |
| Estimated tokens | 33 | 407 | 611 | 1,235 | 1,536.12 | 1,670 | 3,776.8 | 6,542 | 1,320.03 | 50,692 |

Estimated tokens round up at 4.0 characters per token. Confirm actual token lengths once a tokenizer is selected. Standard deviations are sample estimates. Quartile fences flag candidates for review using 1.5× the interquartile range.

### Size outliers

| Metric | Lower fence | Upper fence | Article | Value |
| --- | --- | --- | --- | --- |
| Bytes | -3,917.5 | 13,038.5 | `src/content/docs/cache/troubleshooting/investigating-uncached-responses.mdx` | 14,272 |
| Bytes | -3,917.5 | 13,038.5 | `src/content/docs/dns/zone-setups/troubleshooting/pending-nameservers.mdx` | 13,808 |
| Bytes | -3,917.5 | 13,038.5 | `src/content/docs/ssl/edge-certificates/changing-dcv-method/troubleshooting.mdx` | 16,482 |
| Bytes | -3,917.5 | 13,038.5 | `src/content/docs/support/troubleshooting/general-troubleshooting/gathering-information-for-troubleshooting-sites.mdx` | 26,177 |
| Characters | -3,914.5 | 13,033.5 | `src/content/docs/cache/troubleshooting/investigating-uncached-responses.mdx` | 14,200 |
| Characters | -3,914.5 | 13,033.5 | `src/content/docs/dns/zone-setups/troubleshooting/pending-nameservers.mdx` | 13,796 |
| Characters | -3,914.5 | 13,033.5 | `src/content/docs/ssl/edge-certificates/changing-dcv-method/troubleshooting.mdx` | 16,466 |
| Characters | -3,914.5 | 13,033.5 | `src/content/docs/support/troubleshooting/general-troubleshooting/gathering-information-for-troubleshooting-sites.mdx` | 26,167 |
| Words | -559.5 | 1,892.5 | `src/content/docs/cache/troubleshooting/investigating-uncached-responses.mdx` | 2,168 |
| Words | -559.5 | 1,892.5 | `src/content/docs/ssl/edge-certificates/changing-dcv-method/troubleshooting.mdx` | 2,370 |
| Words | -559.5 | 1,892.5 | `src/content/docs/support/troubleshooting/general-troubleshooting/gathering-information-for-troubleshooting-sites.mdx` | 3,986 |
| Lines | -96 | 272 | `src/content/docs/support/troubleshooting/general-troubleshooting/gathering-information-for-troubleshooting-sites.mdx` | 582 |
| Estimated tokens | -977.5 | 3,258.5 | `src/content/docs/cache/troubleshooting/investigating-uncached-responses.mdx` | 3,550 |
| Estimated tokens | -977.5 | 3,258.5 | `src/content/docs/dns/zone-setups/troubleshooting/pending-nameservers.mdx` | 3,449 |
| Estimated tokens | -977.5 | 3,258.5 | `src/content/docs/ssl/edge-certificates/changing-dcv-method/troubleshooting.mdx` | 4,117 |
| Estimated tokens | -977.5 | 3,258.5 | `src/content/docs/support/troubleshooting/general-troubleshooting/gathering-information-for-troubleshooting-sites.mdx` | 6,542 |

### Coverage signals

These lexical signals identify places to inspect for technical evidence. Verify candidate support by reading the relevant source sections.

| Signal | Documents | Nonzero category counts |
| --- | --- | --- |
| Cache purge | 2 | CDN and caching (1), DNS (1) |
| Cdn cache status | 3 | CDN and caching (1), General diagnostics (1), HTTP and origin (1) |
| Client mtls | 0 | — |
| Diagnostic evidence | 5 | General diagnostics (1), HTTP and origin (4) |
| Dns delegation | 7 | DNS (5), SSL/TLS (2) |
| Dns ttl or resolution cache | 6 | CDN and caching (1), DNS (5) |
| Dnssec validation | 5 | DNS (4), SSL/TLS (1) |
| Origin connectivity | 7 | SSL/TLS (1), General diagnostics (1), HTTP and origin (5) |
| Origin tls validation | 5 | SSL/TLS (3), General diagnostics (1), HTTP and origin (1) |
| Rate limiting | 3 | SSL/TLS (1), HTTP and origin (1), Security and WAF (1) |
| Secondary dns transfers | 1 | DNS (1) |
| Waf block or challenge | 6 | DNS (1), SSL/TLS (1), HTTP and origin (3), Security and WAF (1) |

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
| `metadata.description` | 0 | — |
| `metadata.pcx_content_type` | 0 | — |

| Encoding or newline signal | Count |
| --- | --- |
| LF | 33 |
| Files with a UTF-8 BOM | 0 |
| Replacement character occurrences | 0 |
| Control character occurrences | 0 |

## MDX structure and technical literals

The primary article inventory uses lexical matches on inert MDX. Features can overlap, such as a command inside a fenced code block. Inspect examples before using the counts to define parser behavior.
Error codes can come from titles or the source body. Component totals sum distinct names per file, including imported names. Configuration examples count only recognized fenced language tags.

![Observed MDX features by files containing them and total occurrences](mdx-structure.png)

| Structure | Files containing it | Occurrences |
| --- | --- | --- |
| Code blocks | 11 | 61 |
| Component types | 16 | 36 |
| Heading jumps | 1 | 1 |
| Headings | 33 | 249 |
| Links | 32 | 517 |
| Tables | 6 | 10 |
| Unclosed fences | 0 | 0 |
| Warnings | 7 | 11 |

Configuration example matches: **0**. The table shows up to 12 of the most frequent distinct strings in each group. Inspect individual occurrences before treating them as actionable instructions.

| Signal | Literal | Occurrences |
| --- | --- | --- |
| Error code | `502` | 11 |
| Error code | `SERVFAIL` | 8 |
| Error code | `ERR_SSL_VERSION_OR_CIPHER_MISMATCH` | 7 |
| Error code | `500` | 6 |
| Error code | `524` | 6 |
| Error code | `526` | 5 |
| Error code | `522` | 4 |
| Error code | `NXDOMAIN` | 4 |
| Error code | `SSL_ERROR_NO_CYPHER_OVERLAP` | 4 |
| Error code | `520` | 3 |
| Error code | `521` | 3 |
| Error code | `525` | 3 |
| Command | `dig` | 42 |
| Command | `curl` | 30 |
| Command | `mtr` | 24 |
| Command | `traceroute` | 24 |
| Command | `host` | 6 |
| Command | `nslookup` | 6 |
| Command | `ping` | 4 |
| Command | `cloudflared` | 2 |
| Command | `tracert` | 2 |
| Command | `Resolve-DnsName` | 1 |

## Partial dependencies and review items

The static inventory records 18 literal references to 18 distinct partials. 9 primary articles use partials. Unresolved literal paths: 0.

| Shared partial | Primary articles |
| --- | --- |
| — | — |

### Supporting MDX profile

Each supporting file is counted once in the following profile, independent of how many files reference it.

The supporting files include 1 distinct error-code strings, 1 distinct command names, and 0 configuration example matches.

| Structure in partials | Files containing it | Occurrences |
| --- | --- | --- |
| Code blocks | 1 | 1 |
| Component types | 3 | 3 |
| Links | 10 | 19 |
| Tables | 3 | 4 |

### Manual review inventory

| Review signal | Occurrences | Affected MDX files |
| --- | --- | --- |
| dynamic MDX expression requires review | 2 | 2 |
| external link | 90 | 29 |
| image or media reference | 17 | 7 |

| Source | Review example |
| --- | --- |
| `src/content/docs/dns/dnssec/troubleshooting.mdx` | line 119: external link |
| `src/content/docs/dns/dnssec/troubleshooting.mdx` | line 128: image or media reference |
| `src/content/docs/dns/dnssec/troubleshooting.mdx` | line 208: external link |
| `src/content/docs/dns/dnssec/troubleshooting.mdx` | line 222: dynamic MDX expression requires review |
| `src/content/docs/dns/manage-dns-records/reference/ttl.mdx` | line 16: external link |
| `src/content/docs/dns/manage-dns-records/troubleshooting/cname-domain-verification.mdx` | line 27: external link |
| `src/content/docs/dns/manage-dns-records/troubleshooting/cname-domain-verification.mdx` | line 29: external link |
| `src/content/docs/dns/manage-dns-records/troubleshooting/records-with-same-name.mdx` | line 30: external link |
| `src/content/docs/dns/manage-dns-records/troubleshooting/stale-response.mdx` | line 30: external link |
| `src/content/docs/dns/proxy-status/index.mdx` | line 32: external link |
| `src/content/docs/dns/proxy-status/index.mdx` | line 126: external link |
| `src/content/docs/dns/proxy-status/index.mdx` | line 154: external link |
| `src/content/docs/dns/troubleshooting/dns-issues.mdx` | line 70: external link |
| `src/content/docs/dns/troubleshooting/dns-issues.mdx` | line 96: external link |
| `src/content/docs/dns/troubleshooting/dns-issues.mdx` | line 97: external link |
| `src/content/docs/dns/troubleshooting/dns-issues.mdx` | line 98: external link |
| `src/content/docs/dns/troubleshooting/dns-issues.mdx` | line 99: external link |
| `src/content/docs/dns/zone-setups/troubleshooting/cannot-add-domain.mdx` | line 41: external link |
| `src/content/docs/dns/zone-setups/troubleshooting/cannot-add-domain.mdx` | line 47: external link |
| `src/content/docs/dns/zone-setups/troubleshooting/cannot-add-domain.mdx` | line 62: external link |
| `src/content/docs/dns/zone-setups/troubleshooting/cannot-add-domain.mdx` | line 110: external link |
| `src/content/docs/dns/zone-setups/troubleshooting/cannot-add-domain.mdx` | line 114: external link |
| `src/content/docs/dns/zone-setups/troubleshooting/pending-nameservers.mdx` | line 80: external link |
| `src/content/docs/dns/zone-setups/troubleshooting/pending-nameservers.mdx` | line 88: external link |
| `src/content/docs/dns/zone-setups/troubleshooting/pending-nameservers.mdx` | line 89: external link |
| `src/content/docs/ssl/edge-certificates/additional-options/http-strict-transport-security.mdx` | line 26: external link |
| `src/content/docs/ssl/edge-certificates/additional-options/http-strict-transport-security.mdx` | line 167: external link |
| `src/content/docs/ssl/edge-certificates/changing-dcv-method/troubleshooting.mdx` | line 78: external link |
| `src/content/docs/ssl/edge-certificates/changing-dcv-method/troubleshooting.mdx` | line 140: external link |
| `src/content/docs/ssl/edge-certificates/changing-dcv-method/troubleshooting.mdx` | line 141: external link |
| `src/content/docs/ssl/edge-certificates/changing-dcv-method/troubleshooting.mdx` | line 158: external link |
| `src/content/docs/ssl/edge-certificates/changing-dcv-method/troubleshooting.mdx` | line 160: external link |
| `src/content/docs/ssl/edge-certificates/changing-dcv-method/troubleshooting.mdx` | line 166: external link |
| `src/content/docs/ssl/edge-certificates/changing-dcv-method/troubleshooting.mdx` | line 188: external link |
| `src/content/docs/ssl/origin-configuration/origin-ca/troubleshooting.mdx` | line 27: external link |
| `src/content/docs/ssl/origin-configuration/ssl-modes/index.mdx` | line 66: dynamic MDX expression requires review |
| `src/content/docs/ssl/troubleshooting/mixed-content-errors.mdx` | line 40: image or media reference |
| `src/content/docs/ssl/troubleshooting/mixed-content-errors.mdx` | line 44: image or media reference |
| `src/content/docs/ssl/troubleshooting/mixed-content-errors.mdx` | line 46: external link |
| `src/content/docs/ssl/troubleshooting/mixed-content-errors.mdx` | line 62: external link |
| `src/content/docs/ssl/troubleshooting/mixed-content-errors.mdx` | line 68: external link |
| `src/content/docs/ssl/troubleshooting/mixed-content-errors.mdx` | line 69: external link |
| `src/content/docs/ssl/troubleshooting/mixed-content-errors.mdx` | line 70: external link |
| `src/content/docs/ssl/troubleshooting/too-many-redirects.mdx` | line 179: external link |
| `src/content/docs/ssl/troubleshooting/version-cipher-mismatch.mdx` | line 17: external link |
| `src/content/docs/ssl/troubleshooting/version-cipher-mismatch.mdx` | line 56: external link |
| `src/content/docs/ssl/troubleshooting/version-cipher-mismatch.mdx` | line 58: external link |
| `src/content/docs/ssl/troubleshooting/version-cipher-mismatch.mdx` | line 80: image or media reference |
| `src/content/docs/support/troubleshooting/general-troubleshooting/gathering-information-for-troubleshooting-sites.mdx` | line 61: external link |
| `src/content/docs/support/troubleshooting/general-troubleshooting/gathering-information-for-troubleshooting-sites.mdx` | line 74: image or media reference |
| `src/content/docs/support/troubleshooting/general-troubleshooting/gathering-information-for-troubleshooting-sites.mdx` | line 80: image or media reference |
| `src/content/docs/support/troubleshooting/general-troubleshooting/gathering-information-for-troubleshooting-sites.mdx` | line 84: image or media reference |
| `src/content/docs/support/troubleshooting/general-troubleshooting/gathering-information-for-troubleshooting-sites.mdx` | line 130: image or media reference |
| `src/content/docs/support/troubleshooting/general-troubleshooting/gathering-information-for-troubleshooting-sites.mdx` | line 140: image or media reference |
| `src/content/docs/support/troubleshooting/general-troubleshooting/gathering-information-for-troubleshooting-sites.mdx` | line 144: image or media reference |
| `src/content/docs/support/troubleshooting/general-troubleshooting/gathering-information-for-troubleshooting-sites.mdx` | line 146: external link |
| `src/content/docs/support/troubleshooting/general-troubleshooting/gathering-information-for-troubleshooting-sites.mdx` | line 152: external link |
| `src/content/docs/support/troubleshooting/general-troubleshooting/gathering-information-for-troubleshooting-sites.mdx` | line 160: external link |
| `src/content/docs/support/troubleshooting/general-troubleshooting/gathering-information-for-troubleshooting-sites.mdx` | line 170: image or media reference |
| `src/content/docs/support/troubleshooting/general-troubleshooting/gathering-information-for-troubleshooting-sites.mdx` | line 202: external link |
| `src/content/docs/support/troubleshooting/general-troubleshooting/gathering-information-for-troubleshooting-sites.mdx` | line 233: external link |
| `src/content/docs/support/troubleshooting/general-troubleshooting/gathering-information-for-troubleshooting-sites.mdx` | line 234: external link |
| `src/content/docs/support/troubleshooting/general-troubleshooting/gathering-information-for-troubleshooting-sites.mdx` | line 246: external link |
| `src/content/docs/support/troubleshooting/general-troubleshooting/gathering-information-for-troubleshooting-sites.mdx` | line 271: external link |
| `src/content/docs/support/troubleshooting/general-troubleshooting/gathering-information-for-troubleshooting-sites.mdx` | line 294: external link |
| `src/content/docs/support/troubleshooting/general-troubleshooting/gathering-information-for-troubleshooting-sites.mdx` | line 316: external link |
| `src/content/docs/support/troubleshooting/general-troubleshooting/gathering-information-for-troubleshooting-sites.mdx` | line 364: external link |
| `src/content/docs/support/troubleshooting/general-troubleshooting/gathering-information-for-troubleshooting-sites.mdx` | line 505: external link |
| `src/content/docs/support/troubleshooting/general-troubleshooting/gathering-information-for-troubleshooting-sites.mdx` | line 513: external link |
| `src/content/docs/support/troubleshooting/general-troubleshooting/gathering-information-for-troubleshooting-sites.mdx` | line 514: external link |
| `src/content/docs/support/troubleshooting/general-troubleshooting/gathering-information-for-troubleshooting-sites.mdx` | line 539: external link |
| `src/content/docs/support/troubleshooting/general-troubleshooting/gathering-information-for-troubleshooting-sites.mdx` | line 559: external link |
| `src/content/docs/support/troubleshooting/general-troubleshooting/gathering-information-for-troubleshooting-sites.mdx` | line 562: external link |
| `src/content/docs/support/troubleshooting/general-troubleshooting/gathering-information-for-troubleshooting-sites.mdx` | line 581: external link |
| `src/content/docs/support/troubleshooting/general-troubleshooting/gathering-information-for-troubleshooting-sites.mdx` | line 582: external link |
| `src/content/docs/support/troubleshooting/http-status-codes/4xx-client-error/error-403.mdx` | line 13: external link |
| `src/content/docs/support/troubleshooting/http-status-codes/4xx-client-error/error-403.mdx` | line 21: external link |
| `src/content/docs/support/troubleshooting/http-status-codes/4xx-client-error/error-403.mdx` | line 39: external link |
| `src/content/docs/support/troubleshooting/http-status-codes/4xx-client-error/error-429.mdx` | line 16: external link |
| `src/content/docs/support/troubleshooting/http-status-codes/4xx-client-error/error-429.mdx` | line 34: external link |
| `src/content/docs/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-502-504.mdx` | line 31: image or media reference |
| `src/content/docs/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-502-504.mdx` | line 43: image or media reference |
| `src/content/docs/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-502-504.mdx` | line 49: external link |
| `src/content/docs/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-520.mdx` | line 19: external link |
| `src/content/docs/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-520.mdx` | line 22: external link |
| `src/content/docs/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-520.mdx` | line 42: external link |
| `src/content/docs/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-521.mdx` | line 12: external link |
| `src/content/docs/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-521.mdx` | line 27: external link |
| `src/content/docs/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-521.mdx` | line 28: external link |
| `src/content/docs/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-521.mdx` | line 31: external link |
| `src/content/docs/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-522.mdx` | line 25: external link |
| `src/content/docs/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-522.mdx` | line 27: external link |
| `src/content/docs/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-522.mdx` | line 39: external link |
| `src/content/docs/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-523.mdx` | line 30: external link |
| `src/content/docs/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-524.mdx` | line 35: external link |
| `src/content/docs/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-524.mdx` | line 49: external link |
| `src/content/docs/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-525.mdx` | line 20: external link |
| `src/content/docs/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-525.mdx` | line 40: external link |
| `src/content/docs/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-526.mdx` | line 34: external link |
| `src/content/docs/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-526.mdx` | line 38: external link |
| `src/content/docs/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-526.mdx` | line 40: image or media reference |
| `src/content/docs/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-526.mdx` | line 51: external link |
| `src/content/docs/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-526.mdx` | line 54: external link |
| `src/content/docs/waf/analytics/security-events.mdx` | line 66: image or media reference |
| `src/content/docs/waf/analytics/security-events.mdx` | line 102: image or media reference |
| `src/content/docs/waf/analytics/security-events.mdx` | line 126: image or media reference |
| `src/content/partials/dns/a-aaaa-definition.mdx` | line 6: external link |
| `src/content/partials/dns/cname-definition.mdx` | line 6: external link |
| `src/content/partials/ssl/error-rate-limiting.mdx` | line 6: external link |

## Duplicate and overlap screening

Raw SHA-256 exact groups: **0**. Near-duplicate screening compared 528 pairs across 33 eligible articles. It used Jaccard similarity of 3-word shingles over case-folded body prose, with at least 30 words per article and a match threshold of 0.30. Near candidates: **0**.

| Exact group digest | Article paths |
| --- | --- |
| — | — |

The closest available comparisons are shown for review.

| Left article | Right article | Similarity |
| --- | --- | --- |
| `src/content/docs/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-522.mdx` | `src/content/docs/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-523.mdx` | 0.142 |

## Prioritized preprocessing recommendations

1. **Resolve inline evidence before publishing derived text.** The snapshot records 18 literal references, used by 9 primary articles, with 0 unresolved paths. Resolve approved text partials transitively and preserve their origin files and line ranges. Inspect generated, dynamic, and asset-related review items for evidence that needs a documented representation or exclusion.
2. **Preserve semantic blocks and technical literals.** Base extraction fixtures on 61 code blocks, 249 headings, 10 tables, 11 warnings. Verify heading order, intact fenced code, and table semantics against the source. Check exact spelling against 26 distinct error-code strings and 10 distinct command names in the inventory.
3. **Validate metadata and carry source identity through parsing.** Missing fields: none among the selected checks. Preserve the pinned source path, commit, digest, and canonical URL alongside extracted text. Record whether a field came from upstream or an explicit rule. Check source-to-output line mapping when normalizing text. The primary sources contain 0 BOMs, 0 replacement characters, and 0 control characters outside standard line and tab controls.
4. **Tune block packing on the size tail.** The primary article median estimate is 1,235 tokens and p95 is 3,776.8. Inspect the largest articles and any IQR flags before choosing chunk limits. Pack within headings, review oversized atomic blocks, and measure actual tokenizer lengths when a tokenizer is selected.
5. **Review potential overlap before deduplicating.** The profile found 0 exact groups and 0 near pairs at the configured text threshold. Retain distinct troubleshooting decisions and their provenance, even where pages use similar terminology.
6. **Use the expanded corpus to test coverage.** The smallest category count is 1 (CDN and caching, General diagnostics, Security and WAF). Use the recorded coverage signals and approved expansion plan to guide selection and verify coverage with scenario-level evidence.
