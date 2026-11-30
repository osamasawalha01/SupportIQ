# Pilot metadata quality review

The offline build enriched 33 primary articles in `cloudflare-pilot` at `be75601da344ef0b015d0c3b6d31b97b26f684cd`.
Document type agreed with review for 33 of 33 reviewed articles.
2 articles require complementary answer evidence.

## Reviewed labels

Scores cover explicitly judged label and article pairs. Unjudged predictions are outside the denominator. The review is a pilot spot check on the same corpus used to develop the rules.

| Scope | TP | FP | FN | TN | Precision | Recall |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| All judged pairs | 104 | 0 | 1 | 33 | 100.0% | 99.0% |
| diagnostic_command | 13 | 0 | 0 | 3 | 100.0% | 100.0% |
| entity | 48 | 0 | 0 | 15 | 100.0% | 100.0% |
| error_code | 17 | 0 | 0 | 13 | 100.0% | 100.0% |
| protocol | 13 | 0 | 1 | 0 | 100.0% | 92.9% |
| symptom | 13 | 0 | 0 | 2 | 100.0% | 100.0% |

Missing metadata fields among articles: none.

## Article review

| Article source | Type | Secondary categories | Review and scoped discrepancies |
| --- | --- | --- | --- |
| `cache/troubleshooting/investigating-uncached-responses.mdx` | troubleshooting | — | Cache eligibility, response headers, and repeat misses define the troubleshooting scope. |
| `dns/dnssec/troubleshooting.mdx` | troubleshooting | — | Signing chain and delegation checks are supported by commands. The excluded DNSViz image and generated client example remain restricted. |
| `dns/manage-dns-records/reference/ttl.mdx` | reference | — | TTL and proxy settings describe resolver behavior. This is distinct from HTTP cache expiry. |
| `dns/manage-dns-records/troubleshooting/cname-domain-verification.mdx` | troubleshooting | — | The verification issue concerns CNAME flattening and proxying. |
| `dns/manage-dns-records/troubleshooting/records-with-same-name.mdx` | troubleshooting | — | A/AAAA and CNAME conflicts remain distinct from DNSSEC validation. |
| `dns/manage-dns-records/troubleshooting/stale-response.mdx` | troubleshooting | — | Served stale DNS answers and resolver failures are the focus. |
| `dns/proxy-status/index.mdx` | concept | — | Compares proxied and DNS-only behavior. HTTP caching references are supporting context. |
| `dns/troubleshooting/dns-issues.mdx` | troubleshooting | — | Names and record presence, authoritative checks, and DNSSEC failures support general DNS triage. |
| `dns/troubleshooting/email-issues.mdx` | troubleshooting | — | MX and mail authentication records anchor the article; DNS proxying is a contributing factor. |
| `dns/zone-setups/troubleshooting/cannot-add-domain.mdx` | troubleshooting | — | Checks for registration, apex DNS, and DNSSEC are explicit. |
| `dns/zone-setups/troubleshooting/pending-nameservers.mdx` | troubleshooting | — | Distinguishes delegation states and includes both dig and nslookup. |
| `ssl/edge-certificates/additional-options/http-strict-transport-security.mdx` | configuration | — | Explicit enable and disable procedures accompany the protected HSTS settings table. |
| `ssl/edge-certificates/changing-dcv-method/troubleshooting.mdx` | troubleshooting | dns, http_origin | Certificate validation troubleshooting crosses into DNS records and CAA with platform-specific commands. |
| `ssl/edge-certificates/universal-ssl/troubleshooting.mdx` | troubleshooting | — | Issuance and renewal states concern certificates, not an origin handshake symptom. |
| `ssl/origin-configuration/origin-ca/troubleshooting.mdx` | troubleshooting | — | Origin CA trust and the exact browser certificate error are documented. |
| `ssl/origin-configuration/ssl-modes/index.mdx` | reference | — | Explains available modes and opt-out guidance. The API curl examples are configuration activity, with two complementary-evidence restrictions. |
| `ssl/troubleshooting/mixed-content-errors.mdx` | troubleshooting | general_diagnostics | Mixed content and browser console evidence anchor the page. |
| `ssl/troubleshooting/too-many-redirects.mdx` | troubleshooting | http_origin | The exact browser error, redirect loops, and HSTS are explicitly discussed. |
| `ssl/troubleshooting/version-cipher-mismatch.mdx` | troubleshooting | dns | Exact Chrome and Firefox errors, certificate checks and a DNS proxy-status procedure are explicit. |
| `support/troubleshooting/general-troubleshooting/gathering-information-for-troubleshooting-sites.mdx` | diagnostic_guide | http_origin, ssl_tls | HAR, packet captures, curl and network-path tests span several diagnostic domains. |
| `support/troubleshooting/http-status-codes/4xx-client-error/error-403.mdx` | troubleshooting | — | The primary status is explicit. Context distinguishes the branded response and origin permissions. |
| `support/troubleshooting/http-status-codes/4xx-client-error/error-429.mdx` | troubleshooting | — | The primary status and rate limiting diagnostics are explicit. Other numeric quotas are not error codes. |
| `support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-500.mdx` | troubleshooting | — | HTTP 500 is the article subject. Provider and Workers references are diagnostic context. |
| `support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-502-504.mdx` | troubleshooting | — | Both statuses are documented, including the distinction between response sources. |
| `support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-520.mdx` | troubleshooting | — | The status and OriginResponseStatus values are explicit. Zero is a field value. |
| `support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-521.mdx` | troubleshooting | — | The named status and refused origin connection are explicit. |
| `support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-522.mdx` | troubleshooting | — | The named status and timeout apply to origin connectivity. |
| `support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-523.mdx` | troubleshooting | — | The named status, unreachable origin and DNS checks are distinct signals. |
| `support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-524.mdx` | troubleshooting | — | The named status and later-stage origin timeout are explicit. |
| `support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-525.mdx` | troubleshooting | http_origin | An HTTP status article curated under SSL/TLS. The named status and TLS handshake failure are both meaningful. |
| `support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-526.mdx` | troubleshooting | http_origin | An HTTP status article curated under SSL/TLS. Certificate trust and the named status remain distinct. |
| `support/troubleshooting/http-status-codes/cloudflare-error-headers.mdx` | reference | — | Documents HTTP response header semantics and cites an inline curl command. HTTP is implied by the response context. A status mentioned in an example does not change the reference type. http: expected tag missing |
| `waf/analytics/security-events.mdx` | concept | — | Explains event filtering, displays and limits. Sampled logs are not an exhaustive request log. |

## Limitations

A tag records an observed mention. It can appear in a warning, exception, or comparison rather than as the topic of an article. Secondary categories require a qualifying heading. This can miss cross-topic guidance in body paragraphs. The diagnostic command rules recognize invocations in labeled shell fences and explicit inline code. They can miss prose, untyped fences, and multiline continuations. The vocabulary targets the English source material. New aliases and identifiers require review.

Cloudflare and contributors retain attribution for the source documentation under CC BY 4.0. This report records metadata derived from the pinned articles. [Pinned license notice](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/README.md#license-and-legal-notices)
