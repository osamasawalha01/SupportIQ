# Stage 1.2 Cloudflare data acquisition proposal

The approved pilot scope is 33 primary articles across six categories. The shortlist keeps 10 each for DNS, SSL/TLS, and HTTP and origin connectivity. It adds one each for CDN and caching, security and WAF, and general diagnostics. DNS Proxy Status, DNS TTL, and SSL/TLS Encryption Modes are included as primary articles. The project owner authorized acquisition at the pinned revision.

## Source and license

The proposed source is Cloudflare’s `cloudflare/cloudflare-docs` repository at commit `be75601da344ef0b015d0c3b6d31b97b26f684cd` from its `production` branch on November 28, 2026. The commit fixes the exact repository revision. Published URLs give readers a usable citation, while the commit and repository path locate the original bytes. [Pinned commit](https://github.com/cloudflare/cloudflare-docs/commit/be75601da344ef0b015d0c3b6d31b97b26f684cd) · [Pinned file tree metadata](https://api.github.com/repos/cloudflare/cloudflare-docs/git/trees/b1a6694832e9d557ae3211bd4c27242995954315?recursive=1)

PowerShell’s `Invoke-RestMethod` read GitHub's commit and tree metadata. All 33 paths resolve to regular files with distinct Git blob IDs in the pinned tree. Their combined size in the tree is 202,925 bytes before dependencies and licenses. Selection rationales use official published documentation. Raw-byte verification, including SHA-256 and article-level license review, follows confirmation of the shortlist. [GitHub Git tree API](https://docs.github.com/en/rest/git/trees#get-a-tree)

The pinned repository README licenses documentation under CC BY 4.0 and upstream code under MIT, subject to exceptions. Review article notices and borrowed material before accepting each article or dependency. Record the applicable license, creator or designated attribution, source link, and supplied notices. Preserve the upstream license texts with the snapshot. If SupportIQ later shares transformed material, record the changes and retain required notices, including any supplied indication of prior changes. An item with unresolved reuse rights stays outside the accepted corpus. [Pinned repository license notice](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/README.md#license-and-legal-notices) · [Documentation license](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/LICENSE) · [Code license](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/LICENSE-CODE) · [CC BY 4.0 attribution conditions](https://creativecommons.org/licenses/by/4.0/legalcode.en#s3)

## Proposed articles

The shortlist favors pages with a distinct symptom or diagnostic decision and includes three foundational references used across troubleshooting cases. Each primary article counts once in its acquisition category. Error 525 covers the origin handshake and Error 526 covers origin certificate validation, so both count under SSL/TLS. The Origin CA article covers a different connection, where the browser reaches the origin directly. The three new categories each have one targeted starting point. Reviewed text dependencies sit outside the 33 primary articles. The original 30-scenario benchmark keeps its three-topic policy.

### DNS

| MDX path under `src/content/docs/` | Selection rationale | Published article |
| --- | --- | --- |
| `dns/troubleshooting/dns-issues.mdx` | First checks for unresolved hostnames and recently changed records. | [General DNS issues](https://developers.cloudflare.com/dns/troubleshooting/dns-issues/) |
| `dns/proxy-status/index.mdx` | Explain proxied and DNS-only records and identify which settings act on the HTTP request path. | [DNS Proxy Status](https://developers.cloudflare.com/dns/proxy-status/) |
| `dns/manage-dns-records/reference/ttl.mdx` | Explain how resolver caching affects DNS changes and distinguish TTL behavior for proxied and DNS-only records. | [DNS TTL](https://developers.cloudflare.com/dns/manage-dns-records/reference/ttl/) |
| `dns/dnssec/troubleshooting.mdx` | Trace validation failures to the parent DS and authoritative DNSKEY. | [DNSSEC troubleshooting](https://developers.cloudflare.com/dns/dnssec/troubleshooting/) |
| `dns/zone-setups/troubleshooting/pending-nameservers.mdx` | Diagnose a zone awaiting delegation verification. | [Pending nameserver update](https://developers.cloudflare.com/dns/zone-setups/troubleshooting/pending-nameservers/) |
| `dns/zone-setups/troubleshooting/cannot-add-domain.mdx` | Diagnose zone onboarding failures involving registration, apex resolution, or a zone hold. | [Cannot add a domain](https://developers.cloudflare.com/dns/zone-setups/troubleshooting/cannot-add-domain/) |
| `dns/manage-dns-records/troubleshooting/records-with-same-name.mdx` | Resolve A, AAAA, and CNAME conflicts at the same record name. | [Records with the same name](https://developers.cloudflare.com/dns/manage-dns-records/troubleshooting/records-with-same-name/) |
| `dns/manage-dns-records/troubleshooting/cname-domain-verification.mdx` | Diagnose external verification failures involving proxying or flattening. | [CNAME verification](https://developers.cloudflare.com/dns/manage-dns-records/troubleshooting/cname-domain-verification/) |
| `dns/manage-dns-records/troubleshooting/stale-response.mdx` | Explain stale flattened answers when an upstream lookup fails. | [Stale DNS response](https://developers.cloudflare.com/dns/manage-dns-records/troubleshooting/stale-response/) |
| `dns/troubleshooting/email-issues.mdx` | Check MX records, mail host proxy status, and authentication records. | [Email DNS issues](https://developers.cloudflare.com/dns/troubleshooting/email-issues/) |

### SSL/TLS

| MDX path under `src/content/docs/` | Selection rationale | Published article |
| --- | --- | --- |
| `ssl/origin-configuration/ssl-modes/index.mdx` | Explain encryption on the visitor and origin connections and when Cloudflare validates the origin certificate. | [SSL/TLS Encryption Modes](https://developers.cloudflare.com/ssl/origin-configuration/ssl-modes/) |
| `ssl/troubleshooting/too-many-redirects.mdx` | Trace HTTPS loops to encryption mode or redirect rules. | [Too many redirects](https://developers.cloudflare.com/ssl/troubleshooting/too-many-redirects/) |
| `ssl/troubleshooting/mixed-content-errors.mdx` | Identify insecure resources on an HTTPS page. | [Mixed content errors](https://developers.cloudflare.com/ssl/troubleshooting/mixed-content-errors/) |
| `ssl/troubleshooting/version-cipher-mismatch.mdx` | Check certificate coverage, proxy state, and certificate expiry for browser errors. | [Version or cipher mismatch](https://developers.cloudflare.com/ssl/troubleshooting/version-cipher-mismatch/) |
| `ssl/edge-certificates/universal-ssl/troubleshooting.mdx` | Diagnose stalled provisioning of managed edge certificates. | [Universal SSL troubleshooting](https://developers.cloudflare.com/ssl/edge-certificates/universal-ssl/troubleshooting/) |
| `ssl/edge-certificates/changing-dcv-method/troubleshooting.mdx` | Investigate CAA and DNS or HTTP validation challenges. | [Domain Control Validation troubleshooting](https://developers.cloudflare.com/ssl/edge-certificates/changing-dcv-method/troubleshooting/) |
| `ssl/origin-configuration/origin-ca/troubleshooting.mdx` | Explain browser trust errors when a client reaches the origin directly. | [Origin CA troubleshooting](https://developers.cloudflare.com/ssl/origin-configuration/origin-ca/troubleshooting/) |
| `ssl/edge-certificates/additional-options/http-strict-transport-security.mdx` | Cover persistent browser HTTPS enforcement and safe HSTS changes. | [HTTP Strict Transport Security](https://developers.cloudflare.com/ssl/edge-certificates/additional-options/http-strict-transport-security/) |
| `support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-525.mdx` | Diagnose a failed TLS handshake between Cloudflare and the origin. | [Error 525](https://developers.cloudflare.com/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-525/) |
| `support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-526.mdx` | Diagnose Cloudflare’s origin certificate validation failure. | [Error 526](https://developers.cloudflare.com/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-526/) |

### HTTP and origin connectivity

| MDX path under `src/content/docs/` | Selection rationale | Published article |
| --- | --- | --- |
| `support/troubleshooting/http-status-codes/4xx-client-error/error-403.mdx` | Distinguish origin permissions from Cloudflare access controls. | [Error 403](https://developers.cloudflare.com/support/troubleshooting/http-status-codes/4xx-client-error/error-403/) |
| `support/troubleshooting/http-status-codes/4xx-client-error/error-429.mdx` | Diagnose request throttling and interpret Retry-After guidance. | [Error 429](https://developers.cloudflare.com/support/troubleshooting/http-status-codes/4xx-client-error/error-429/) |
| `support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-500.mdx` | Triage server-side failures and identify when a Worker may be involved. | [Error 500](https://developers.cloudflare.com/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-500/) |
| `support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-502-504.mdx` | Diagnose gateway failures and identify where they originated. | [Errors 502 and 504](https://developers.cloudflare.com/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-502-504/) |
| `support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-520.mdx` | Investigate empty or unexpected responses from the origin. | [Error 520](https://developers.cloudflare.com/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-520/) |
| `support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-521.mdx` | Investigate refused connections and check the origin listener or firewall. | [Error 521](https://developers.cloudflare.com/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-521/) |
| `support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-522.mdx` | Investigate origin connection timeouts. | [Error 522](https://developers.cloudflare.com/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-522/) |
| `support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-523.mdx` | Investigate unreachable origin addresses or routes. | [Error 523](https://developers.cloudflare.com/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-523/) |
| `support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-524.mdx` | Diagnose a timeout after the origin connection is established. | [Error 524](https://developers.cloudflare.com/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-524/) |
| `support/troubleshooting/http-status-codes/cloudflare-error-headers.mdx` | Use response headers to identify Cloudflare-generated error pages. | [Cloudflare error diagnostic headers](https://developers.cloudflare.com/support/troubleshooting/http-status-codes/cloudflare-error-headers/) |

### CDN and caching

| MDX path under `src/content/docs/` | Selection rationale | Published article |
| --- | --- | --- |
| `cache/troubleshooting/investigating-uncached-responses.mdx` | Diagnose repeated cache misses and distinguish cache eligibility from origin response bypass. | [Investigate uncached responses](https://developers.cloudflare.com/cache/troubleshooting/investigating-uncached-responses/) |

### Security and WAF

| MDX path under `src/content/docs/` | Selection rationale | Published article |
| --- | --- | --- |
| `waf/analytics/security-events.mdx` | Identify the security feature and action behind a blocked or challenged request and investigate false positives. | [Security Events](https://developers.cloudflare.com/waf/analytics/security-events/) |

### General diagnostics

| MDX path under `src/content/docs/` | Selection rationale | Published article |
| --- | --- | --- |
| `support/troubleshooting/general-troubleshooting/gathering-information-for-troubleshooting-sites.mdx` | Choose what evidence to collect for a symptom, including timestamps, Ray IDs, HTTP traces, and sanitized browser diagnostics. | [Gathering information for troubleshooting sites](https://developers.cloudflare.com/support/troubleshooting/general-troubleshooting/gathering-information-for-troubleshooting-sites/) |

### Deferred from the original shortlist

| Article | Reason for deferral |
| --- | --- |
| [Existing NS record](https://developers.cloudflare.com/dns/manage-dns-records/troubleshooting/existing-ns-record/) | Covers one delegated-child-zone record error. General DNS and pending-nameserver guidance retain broader delegation coverage. |
| [Unexpected DNS records](https://developers.cloudflare.com/dns/manage-dns-records/troubleshooting/unexpected-dns-records/) | Focuses on a narrower set of automatically managed record types. Proxy Status and DNS TTL underpin more of the pilot's diagnostics. |
| [ERR_SSL_PROTOCOL_ERROR](https://developers.cloudflare.com/ssl/troubleshooting/err-ssl-protocol-error/) | Covers a specific browser symptom with some overlap with retained certificate and protocol triage. Encryption Modes supplies context across redirects and origin TLS errors. |

## Acquisition procedure

1. **Freeze the approved selection.** Record the precise repository, commit, tree, approved paths, canonical URLs, acquisition categories, rationales, expected Git blob IDs, and byte lengths. Reject repeated paths, routes, and blob IDs. Match each published URL to its expected article path and require HTTP 200 at that exact route. The HEAD request identifies SupportIQ in its user agent and reads response headers only. This makes the inputs reviewable and prevents newly published pages from entering the same snapshot.
2. **Download original bytes.** Use Python’s standard library with HTTPS, a request timeout, bounded retries for transient errors, and requests limited to the approved Cloudflare repository and commit. Build destinations from validated repository-relative paths. Require a pinned regular file for every requested path. Save each response in binary mode with its original repository path to preserve encoding and line endings on Windows.
3. **Verify bytes and record provenance.** Compare each file’s length and Git blob ID with the pinned tree, then compute its raw-byte SHA-256 and record it with the commit, upstream path, canonical URL, and license information. A Git blob ID binds a file to the upstream tree. The SHA-256 verifies SupportIQ’s local copy independently. Reuse the Stage 1.1 source file fields for path, commit, and checksum. [Git object storage](https://git-scm.com/book/en/v2/Git-Internals-Git-Objects#_object_storage)
4. **Inventory reusable MDX content.** Record imports and component usages with their article and source locations. For Cloudflare’s `Render` component, review literal product and file references against `src/content/partials/` in the pinned tree. Store only reviewed text dependencies, record which documents use them, and repeat the check for nested partials. Store each dependency once, with its own path, attribution, license, and checksum. Record callouts, tabs, and `Details` as presentation constructs, and flag dynamic expressions, generated data, and external assets for review. MDX stays inert throughout acquisition. Article links serve as references and do not expand the allowlist. [Cloudflare component catalog](https://developers.cloudflare.com/style-guide/build-the-page/components/) · [Render and partials](https://developers.cloudflare.com/style-guide/build-the-page/components/render/#inputs)
5. **Verify and publish the raw snapshot.** Stage files together before publishing under the commit path. A missing or mismatched article fails acquisition, and an unresolved required dependency blocks completion until reviewed. Preserve any previous verified snapshot. Re-run the checksum checks from disk and reconcile every selected article and reviewed dependency with the manifest and report.

## Repository files and commands

| File or path | Purpose |
| --- | --- |
| `data/manifests/cloudflare-pilot.selection.json` | Reviewed allowlist with the source pin and expected Git identities. This is the acquisition input. |
| `data/raw/cloudflare/<commit>/cloudflare-pilot/` | Git-ignored raw snapshot containing unmodified MDX, reviewed partials, and license notices at their upstream paths. The snapshot ID gives later selections at the same revision their own directories. |
| `data/manifests/cloudflare-pilot.corpus.json` | Versioned acquisition result with stable article IDs, verified SHA-256 hashes, sizes, source and canonical references, licensing, and per-article dependency links. |
| `docs/CLOUDFLARE_PILOT_ACQUISITION_REPORT.md` | Run date, counts by acquisition category and status, dependency and component inventory, license decisions, route checks, exclusions, and integrity results. |
| `src/supportiq/data/` and `tests/test_acquire.py` | Acquisition command, bounded transport, selection validation, static MDX inventory, and offline publication tests. |

The entry point is `uv run --locked python -m supportiq.data.acquire --selection data/manifests/cloudflare-pilot.selection.json`. It reads the approved allowlist and produces the snapshot, manifest, and report using the locked environment. Add `--inspect` for a fetch and inventory pass in memory, or `--verify` to validate the completed snapshot offline. `Get-FileHash -Algorithm SHA256` provides a separate PowerShell spot check against the recorded checksum. pytest checks acquisition behavior with local fixtures, and Ruff checks the new Python files.

Stage 1.2 is complete when all 33 approved primary articles map to verified original files under one commit, every included dependency and license is accounted for, and the report reconciles the requested and acquired files by category. At handoff, the corpus consists of raw MDX and its provenance. The following stage owns exploratory analysis and preprocessing.
