# Stage 1.4 semantic preservation review

This is a source-to-output review of the 33 primary articles at `be75601da344ef0b015d0c3b6d31b97b26f684cd`. The review compared the verified MDX body with the prepared article, including the context around changed lines and exclusions. The automated ledger separately checks pinned hashes, line mapping, protected code, and Markdown evidence. The findings below describe retained meaning. Cloudflare and contributors are the source authors. [Pinned CC BY 4.0 notice](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/README.md#license-and-legal-notices) · [Automated article ledger](../reports/preprocessing/cloudflare-pilot/content-preservation.jsonl)

| Category | Article | Semantic finding |
| --- | --- | --- |
| CDN and caching | Investigate uncached responses | Body unchanged. Distinguishes DYNAMIC, BYPASS and repeated MISS, header precedence, cache key and eviction causes. |
| DNS | DNSSEC troubleshooting | Preserves DS/DNSKEY and dig checks and the wait-before-removal caution. The DNSViz example and complete generated API request require complementary evidence. |
| DNS | Time to Live (TTL) | Preserves proxied Auto TTL, DNS-only TTL and nameserver TTL distinction. The glossary expansion preserves the proxy-status link. |
| DNS | Verify a domain with CNAME | Body unchanged. Preserves proxy and CNAME flattening checks. |
| DNS | Records with the same name | Keeps the record conflict and Spectrum exceptions. Both original definition partials remain in the original footnote blocks. |
| DNS | Stale response for upstream DNS resolution | Preserves triggers, the timeout/SERVFAIL fallback distinction, and remedies. |
| DNS | Proxy status | Keeps the record-type table, examples, mixed A/AAAA behavior, and both pinned partials. |
| DNS | General DNS issues | Keeps authoritative and negative-cache triage and the dashboard route template. |
| DNS | Email issues | Keeps mail DNS and routing/proxy distinctions and the partial’s origin-IP warning. |
| DNS | Cannot add domain | Body unchanged. Keeps registration, NS/SOA, DNSSEC, and zone-add restrictions. |
| DNS | Zone stuck in Pending Nameserver Update | Body unchanged. Keeps delegation vs. registration checks, stale DS and the partial-zone exception. |
| SSL/TLS | HTTP Strict Transport Security | Keeps the HTTPS prerequisite, lockout warning, disable sequence, and original HTML settings table. |
| SSL/TLS | DCV troubleshooting | Keeps platform-specific CAA commands and merges the pinned validation caution, rate limit, and TXT fallback guidance. |
| SSL/TLS | Universal SSL troubleshooting | Body unchanged. Keeps issuance checks, retry timing, and RSA renewal context. |
| SSL/TLS | Troubleshooting Cloudflare origin CA | Keeps the direct-browser trust boundary, RSA/ECC and cPanel guidance, and the Members access step. |
| SSL/TLS | Encryption modes | Keeps the two connection segments, dashboard/API instructions, and literal opt-out parameters. The complete generated API request and Custom SSL/TLS inventory require complementary evidence. |
| SSL/TLS | Mixed content errors | Keeps the difference between resources that load with a warning and those blocked. Console images are supplemental. |
| SSL/TLS | ERR_TOO_MANY_REDIRECTS | Keeps Flexible versus Full/Strict redirect direction, diagrams, and HSTS and Always Use HTTPS context. Standalone line breaks were removed. |
| SSL/TLS | ERR_SSL_VERSION_OR_CIPHER_MISMATCH | Keeps the decision tree, proxy action and record types, and certificate activation, expiry and hostname coverage. |
| SSL/TLS | Error 525 | Keeps origin handshake checks for port, SNI, cipher, and relevant encryption modes. |
| SSL/TLS | Error 526 | Keeps hostname, trust and chain checks and the separate Zero Trust and Workers conditions. The validator screenshot is supplemental. |
| HTTP and origin | Error 403 | Body unchanged. Keeps Cloudflare-branded and origin response pathways. |
| HTTP and origin | Error 429 | Preserves request limiting and optional Retry-After, with the pinned API-rate limits partial. |
| HTTP and origin | Error 500 | Body unchanged. Keeps the origin/provider and Cloudflare Support triage distinctions. |
| HTTP and origin | Error 502 or 504 | Retains the prose distinguishing branded origin errors from blank or unbranded Cloudflare errors. Screenshot layout is outside the text evidence. |
| HTTP and origin | Error 520 | Body unchanged. Keeps the cache-status and OriginResponseStatus diagnostic distinction. |
| HTTP and origin | Error 521 | Body unchanged. Keeps refused connection and origin reachability checks. |
| HTTP and origin | Error 522 | Body unchanged. Keeps initial connection and established-request timeout distinctions. |
| HTTP and origin | Error 523 | Body unchanged. Keeps route failure and origin address checks. |
| HTTP and origin | Error 524 | Body unchanged. Keeps post-connect read and write timeout distinctions. |
| HTTP and origin | Cloudflare error diagnostic headers | Body unchanged. Keeps the distinction between Cloudflare-generated error headers and forwarded origin statuses. |
| Security and WAF | Security Events | Keeps filtering and exclusions, WAF event sampling, event versus request granularity, export instructions, and pinned plan limits. |
| General diagnostics | Gathering information for troubleshooting sites | Keeps browser-specific HAR and console steps, HAR redaction guidance, CLI diagnostics, and the ordered Ray ID and packet-capture procedure. |

## Exclusions and answer evidence

The review classified **21 exclusions** as two decorative, fifteen supplementary, and four support-critical for specific claims. The evidence review binds each decision to a pinned file and line range. The build rejects missing, duplicate, stale, or wrong-snapshot decisions. Cases requiring additional evidence are attached to the prepared record, and the article ledger exposes the resulting flag. [Reviewed exclusion rules](../config/preprocess/cloudflare-pilot.evidence-review.json) · [Annotated inventory](../reports/preprocessing/cloudflare-pilot/unresolved-content.json)

Four restrictions affect two articles. DNSSEC guidance requires complementary evidence for the DNSViz image-specific indicators and a complete executable DNSSEC removal request. Encryption modes guidance requires complementary evidence for a complete executable single-zone opt-out request and the generated list of Custom SSL/TLS modes. In later consumers, a restricted article or contributing passage must never satisfy a claim covered by its restriction by itself. If claim scope cannot be determined, treat the whole affected passage as insufficient. A legacy artifact without a reviewed policy is also insufficient. Validate artifact hashes and preserve the restrictions before admitting any prepared passages as answer evidence.

The review evaluated the surrounding MDX, retained captions, and literal component inputs. It did not inspect the missing image pixels, video track, or rendered client examples. A human reviewer must verify claims that rely on those materials and sign off on any complementary evidence before corpus promotion. The HSTS table remains inert and should receive a rendering review before public display.

## Closeout verification

The final suite passed 290 tests. Branch-only coverage was 597 of 638 destinations (93.57%) across enrolled modules and 247 of 272 (90.81%) across Stage 1.4 modules. Both exceed the 85% minimum. The original coverage inventory highlighted untested provenance, protected text, Render, and interruption paths. Targeted tests now cover out-of-range and unverified source spans, changed prose, lost or changed code, unsupported Render parameters and trailing text, incomplete exclusion reviews, and interrupted replacement.

The remaining uncovered destinations include alternate malformed MDX and URL forms, defensive Render location checks following acquisition validation, missing optional metadata, malformed restriction provenance, and module entry points. The pilot rebuild additionally exercised the real table-preservation path, matched EDA settings, and the retained HSTS disposition. SHA-256 verification reconciled the dataset, acquisition manifest, EDA baseline, curated exclusion review, and all five reports. Removing the two evidence fields restores the exact original dataset bytes, confirming that closeout changed evidence metadata only.

## Remaining release requirement

Before publishing the expanded retrieval-ready corpus, implement bundle publication and rollback. Validate a complete immutable candidate, promote it as one unit, and verify that an interrupted promotion leaves the previous verified release available. A rollback drill must restore and verify that prior release. The Stage 1.4 manifest is written last and detects mixed files when its checksums are verified. It provides integrity checking for the local working artifacts.
