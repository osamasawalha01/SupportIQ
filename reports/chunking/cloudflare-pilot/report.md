# Pilot chunking quality report

Snapshot `cloudflare-pilot` at `be75601da344ef0b015d0c3b6d31b97b26f684cd` produced 272 validated chunks from 33 articles.
The non-overlapping cores represent all 199,568 prepared characters in order.

## Size and overlap

The estimate is character count divided by 4, rounded up. Target 512, soft maximum 768, and overlap budget 64 are provisional.
Minimum 4, median 141.5, p90 361, and maximum 1155 estimated tokens.
1 oversized exceptions and 48 chunks smaller than 64 estimated tokens.
0 chunks reuse whole prose from the preceding core. The largest overlap is 0 estimated tokens.
0 full-text and 0 core exact-duplicate groups. Repeated content retains its source and identifiers.

## Categories

| Primary category | Articles | Chunks |
| --- | ---: | ---: |
| cdn_caching | 1 | 12 |
| dns | 10 | 73 |
| general_diagnostics | 1 | 38 |
| http_origin | 10 | 44 |
| security_waf | 1 | 20 |
| ssl_tls | 10 | 85 |

## Oversized exceptions

| Source | Estimated tokens | Preserved structure |
| --- | ---: | --- |
| `src/content/docs/cache/troubleshooting/investigating-uncached-responses.mdx` | 1155 | list |

## Evidence and provenance

18 chunks carry an article-level evidence restriction or unreviewed policy. The source ledger contains 4 restrictions.
Every chunk from a restricted article carries the entire policy, even when the omitted material lies outside the chunk. Consumers must check this policy before treating a chunk as sufficient answer evidence.
Citations use the verified canonical page and retain pinned file paths and inclusive line ranges for audit.

Cloudflare and contributors retain source attribution under CC BY 4.0. [Pinned license notice](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/README.md#license-and-legal-notices)

[Machine-readable checks and exception details](summary.json)
