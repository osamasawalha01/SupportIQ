# Stage 1.7.1 expanded corpus selection

The proposed shortlist contains **152 primary articles**, including all **33 pilot entries** verbatim. Each candidate has one primary category and a rationale in the manifest. The existing Cloudflare revision is sufficient for this shortlist. [Candidate manifest](../data/manifests/cloudflare-expanded.candidates.json) · [Pinned Cloudflare commit](https://github.com/cloudflare/cloudflare-docs/commit/be75601da344ef0b015d0c3b6d31b97b26f684cd)

| Category | Pilot | Added | Proposed | Target | New support coverage |
| --- | ---: | ---: | ---: | ---: | --- |
| DNS | 10 | 25 | 35 | 35 | NXDOMAIN and DNS probes, record precedence, delegation, DNSSEC migration, and zone-transfer failures. |
| SSL/TLS | 10 | 22 | 32 | 30 | Browser protocol errors, CAA and DCV retries, chain bundles, TLS settings, and all five encryption-mode references. |
| HTTP and origin | 10 | 20 | 30 | 30 | Request timeouts, uploads, client disconnects, service unavailability, origin DNS, Tunnel errors, port and Host/SNI rules, and compression. |
| CDN and cache | 1 | 19 | 20 | 20 | Cache headers, freshness and revalidation, rule order, cache keys, scoped purges, login issues, and tiered latency. |
| Security and WAF | 1 | 19 | 20 | 20 | False-positive diagnosis, managed rule and rate-limit behavior, 1010/1015/1020, clearance, and payload evidence. |
| General diagnostics | 1 | 14 | 15 | 15 | Ray ID and origin metrics, sampling, Logpush interpretation, rule tracing, and isolation of incident or ISP effects. |
| **Total** | **33** | **119** | **152** | **150** | |

The two additional TLS entries let the shortlist cover the complete encryption-mode reference set, including Off and Strict (SSL-Only Origin Pull). The mode pages help review the pilot’s missing generated mode list. The pilot’s evidence restrictions still apply until complementary evidence has been acquired and reviewed. [Encryption modes](https://developers.cloudflare.com/ssl/origin-configuration/ssl-modes/) · [Pilot evidence review](STAGE_1_4_CONTENT_REVIEW.md)

## Verification

GitHub’s commit metadata identifies tree `b1a6694832e9d557ae3211bd4c27242995954315`. The untruncated tree confirmed every selected source as a regular MDX blob and supplied its Git blob ID and byte size. The existing `Selection` schema checks canonical routes, path validity, and duplicate blob IDs. Exact HTTPS HEAD checks returned 200 for all 152 canonical pages without following redirects. This checks publication availability. The Git pin identifies the revision to use when acquiring source bytes. [GitHub Git tree API](https://docs.github.com/en/rest/git/trees#get-a-tree)

## Overlap and remaining coverage

- Keep the DNS probe pages distinct from the general DNS and delegation guides. They start from reported browser symptoms, while the broader guides cover authoritative-record and registrar checks.
- Keep HTTP 429, Cloudflare 1015, and WAF rate-limit troubleshooting. They respectively explain HTTP response semantics, a Cloudflare block symptom, and operator-side tuning. Comparable pairs are 502/504 versus compression diagnosis, and generic cache behavior versus cache-key-aware purge.
- Leave out navigation-only indexes, API and Terraform twins of selected dashboard procedures, legacy firewall migration pages, bulk security denial catalogs, and narrowly specialized sequence rules. This leaves gaps in provider-specific DNS migration, web-server-specific visitor IP restoration, advanced Workers diagnostics, and infrastructure beyond the selected Tunnel and third-party load balancer references.
- Before relying on any close pair as independent evidence, compare their instructions after acquisition and identify the distinct decision each page supports. A distinct blob ID rules out byte-exact duplication and leaves semantic overlap for review.

## Licensing and dependencies

The pinned README specifies CC BY 4.0 for documentation and MIT for repository code, with exceptions where noted. Carry Cloudflare and contributor attribution, the pinned source link, license notices, and transformation notices when publishing derived material. Treat images, video, and third-party snippets as separate rights checks. The sampled prefixes contained no license exception markers. Full article and dependency review is still required before approving reuse. [Pinned license notice](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/README.md#license-and-legal-notices) · [CC BY 4.0 conditions](https://creativecommons.org/licenses/by/4.0/legalcode.en#s3)

Short prefixes from 27 proposed additions exposed `APIRequest` on DNSSEC migration, HTTP/2 to origin, and cache API pages. Strict SSL-Only Origin Pull uses `Stream`; managed-rule troubleshooting uses `RuleID`, which needs a preservation review before reuse. Two literal `Render` targets were found in the excerpts and verified in the tree. The manifest carries those candidates alongside the 18 pilot partials. The bounded excerpts leave the full dependency graph, component behavior, and per-file license exceptions open for the next review. [Cloudflare Render component](https://developers.cloudflare.com/style-guide/build-the-page/components/render/)

- `src/content/partials/dns/secondary-dns-override.mdx` serves the secondary DNS setup guide.
- `src/content/partials/bots/flexible-sbfm.mdx` serves the Bot Fight Mode false-positive guide.

This is a selection proposal. Approve the shortlist and resolve additional dependencies and rights before publishing an expanded acquisition snapshot.
