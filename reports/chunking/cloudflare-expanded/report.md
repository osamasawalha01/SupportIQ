# Expanded chunking quality report

Snapshot `cloudflare-expanded` at `be75601da344ef0b015d0c3b6d31b97b26f684cd` produced 1243 validated chunks from 152 articles.
The non-overlapping cores represent all 886,554 prepared characters in order.

## Size and overlap

The estimate is character count divided by 4, rounded up. Target 512, soft maximum 768, and overlap budget 64 are provisional.
Minimum 3, median 130, p90 362, and maximum 1913 estimated tokens.
7 oversized exceptions and 252 chunks smaller than 64 estimated tokens.
3 chunks reuse whole prose from the preceding core. The largest overlap is 25 estimated tokens.
5 full-text and 5 core exact-duplicate groups. Repeated content retains its source and identifiers.

## Categories

| Primary category | Articles | Chunks |
| --- | ---: | ---: |
| cdn_caching | 20 | 185 |
| dns | 35 | 252 |
| general_diagnostics | 15 | 166 |
| http_origin | 30 | 194 |
| security_waf | 20 | 167 |
| ssl_tls | 32 | 279 |

## Oversized exceptions

| Source | Estimated tokens | Preserved structure |
| --- | ---: | --- |
| `src/content/docs/dns/nameservers/update-nameservers.mdx` | 849 | list |
| `src/content/docs/ssl/edge-certificates/changing-dcv-method/validation-backoff-schedule.mdx` | 1678 | table |
| `src/content/docs/cache/troubleshooting/investigating-uncached-responses.mdx` | 1155 | list |
| `src/content/docs/ssl/edge-certificates/additional-options/cipher-suites/supported-cipher-suites.mdx` | 1242 | table |
| `src/content/docs/waf/rate-limiting-rules/parameters.mdx` | 1913 | table |
| `src/content/docs/cloudflare-one/networks/connectors/cloudflare-tunnel/troubleshoot-tunnels/common-errors.mdx` | 871 | table |
| `src/content/docs/cloudflare-one/networks/connectors/cloudflare-tunnel/troubleshoot-tunnels/common-errors.mdx` | 871 | table |

## Evidence and provenance

116 chunks carry an article-level evidence restriction or unreviewed policy. The source ledger contains 23 restrictions.
Every chunk from a restricted article carries the entire policy, even when the omitted material lies outside the chunk. Consumers must check this policy before treating a chunk as sufficient answer evidence.
Citations use the verified canonical page and retain pinned file paths and inclusive line ranges for audit.

Cloudflare and contributors retain source attribution under CC BY 4.0. [Pinned license notice](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/README.md#license-and-legal-notices)

[Machine-readable checks and exception details](summary.json)
