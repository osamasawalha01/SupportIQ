# Cloudflare pilot preprocessing quality review

Snapshot `cloudflare-pilot` uses Cloudflare commit `be75601da344ef0b015d0c3b6d31b97b26f684cd`. The source documentation license is `CC-BY-4.0`. Prepared material carries Cloudflare and contributors attribution. [Pinned license notice](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/README.md#license-and-legal-notices)

The preservation ledger accounts for 33 primary articles. It records 33 retained articles, 4 of 4 size outliers retained, and 22 recorded issues.
These figures come from automated preprocessing checks and serve as the input for project review.

## Before and after

Before counts use original byte sizes and parse primary article bodies. After counts describe prepared Markdown, including the contribution of resolved partials. Normalization can remove authoring markup and add text from pinned partials. Structural counts help focus review. Per-article preservation checks verify protected content and provenance.

| Measure | Before | After | Change |
| --- | --- | --- | --- |
| UTF-8 bytes | 202,925 | 199,771 | -3,154 |
| Physical lines | 3,231 | 3,361 | +130 |
| Headings | 249 | 249 | +0 |
| Markdown code blocks | 61 | 66 | +5 |
| Tables | 12 | 17 | +5 |
| Warnings and callouts | 11 | 11 | +0 |
| Links | 518 | 547 | +29 |
| List items | 481 | 494 | +13 |

| Category | Reviewed | Retained | Before bytes | After bytes | Issues |
| --- | --- | --- | --- | --- | --- |
| CDN and caching | 1 | 1 | 14,272 | 14,012 | 0 |
| DNS | 10 | 10 | 59,593 | 57,241 | 2 |
| General diagnostics | 1 | 1 | 26,177 | 25,480 | 7 |
| HTTP and origin | 10 | 10 | 31,003 | 30,793 | 2 |
| Security and WAF | 1 | 1 | 11,676 | 11,896 | 3 |
| SSL/TLS | 10 | 10 | 60,204 | 60,349 | 8 |

The frozen EDA baseline records 33 primary articles and 202,925 raw bytes. EDA structural counts use lexical profiling. The preservation ledger uses the preprocessing checks.

Titles and citation metadata are required for every prepared article. The following optional fields remain absent where the source omits them.

| Optional field | Missing in prepared articles |
| --- | --- |
| description | 0 |
| content_type | 0 |

## Preservation and transformations

| Check | Articles passing | Articles reviewed |
| --- | --- | --- |
| Protected code preserved | 33 | 33 |
| Markdown structure preserved | 33 | 33 |
| Source map verified | 33 | 33 |

Conservative normalization preserves technical literals and Markdown structures. The ledger records transformations for each source so reviewers can inspect the relevant original lines and prepared output.

| Transformation | Emitted lines |
| --- | --- |
| api_request | 18 |
| dashboard_link | 11 |
| indented_partial | 6 |
| omit_navigation | 1 |
| preserve_glossary_text | 9 |
| preserve_image_description | 17 |
| preserve_line_break | 6 |
| preserve_strong_emphasis | 2 |
| preserve_video_title | 1 |
| remove_import | 19 |
| unwrap_presentation | 56 |

### Size outliers

| Primary source | Before bytes | After bytes | Retained |
| --- | --- | --- | --- |
| `src/content/docs/cache/troubleshooting/investigating-uncached-responses.mdx` | 14,272 | 14,012 | Yes |
| `src/content/docs/dns/zone-setups/troubleshooting/pending-nameservers.mdx` | 13,808 | 13,513 | Yes |
| `src/content/docs/ssl/edge-certificates/changing-dcv-method/troubleshooting.mdx` | 16,482 | 16,894 | Yes |
| `src/content/docs/support/troubleshooting/general-troubleshooting/gathering-information-for-troubleshooting-sites.mdx` | 26,177 | 25,480 | Yes |

### Duplicate dispositions

Raw and prepared duplicate checks retain their distinct provenance. Review candidate groups before merging any evidence. The structured quality file carries the measured duplicate results.

## Dependencies and unresolved content

The dependency ledger records 18 references to 18 pinned partials across 9 primary articles. Maximum reference depth is 1.

The unresolved-content ledger records 22 occurrences across 9 primary articles.

| Unresolved kind | Occurrences |
| --- | --- |
| APIRequest | 2 |
| DirectoryListing | 1 |
| Stream | 1 |
| html_table | 1 |
| image | 17 |

| Disposition | Occurrences |
| --- | --- |
| excluded | 21 |
| retained | 1 |

| Evidence impact | Occurrences |
| --- | --- |
| decorative | 2 |
| supplementary | 15 |
| support_critical | 4 |

Review flagged content according to its recorded disposition. Resolve any support-critical omission before allowing its affected material into a later evidence release. Verify citation support against the original text and any contributing partials.

## Review files

- [Structured quality checks and duplicate results](quality.json)
- [Per-article content preservation](content-preservation.jsonl)
- [Pinned dependency edges and source locations](dependencies.json)
- [Unresolved-content dispositions and locations](unresolved-content.json)
