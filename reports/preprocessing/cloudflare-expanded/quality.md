# Cloudflare expanded preprocessing quality review

Snapshot `cloudflare-expanded` uses Cloudflare commit `be75601da344ef0b015d0c3b6d31b97b26f684cd`. The source documentation license is `CC-BY-4.0`. Prepared material carries Cloudflare and contributors attribution. [Pinned license notice](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/README.md#license-and-legal-notices)

The preservation ledger accounts for 152 primary articles. It records 152 retained articles, 12 of 12 size outliers retained, and 79 recorded issues.
These figures come from automated preprocessing checks and serve as the input for project review.

## Before and after

Before counts use original byte sizes and parse primary article bodies. After counts describe prepared Markdown, including the contribution of resolved partials. Normalization can remove authoring markup and add text from pinned partials. Structural counts help focus review. Per-article preservation checks verify protected content and provenance.

| Measure | Before | After | Change |
| --- | --- | --- | --- |
| UTF-8 bytes | 862,404 | 887,171 | +24,767 |
| Physical lines | 13,837 | 14,946 | +1,109 |
| Headings | 1,074 | 1,096 | +22 |
| Markdown code blocks | 180 | 222 | +42 |
| Tables | 111 | 124 | +13 |
| Warnings and callouts | 42 | 46 | +4 |
| Links | 1,863 | 2,161 | +298 |
| List items | 1,716 | 1,885 | +169 |

| Category | Reviewed | Retained | Before bytes | After bytes | Issues |
| --- | --- | --- | --- | --- | --- |
| CDN and caching | 20 | 20 | 152,684 | 152,488 | 13 |
| DNS | 35 | 35 | 177,250 | 188,247 | 19 |
| General diagnostics | 15 | 15 | 108,289 | 103,877 | 10 |
| HTTP and origin | 30 | 30 | 115,477 | 132,466 | 5 |
| Security and WAF | 20 | 20 | 145,236 | 144,292 | 16 |
| SSL/TLS | 32 | 32 | 163,468 | 165,801 | 16 |

The frozen EDA baseline records 152 primary articles and 862,404 raw bytes. EDA structural counts use lexical profiling. The preservation ledger uses the preprocessing checks.

Titles and citation metadata are required for every prepared article. The following optional fields remain absent where the source omits them.

| Optional field | Missing in prepared articles |
| --- | --- |
| description | 1 |
| content_type | 0 |

## Preservation and transformations

| Check | Articles passing | Articles reviewed |
| --- | --- | --- |
| Protected code preserved | 152 | 152 |
| Markdown structure preserved | 152 | 152 |
| Source map verified | 152 | 152 |

Conservative normalization preserves technical literals and Markdown structures. The ledger records transformations for each source so reviewers can inspect the relevant original lines and prepared output.

| Transformation | Emitted lines |
| --- | --- |
| api_request | 236 |
| dashboard_link | 64 |
| indented_partial | 15 |
| omit_navigation | 3 |
| preserve_glossary_text | 31 |
| preserve_image_description | 28 |
| preserve_line_break | 19 |
| preserve_rule_id | 3 |
| preserve_strong_emphasis | 2 |
| preserve_type | 14 |
| preserve_video_title | 3 |
| remove_fragment_anchor | 2 |
| remove_import | 113 |
| render_context | 3 |
| render_inline_parameter | 13 |
| render_parameter | 16 |
| unwrap_presentation | 531 |

### Size outliers

| Primary source | Before bytes | After bytes | Retained |
| --- | --- | --- | --- |
| `src/content/docs/cache/concepts/cache-control.mdx` | 21,416 | 20,911 | Yes |
| `src/content/docs/cache/how-to/cache-rules/settings.mdx` | 25,879 | 25,353 | Yes |
| `src/content/docs/cache/troubleshooting/investigating-uncached-responses.mdx` | 14,272 | 14,012 | Yes |
| `src/content/docs/dns/manage-dns-records/reference/dns-record-types.mdx` | 20,544 | 24,393 | Yes |
| `src/content/docs/dns/zone-setups/troubleshooting/pending-nameservers.mdx` | 13,808 | 13,513 | Yes |
| `src/content/docs/fundamentals/reference/http-headers.mdx` | 14,133 | 14,055 | Yes |
| `src/content/docs/speed/troubleshooting/slow-website.mdx` | 21,555 | 20,923 | Yes |
| `src/content/docs/ssl/edge-certificates/changing-dcv-method/troubleshooting.mdx` | 16,482 | 16,894 | Yes |
| `src/content/docs/support/troubleshooting/general-troubleshooting/gathering-information-for-troubleshooting-sites.mdx` | 26,177 | 25,480 | Yes |
| `src/content/docs/waf/analytics/security-analytics.mdx` | 14,369 | 14,698 | Yes |
| `src/content/docs/waf/rate-limiting-rules/best-practices.mdx` | 38,480 | 39,081 | Yes |
| `src/content/docs/waf/rate-limiting-rules/parameters.mdx` | 23,536 | 22,933 | Yes |

### Duplicate dispositions

Raw and prepared duplicate checks retain their distinct provenance. Review candidate groups before merging any evidence. The structured quality file carries the measured duplicate results.

## Dependencies and unresolved content

The dependency ledger records 112 references to 71 pinned partials across 48 primary articles. Maximum reference depth is 3.

The unresolved-content ledger records 79 occurrences across 39 primary articles.

| Unresolved kind | Occurrences |
| --- | --- |
| APIRequest | 21 |
| DirectoryListing | 3 |
| Stream | 3 |
| html_table | 4 |
| image | 28 |
| markdown_table | 20 |

| Disposition | Occurrences |
| --- | --- |
| excluded | 55 |
| retained | 24 |

| Evidence impact | Occurrences |
| --- | --- |
| decorative | 4 |
| supplementary | 28 |
| support_critical | 23 |

Review flagged content according to its recorded disposition. Resolve any support-critical omission before allowing its affected material into a later evidence release. Verify citation support against the original text and any contributing partials.

## Review files

- [Structured quality checks and duplicate results](quality.json)
- [Per-article content preservation](content-preservation.jsonl)
- [Pinned dependency edges and source locations](dependencies.json)
- [Unresolved-content dispositions and locations](unresolved-content.json)
