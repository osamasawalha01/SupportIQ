# Stage 1.5 classification and metadata enrichment

The enrich command reads the Stage 1.4 prepared bundle for the pinned 33-article pilot. It writes a standalone JSONL dataset and two review reports. The primary category, original text, URLs, checksums, source map, license, attribution, and evidence restrictions come from the validated prepared record embedded in each output.

## Taxonomy

| Field | Controlled values and evidence |
| --- | --- |
| Primary category | The curated `dns`, `ssl_tls`, `http_origin`, `cdn_caching`, `security_waf`, and `general_diagnostics` categories from acquisition. |
| Secondary categories | The same vocabulary. An explicit heading signal supports each link. DNS headings can link a certificate validation article to DNS. A bare rate-limit mention may refer to a certificate authority and is insufficient to assign WAF. |
| Document type | `troubleshooting`, `reference`, `configuration`, `diagnostic_guide`, and `concept`. Use the explicit title override when configured, otherwise map the upstream content type. An unknown value leaves the type empty. |
| Entity | Named records, fields, products, or operational artifacts such as DNSKEY, OriginResponseStatus, and HAR. |
| Protocol | An explicit literal such as DNS, HTTP, HTTPS, TLS, or TCP. Surface forms retain the source casing. |
| Error code | A named identifier such as SERVFAIL or an allowlisted number with status context. An unrelated number and a code in a link destination do not qualify. |
| Symptom | A grounded phrase such as mixed content, a handshake failure, or a stale DNS response. A symptom tag identifies a mention rather than its cause. |
| Diagnostic command | A configured invocation in a labeled shell fence or explicit inline code. Output fences, casual mentions, and common mutating curl forms are excluded. A command tag is a source excerpt for review. |

Rules in the versioned taxonomy use stable label IDs and regex patterns. A pattern may name a `value` group to capture the part of a match stored as evidence. The rule can recognize the words around an HTTP status while preserving only the actual digits as its tag. The extractor keeps the first occurrence per label, preferring headings for topic evidence and labeled shell examples for commands. Each match stores the exact substring, a one-based prepared line and column, and a pinned source span. A tag does not resolve or replace an article’s evidence restrictions.

Update rules and review judgments together when the input release changes. The review file identifies the pinned snapshot and requires an entry for every primary article. Its Boolean judgments mean that a named label was reviewed as present or absent. Unspecified labels are outside the scores. Precision is true positives divided by predicted positives among the judged labels. Recall is true positives divided by expected positives in the same scope. This is a development-corpus spot check. Secondary categories are reviewed qualitatively against their source headings.

## Pilot review findings

The document type matched all 33 reviewed articles. The vocabulary produced 285 tags and nine secondary links. Review checked 138 tag and article pairs and found 104 true positives, 33 true negatives, one miss, and zero false positives. Every article had a document type, description, and upstream content type. [Per-article quality report](../reports/enrichment/cloudflare-pilot/report.md)

The missed tag is HTTP in the Cloudflare error-header reference. The reviewed article implies HTTP through response headers and an HTTPS curl example. The matching policy requires an explicit HTTP mention, so the implication remains a documented miss. The heading review also caught a certificate-authority rate limit that initially triggered a WAF link. The final WAF relationship uses explicit WAF or Security Events signals. The nine retained secondary links cite findings such as HTTP validation in the DCV guide, console logs in the mixed-content guide, and the HTTP 526 heading in the TLS article.

## Implementation and inputs

| File | Responsibility |
| --- | --- |
| [Pipeline config](../config/enrichment/cloudflare-pilot.json) | Selects the prepared input, isolated output paths, taxonomy, and optional review labels. |
| [Taxonomy](../config/enrichment/cloudflare-pilot.taxonomy.json) and [reference review](../config/enrichment/cloudflare-pilot.review.json) | Hold extraction choices and article-level review judgments independently. |
| [Enrichment command](../src/supportiq/data/enrichment.py) | Checks the prepared manifest, dataset, five reports, and pinned input links by SHA-256. Reconciles IDs, primary categories, licensing, source identities, and evidence restrictions before writing output. |
| [Rules](../src/supportiq/data/enrichment_rules.py) | Uses the existing Markdown parser for code and heading boundaries. Applies configured matching rules without executing examples. |
| [Versioned records](../src/supportiq/data/enrichment_models.py) | Carry the prepared article and validate each tag against its exact text location and pinned source span. |
| [Report builder](../src/supportiq/data/enrichment_report.py) | Computes scoped metrics, documents discrepancies, and records per-article predictions. |
| [Tests](../tests/test_enrichment.py) | Exercise false positives, schema and provenance failures, bundle integrity, scoring, and deterministic output without network access. |

The pipeline uses Python, the existing Markdown parser, and Pydantic. It adds no dependencies. Rules compile once per run, then work one article at a time. The output manifest identifies the prepared input, taxonomy and review by hash. It is written after the dataset and reports. Later readers must check every hash to detect a partially replaced working bundle. Atomic promotion and a tested rollback remain release prerequisites. [Stage 1.4 closeout](STAGE_1_4_CONTENT_REVIEW.md)

## Reproduce

Run from the repository root in PowerShell. The verified Stage 1.4 bundle and locked environment are the inputs.

```powershell
uv run --locked --offline python -m supportiq.data.enrichment --config config/enrichment/cloudflare-pilot.json
if ($LASTEXITCODE -ne 0) { throw 'Enrichment failed.' }
$paths = @('data/processed/enrichment/cloudflare-pilot', 'reports/enrichment/cloudflare-pilot')
$first = Get-ChildItem -Path $paths -File | Get-FileHash -Algorithm SHA256
uv run --locked --offline python -m supportiq.data.enrichment --config config/enrichment/cloudflare-pilot.json
if ($LASTEXITCODE -ne 0) { throw 'Enrichment failed.' }
$second = Get-ChildItem -Path $paths -File | Get-FileHash -Algorithm SHA256
if (Compare-Object $first $second -Property Path, Hash) { throw 'Enrichment output changed.' }
```

`--locked` requires the existing dependency lock. `--offline` keeps the run local. Two matching hash sets verify byte-for-byte consistency. The JSONL dataset and its manifest are under the ignored `data/processed/enrichment/cloudflare-pilot/` directory. [Metadata quality report](../reports/enrichment/cloudflare-pilot/report.md)

```powershell
$testTemp = Join-Path ([IO.Path]::GetTempPath()) ('supportiq-enrichment-' + [guid]::NewGuid().ToString('N'))
uv run --locked --offline pytest -p no:cacheprovider "--basetemp=$testTemp" tests/test_enrichment.py
```

The unique temporary directory avoids Windows pytest directory reuse. For full coverage, run the Stage 1.4 branch command against all enrolled modules and read branch destinations separately from the combined terminal figure. [Branch commands](STAGE_1_4_PREPROCESSING.md#reproduce-and-verify)
