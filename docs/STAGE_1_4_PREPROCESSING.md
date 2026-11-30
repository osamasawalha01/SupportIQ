# Stage 1.4 preprocessing

The offline build prepares the 33 primary articles in the pinned Cloudflare pilot. Its inputs are the Stage 1.2 acquisition and, when configured, the Stage 1.3 EDA summary for that acquisition. The raw snapshot is opened for reading and verified both before processing and before output replacement. The build runs on CPU.

## Read the implementation

| File | Engineering responsibility |
| --- | --- |
| [Build config](../config/preprocess/cloudflare-pilot.json) | Chooses the pinned selection, EDA baseline, output locations, and expansion limits. A future curated snapshot can use a separate config. |
| [Source parser](../src/supportiq/data/source_parse.py) | Decodes UTF-8, standardizes line endings, reads optional YAML front matter, and identifies protected code. PyYAML supplies a safe loader. Additional rules reject duplicate keys, aliases, anchors, and excessive nesting. markdown-it-py supplies CommonMark tokens with table support and HTML rendering disabled. Neither dependency is needed by the current domain schemas. |
| [MDX normalization](../src/supportiq/data/mdx_normalize.py) | Applies specific static rules for presentation wrappers, glossary links, dashboard links, captions, and API request attributes. Edits carry their original one-based source ranges. Markup and embedded examples stay inert throughout the build. |
| [Preprocessing command](../src/supportiq/data/preprocess.py) | Verifies pinned bytes and processes only verified source paths. Resolves literal partials recursively with cycle, depth, reference count, output line, and output byte limits. Checks preservation before publishing. |
| [Prepared contracts](../src/supportiq/data/preprocess_models.py) | Validates all six acquisition categories, attribution, pinned URLs, text SHA-256, and complete output line coverage. Uses the existing source file and span contracts. Existing Document, Chunk, and benchmark v1 records retain their contract and the original three-topic pilot policy. |
| [Report writer](../src/supportiq/data/preprocess_report.py) | Writes deterministic article-level quality metrics, dependency locators, and review dispositions. |
| [Acquisition verifier](../src/supportiq/data/acquire.py) | Returns the manifest bytes regenerated from the verified snapshot so preprocessing consumes trusted metadata directly. Existing verification usage still works. |

An output line identifies an original source file at the pinned commit, its SHA-256, and its inclusive line range. A range may cover several physical source lines when a component becomes a single block. Contiguous unchanged mappings are grouped. Partial lines point to the partial itself. The dependency ledger separately identifies the source call site. Read both to audit a quote that came from a shared partial.

Raw SHA-256 checks identify byte-exact duplicates. A second check compares normalized text hashes because differing authoring markup can yield identical text. The build retains provenance for all candidates. The raw EDA shingle comparison is included for context. Short repetitive syntax and overlapping troubleshooting topics can produce similar wording without implying duplicate evidence.

The preservation gate checks code text and ordering of primary Markdown headings, tables, warnings, fences, and recognized link destinations. Every output range must fall within a verified source body. Counts are computed over primary documents and their prepared output. They may increase due to embedded partials. Partial files and license files remain distinct from primary records.

## Review decisions

- The DNSSEC component carries a literal DELETE method and path template. The SSL encryption modes component carries a PATCH method and path template with a literal body and literal parameter object. The build preserves those inputs with source ranges. The Cloudflare site's generated client examples stay outside the prepared text. Treat the retained API content as documentation to verify alongside its article prose.
- Markdown image captions remain at their source positions. The Stream component contributes its title and the inventory records the asset identifiers. Screenshot pixels, video, thumbnails, and generated directory navigation are outside the working dataset. Review the published source if an image or video is required to understand a support step.
- The HSTS HTML table retains its original rows, cell values, and inline markup. It stays inert in this pipeline. A future renderer must keep raw HTML disabled or apply its own approved sanitization before displaying prepared text.
- Keep all four byte-size outliers. The uncached-response guide covers distinct bypass and cache eligibility checks. Pending nameservers covers delegation and verification scenarios. The DCV troubleshooting guide covers distinct validation methods and failure modes. The general troubleshooting guide provides platform-specific steps for collecting evidence. Their length alone is insufficient grounds for removal.
- The article-level report records automated evidence checks and review flags for all 33 articles. The closeout comparison documents semantic preservation and residual human review separately. [Semantic review](STAGE_1_4_CONTENT_REVIEW.md)

## Reproduce and verify

Use PowerShell from the repository root. The Windows user who owns the raw snapshot must be able to read it. The build and tests run without network access after the virtual environment is synchronized.

```powershell
uv sync --locked --no-python-downloads
uv run --locked --offline python -m supportiq.data.preprocess --config config/preprocess/cloudflare-pilot.json
uv run --locked --offline python -m supportiq.data.acquire --selection data/manifests/cloudflare-pilot.selection.json --verify
uv run --locked --offline ruff check .
uv run --locked --offline ruff format --check .
uv lock --check --offline
```

The separate `--verify` command checks raw bytes and acquisition metadata regardless of preprocessing results. The build prints the path to the local documents. Its manifest includes the input manifest hash, settings, parser versions, dataset hash, and license notice paths. The generated dataset is excluded from Git. [Review report and ledgers](../reports/preprocessing/cloudflare-pilot/quality.md)

```powershell
$testTemp = Join-Path ([IO.Path]::GetTempPath()) ('supportiq-pytest-' + [guid]::NewGuid().ToString('N'))
$coveragePath = Join-Path ([IO.Path]::GetTempPath()) 'supportiq-stage-1-4-coverage.json'
uv run --locked --offline pytest -p no:cacheprovider "--basetemp=$testTemp" --cov=supportiq.schemas --cov=supportiq.data --cov-branch --cov-report=term-missing "--cov-report=json:$coveragePath"
if ($LASTEXITCODE -ne 0) { throw 'Tests failed.' }
@'
import json
import sys
from pathlib import Path

coverage = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
counts = coverage["totals"]
if not coverage["meta"]["branch_coverage"] or not counts["num_branches"]:
    raise SystemExit("Expected branch coverage counts.")
statement_rate = counts["covered_lines"] / counts["num_statements"]
branch_rate = counts["covered_branches"] / counts["num_branches"]
print(f"Statement coverage {statement_rate:.2%}. Branch coverage {branch_rate:.2%}.")
if branch_rate < 0.85:
    raise SystemExit("Branch coverage is below the 85% minimum.")
'@ | uv run --locked --offline python - $coveragePath
if ($LASTEXITCODE -ne 0) { throw 'Coverage gate failed.' }
```

Branch coverage measures exercised decision destinations independently of executed statements. The test suite checks parser safety, malformed inputs, nested provenance, limits, integrity failures, and deterministic export behavior. A unique pytest temporary directory avoids the Windows permission problem documented in the README.

## Review gate

These exports are local working artifacts. The manifest is published last and binds the dataset, review input, and every generated report by SHA-256. Readers must verify the hashes before accepting any bundle. An interruption can leave mixed files, which a checksum comparison detects. Before publishing the expanded retrieval-ready corpus, implement atomic bundle promotion, preserve the previous verified release, and demonstrate rollback after an interrupted promotion. The prepared records carry restrictions for source claims that need additional evidence. [Evidence and release requirements](STAGE_1_4_CONTENT_REVIEW.md)

Cloudflare and contributors retain attribution for the source documentation. The acquisition manifest binds the documentation license and pinned notices. The prepared artifacts record the transformations applied to that material. [Pinned licensing notice](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/README.md#license-and-legal-notices)
