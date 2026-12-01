# Expanded metadata quality review

The offline build enriched 152 primary articles in `cloudflare-expanded` at `be75601da344ef0b015d0c3b6d31b97b26f684cd`.
Document type agreed with review for 44 of 46 reviewed articles.
9 articles require complementary answer evidence.

## Reviewed labels

Scores cover explicitly judged label and article pairs. Unjudged predictions are outside the denominator. The sample covers 46 of 152 articles. Extraction accuracy for the rest remains unmeasured.

| Scope | TP | FP | FN | TN | Precision | Recall |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| All judged pairs | 120 | 0 | 1 | 44 | 100.0% | 99.2% |
| diagnostic_command | 13 | 0 | 0 | 3 | 100.0% | 100.0% |
| entity | 53 | 0 | 0 | 19 | 100.0% | 100.0% |
| error_code | 26 | 0 | 0 | 20 | 100.0% | 100.0% |
| protocol | 15 | 0 | 1 | 0 | 100.0% | 93.8% |
| symptom | 13 | 0 | 0 | 2 | 100.0% | 100.0% |

Missing metadata fields among articles: description (1).

## Article review

| Article source | Type | Secondary categories | Review and scoped discrepancies |
| --- | --- | --- | --- |
| `analytics/account-and-zone-analytics/zone-analytics.mdx` | concept | http_origin | Awaiting reference review. |
| `analytics/graphql-api/sampling.mdx` | reference | — | Awaiting reference review. |
| `bots/troubleshooting/false-positives.mdx` | troubleshooting | — | Awaiting reference review. |
| `cache/concepts/cache-control.mdx` | concept | — | Awaiting reference review. |
| `cache/concepts/cache-responses.mdx` | reference | — | Awaiting reference review. |
| `cache/concepts/cdn-cache-control.mdx` | concept | — | Awaiting reference review. |
| `cache/concepts/default-cache-behavior.mdx` | concept | — | Awaiting reference review. |
| `cache/concepts/retention-vs-freshness.mdx` | concept | — | Awaiting reference review. |
| `cache/concepts/revalidation.mdx` | concept | — | Awaiting reference review. |
| `cache/how-to/cache-keys.mdx` | concept | ssl_tls | Awaiting reference review. |
| `cache/how-to/cache-response-rules/settings.mdx` | reference | — | Awaiting reference review. |
| `cache/how-to/cache-rules/order.mdx` | reference | — | Awaiting reference review. |
| `cache/how-to/cache-rules/settings.mdx` | reference | — | Awaiting reference review. |
| `cache/how-to/edge-browser-cache-ttl/set-browser-ttl.mdx` | configuration | — | Awaiting reference review. |
| `cache/how-to/purge-cache/purge-by-single-file.mdx` | configuration | — | Awaiting reference review. |
| `cache/how-to/purge-cache/purge-by-tags.mdx` | concept | http_origin | Awaiting reference review. |
| `cache/how-to/purge-cache/purge-cache-key.mdx` | configuration | — | Awaiting reference review. |
| `cache/how-to/tiered-cache.mdx` | concept | — | Awaiting reference review. |
| `cache/reference/development-mode.mdx` | configuration | — | Awaiting reference review. |
| `cache/troubleshooting/dynamic-content-and-login-issues.mdx` | troubleshooting | — | Awaiting reference review. |
| `cache/troubleshooting/edge-vs-cache-response-bytes.mdx` | troubleshooting | — | The text resolves a response byte metric discrepancy. Upstream description is absent. |
| `cache/troubleshooting/investigating-tiered-cache-latency.mdx` | troubleshooting | — | Awaiting reference review. |
| `cache/troubleshooting/investigating-uncached-responses.mdx` | troubleshooting | — | Cache eligibility, response headers, and repeat misses define the troubleshooting scope. |
| `cloudflare-challenges/challenge-types/challenge-pages/challenge-passage.mdx` | concept | — | Awaiting reference review. |
| `cloudflare-challenges/concepts/clearance.mdx` | concept | — | Awaiting reference review. |
| `cloudflare-challenges/troubleshooting/challenge-solve-issues.mdx` | troubleshooting | — | Awaiting reference review. |
| `cloudflare-one/networks/connectors/cloudflare-tunnel/troubleshoot-tunnels/common-errors.mdx` | reference | dns, ssl_tls | The structure organizes troubleshooting by symptoms even though upstream front matter says reference. Document type expected troubleshooting; found reference. |
| `dns/cname-flattening/set-up-cname-flattening.mdx` | configuration | — | Awaiting reference review. |
| `dns/dnssec/dnssec-active-migration.mdx` | configuration | — | Awaiting reference review. |
| `dns/dnssec/dnssec-states.mdx` | reference | — | Awaiting reference review. |
| `dns/dnssec/troubleshooting.mdx` | troubleshooting | — | Signing chain and delegation checks are supported by commands. The excluded DNSViz image and generated client example remain restricted. |
| `dns/dnssec/validation-and-key-management.mdx` | reference | — | Awaiting reference review. |
| `dns/manage-dns-records/how-to/create-dns-records.mdx` | configuration | http_origin | Awaiting reference review. |
| `dns/manage-dns-records/how-to/create-subdomain.mdx` | reference | ssl_tls | Awaiting reference review. |
| `dns/manage-dns-records/how-to/create-zone-apex.mdx` | reference | ssl_tls | The title and step sequence describe a configuration task even though upstream front matter says reference. Document type expected configuration; found reference. |
| `dns/manage-dns-records/how-to/import-and-export.mdx` | configuration | — | The article gives record import and export procedures. |
| `dns/manage-dns-records/reference/dns-record-types.mdx` | reference | http_origin | Awaiting reference review. |
| `dns/manage-dns-records/reference/shadowed-records.mdx` | concept | — | Awaiting reference review. |
| `dns/manage-dns-records/reference/ttl.mdx` | reference | — | TTL and proxy settings describe resolver behavior. This is distinct from HTTP cache expiry. |
| `dns/manage-dns-records/reference/wildcard-dns-records.mdx` | concept | — | Awaiting reference review. |
| `dns/manage-dns-records/troubleshooting/cname-domain-verification.mdx` | troubleshooting | — | The verification issue concerns CNAME flattening and proxying. |
| `dns/manage-dns-records/troubleshooting/existing-ns-record.mdx` | troubleshooting | — | Awaiting reference review. |
| `dns/manage-dns-records/troubleshooting/exposed-ip-address.mdx` | troubleshooting | — | Awaiting reference review. |
| `dns/manage-dns-records/troubleshooting/records-with-same-name.mdx` | troubleshooting | — | A/AAAA and CNAME conflicts remain distinct from DNSSEC validation. |
| `dns/manage-dns-records/troubleshooting/stale-response.mdx` | troubleshooting | — | Served stale DNS answers and resolver failures are the focus. |
| `dns/manage-dns-records/troubleshooting/unexpected-dns-records.mdx` | troubleshooting | — | Awaiting reference review. |
| `dns/nameservers/update-nameservers.mdx` | concept | — | Awaiting reference review. |
| `dns/proxy-status/index.mdx` | concept | — | Compares proxied and DNS-only behavior. HTTP caching references are supporting context. |
| `dns/proxy-status/limitations.mdx` | concept | — | Awaiting reference review. |
| `dns/troubleshooting/dns-debug-endpoints.mdx` | troubleshooting | — | Awaiting reference review. |
| `dns/troubleshooting/dns-issues.mdx` | troubleshooting | — | Names and record presence, authoritative checks, and DNSSEC failures support general DNS triage. |
| `dns/troubleshooting/dns-probe-finished-nxdomain.mdx` | troubleshooting | — | The resolver returned a negative result for the domain and the full browser error is visible. |
| `dns/troubleshooting/dns-probe-possible.mdx` | troubleshooting | — | Resolver failure is described using the separate browser error string. |
| `dns/troubleshooting/email-issues.mdx` | troubleshooting | — | MX and mail authentication records anchor the article; DNS proxying is a contributing factor. |
| `dns/zone-setups/full-setup/troubleshooting.mdx` | troubleshooting | — | Awaiting reference review. |
| `dns/zone-setups/partial-setup/dns-resolution.mdx` | reference | — | Awaiting reference review. |
| `dns/zone-setups/reference/domain-status.mdx` | reference | — | Awaiting reference review. |
| `dns/zone-setups/troubleshooting/cannot-add-domain.mdx` | troubleshooting | — | Checks for registration, apex DNS, and DNSSEC are explicit. |
| `dns/zone-setups/troubleshooting/pending-nameservers.mdx` | troubleshooting | — | Distinguishes delegation states and includes both dig and nslookup. |
| `dns/zone-setups/zone-transfers/cloudflare-as-primary/transfer-criteria.mdx` | reference | — | Awaiting reference review. |
| `dns/zone-setups/zone-transfers/cloudflare-as-secondary/setup.mdx` | configuration | — | Awaiting reference review. |
| `dns/zone-setups/zone-transfers/troubleshooting.mdx` | troubleshooting | — | Awaiting reference review. |
| `fundamentals/api/troubleshooting.mdx` | troubleshooting | — | Awaiting reference review. |
| `fundamentals/manage-domains/pause-cloudflare.mdx` | reference | dns | Awaiting reference review. |
| `fundamentals/reference/cdn-cgi-endpoint.mdx` | concept | — | Awaiting reference review. |
| `fundamentals/reference/cloudflare-ray-id.mdx` | reference | security_waf | Awaiting reference review. |
| `fundamentals/reference/http-headers.mdx` | reference | cdn_caching, general_diagnostics | Awaiting reference review. |
| `fundamentals/reference/network-ports.mdx` | reference | — | Awaiting reference review. |
| `logs/faq/504-origin-status-0.mdx` | reference | http_origin | Awaiting reference review. |
| `network/websockets.mdx` | concept | — | Awaiting reference review. |
| `rules/origin-rules/faq.mdx` | reference | dns | Awaiting reference review. |
| `rules/origin-rules/parameters.mdx` | reference | dns | Awaiting reference review. |
| `rules/reference/troubleshooting.mdx` | troubleshooting | http_origin | Awaiting reference review. |
| `rules/transform/troubleshooting.mdx` | troubleshooting | — | Awaiting reference review. |
| `speed/optimization/content/troubleshooting/content-encoding-issues.mdx` | troubleshooting | — | Awaiting reference review. |
| `speed/optimization/protocol/http2-to-origin.mdx` | configuration | — | Awaiting reference review. |
| `speed/origin-analytics.mdx` | reference | http_origin | Awaiting reference review. |
| `speed/troubleshooting/slow-website.mdx` | troubleshooting | cdn_caching, dns | Awaiting reference review. |
| `ssl/edge-certificates/additional-options/always-use-https.mdx` | configuration | — | Awaiting reference review. |
| `ssl/edge-certificates/additional-options/automatic-https-rewrites.mdx` | concept | http_origin | Awaiting reference review. |
| `ssl/edge-certificates/additional-options/cipher-suites/supported-cipher-suites.mdx` | reference | — | Awaiting reference review. |
| `ssl/edge-certificates/additional-options/cipher-suites/troubleshooting.mdx` | troubleshooting | — | Awaiting reference review. |
| `ssl/edge-certificates/additional-options/http-strict-transport-security.mdx` | configuration | — | Explicit enable and disable procedures accompany the protected HSTS settings table. |
| `ssl/edge-certificates/additional-options/minimum-tls.mdx` | configuration | — | Awaiting reference review. |
| `ssl/edge-certificates/additional-options/tls-13.mdx` | configuration | — | The page configures TLS 1.3 and retains the cipher limitation. |
| `ssl/edge-certificates/caa-records.mdx` | configuration | dns | Awaiting reference review. |
| `ssl/edge-certificates/changing-dcv-method/methods/delegated-dcv.mdx` | configuration | — | Awaiting reference review. |
| `ssl/edge-certificates/changing-dcv-method/troubleshooting.mdx` | troubleshooting | dns, http_origin | Certificate validation troubleshooting crosses into DNS records and CAA with platform-specific commands. |
| `ssl/edge-certificates/changing-dcv-method/validation-backoff-schedule.mdx` | reference | — | Awaiting reference review. |
| `ssl/edge-certificates/custom-certificates/bundling-methodologies.mdx` | reference | — | Awaiting reference review. |
| `ssl/edge-certificates/custom-certificates/troubleshooting.mdx` | troubleshooting | — | Awaiting reference review. |
| `ssl/edge-certificates/universal-ssl/limitations.mdx` | reference | dns | Awaiting reference review. |
| `ssl/edge-certificates/universal-ssl/troubleshooting.mdx` | troubleshooting | — | Issuance and renewal states concern certificates, not an origin handshake symptom. |
| `ssl/origin-configuration/authenticated-origin-pull/explanation.mdx` | concept | — | Awaiting reference review. |
| `ssl/origin-configuration/origin-ca/index.mdx` | configuration | http_origin | Awaiting reference review. |
| `ssl/origin-configuration/origin-ca/troubleshooting.mdx` | troubleshooting | — | Origin CA trust and the exact browser certificate error are documented. |
| `ssl/origin-configuration/ssl-modes/flexible.mdx` | reference | — | Awaiting reference review. |
| `ssl/origin-configuration/ssl-modes/full-strict.mdx` | reference | — | Awaiting reference review. |
| `ssl/origin-configuration/ssl-modes/full.mdx` | reference | — | Awaiting reference review. |
| `ssl/origin-configuration/ssl-modes/index.mdx` | reference | — | Explains available modes and opt-out guidance. The API curl examples are configuration activity, with two complementary-evidence restrictions. |
| `ssl/origin-configuration/ssl-modes/off.mdx` | reference | — | Awaiting reference review. |
| `ssl/origin-configuration/ssl-modes/ssl-only-origin-pull.mdx` | reference | — | Awaiting reference review. |
| `ssl/reference/certificate-statuses.mdx` | reference | — | Awaiting reference review. |
| `ssl/troubleshooting/err-ssl-protocol-error.mdx` | troubleshooting | http_origin | The named protocol error is the diagnosed symptom. The cipher mismatch code appears as the visible text of a related troubleshooting link. |
| `ssl/troubleshooting/general-ssl-errors.mdx` | troubleshooting | dns | Awaiting reference review. |
| `ssl/troubleshooting/mixed-content-errors.mdx` | troubleshooting | general_diagnostics | Mixed content and browser console evidence anchor the page. |
| `ssl/troubleshooting/too-many-redirects.mdx` | troubleshooting | http_origin | The exact browser error, redirect loops, and HSTS are explicitly discussed. |
| `ssl/troubleshooting/version-cipher-mismatch.mdx` | troubleshooting | dns | Exact Chrome and Firefox errors, certificate checks and a DNS proxy-status procedure are explicit. |
| `support/troubleshooting/general-troubleshooting/gathering-information-for-troubleshooting-sites.mdx` | diagnostic_guide | http_origin, ssl_tls | HAR, packet captures, curl and network-path tests span several diagnostic domains. |
| `support/troubleshooting/general-troubleshooting/geographic-traffic-routing.mdx` | troubleshooting | — | Awaiting reference review. |
| `support/troubleshooting/general-troubleshooting/potential-isp-blocking.mdx` | troubleshooting | — | Awaiting reference review. |
| `support/troubleshooting/general-troubleshooting/service-disruption.mdx` | troubleshooting | — | Awaiting reference review. |
| `support/troubleshooting/general-troubleshooting/third-party-load-balancers.mdx` | troubleshooting | — | Awaiting reference review. |
| `support/troubleshooting/http-status-codes/4xx-client-error/error-400.mdx` | troubleshooting | — | Awaiting reference review. |
| `support/troubleshooting/http-status-codes/4xx-client-error/error-401.mdx` | troubleshooting | — | Awaiting reference review. |
| `support/troubleshooting/http-status-codes/4xx-client-error/error-403.mdx` | troubleshooting | — | The primary status is explicit. Context distinguishes the branded response and origin permissions. |
| `support/troubleshooting/http-status-codes/4xx-client-error/error-408.mdx` | troubleshooting | — | Awaiting reference review. |
| `support/troubleshooting/http-status-codes/4xx-client-error/error-413.mdx` | troubleshooting | — | Awaiting reference review. |
| `support/troubleshooting/http-status-codes/4xx-client-error/error-421.mdx` | troubleshooting | — | Awaiting reference review. |
| `support/troubleshooting/http-status-codes/4xx-client-error/error-429.mdx` | troubleshooting | — | The primary status and rate limiting diagnostics are explicit. Other numeric quotas are not error codes. |
| `support/troubleshooting/http-status-codes/4xx-client-error/error-499.mdx` | troubleshooting | — | Awaiting reference review. |
| `support/troubleshooting/http-status-codes/cloudflare-1xxx-errors/error-1000.mdx` | troubleshooting | dns | Awaiting reference review. |
| `support/troubleshooting/http-status-codes/cloudflare-1xxx-errors/error-1010.mdx` | troubleshooting | — | The named Cloudflare error is documented as a separate troubleshooting case. |
| `support/troubleshooting/http-status-codes/cloudflare-1xxx-errors/error-1014.mdx` | troubleshooting | dns | Awaiting reference review. |
| `support/troubleshooting/http-status-codes/cloudflare-1xxx-errors/error-1015.mdx` | troubleshooting | — | The named Cloudflare error is documented as a separate troubleshooting case. |
| `support/troubleshooting/http-status-codes/cloudflare-1xxx-errors/error-1016.mdx` | troubleshooting | dns, ssl_tls | Awaiting reference review. |
| `support/troubleshooting/http-status-codes/cloudflare-1xxx-errors/error-1020.mdx` | troubleshooting | — | The named Cloudflare error is documented as a separate troubleshooting case. |
| `support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-500.mdx` | troubleshooting | — | HTTP 500 is the article subject. Provider and Workers references are diagnostic context. |
| `support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-502-504.mdx` | troubleshooting | — | Both statuses are documented, including the distinction between response sources. |
| `support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-503.mdx` | troubleshooting | — | Awaiting reference review. |
| `support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-520.mdx` | troubleshooting | — | The status and OriginResponseStatus values are explicit. Zero is a field value. |
| `support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-521.mdx` | troubleshooting | — | The named status and refused origin connection are explicit. |
| `support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-522.mdx` | troubleshooting | — | The named status and timeout apply to origin connectivity. |
| `support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-523.mdx` | troubleshooting | — | The named status, unreachable origin and DNS checks are distinct signals. |
| `support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-524.mdx` | troubleshooting | — | The named status and later-stage origin timeout are explicit. |
| `support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-525.mdx` | troubleshooting | http_origin | An HTTP status article curated under SSL/TLS. The named status and TLS handshake failure are both meaningful. |
| `support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-526.mdx` | troubleshooting | http_origin | An HTTP status article curated under SSL/TLS. Certificate trust and the named status remain distinct. |
| `support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-530.mdx` | troubleshooting | — | Awaiting reference review. |
| `support/troubleshooting/http-status-codes/cloudflare-error-headers.mdx` | reference | — | Documents HTTP response header semantics and cites an inline curl command. HTTP is implied by the response context. A status mentioned in an example does not change the reference type. http: expected tag missing |
| `waf/analytics/security-analytics.mdx` | concept | — | Awaiting reference review. |
| `waf/analytics/security-events.mdx` | concept | — | Explains event filtering, displays and limits. Sampled logs are not an exhaustive request log. |
| `waf/custom-rules/create-dashboard.mdx` | configuration | — | Awaiting reference review. |
| `waf/custom-rules/skip/options.mdx` | reference | — | Awaiting reference review. |
| `waf/managed-rules/reference/owasp-core-ruleset/concepts.mdx` | configuration | — | Awaiting reference review. |
| `waf/managed-rules/troubleshooting.mdx` | troubleshooting | — | A literal rule ID appears next to managed-rules troubleshooting guidance. |
| `waf/managed-rules/waf-exceptions/define-dashboard.mdx` | configuration | — | Awaiting reference review. |
| `waf/payload-logging/configure.mdx` | configuration | — | Awaiting reference review. |
| `waf/rate-limiting-rules/best-practices.mdx` | configuration | — | Awaiting reference review. |
| `waf/rate-limiting-rules/parameters.mdx` | reference | — | Field types and parameter definitions are the main content. |
| `waf/rate-limiting-rules/troubleshooting.mdx` | troubleshooting | — | Awaiting reference review. |
| `waf/tools/ip-access-rules/create.mdx` | configuration | — | Awaiting reference review. |
| `waf/troubleshooting/phase-interactions.mdx` | troubleshooting | — | Awaiting reference review. |

## Limitations

A tag records an observed mention. It can appear in a warning, exception, or comparison rather than as the topic of an article. Secondary categories require a qualifying heading. This can miss cross-topic guidance in body paragraphs. The diagnostic command rules recognize invocations in labeled shell fences and explicit inline code. They can miss prose, untyped fences, and multiline continuations. The vocabulary targets the English source material. New aliases and identifiers require review.

Cloudflare and contributors retain attribution for the source documentation under CC BY 4.0. This report records metadata derived from the pinned articles. [Pinned license notice](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/README.md#license-and-legal-notices)
