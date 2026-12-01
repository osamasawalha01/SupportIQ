# SupportIQ

SupportIQ is a portfolio project for an Arabic–English technical support copilot. Its first scope is Cloudflare DNS, SSL/TLS, and HTTP troubleshooting. The planned copilot will cite official documentation, ask a focused question when details are missing, and explain when the available evidence cannot support an answer.

The project will validate the data pipeline on 33 primary Cloudflare MDX articles across six categories, then curate approximately 150 articles for retrieval experiments. The original benchmark pilot has 30 scenarios with a 20/10 development and held-out split. The expanded benchmark will have 100 scenarios with a 60/40 split. Keep each scenario's English, Modern Standard Arabic, Jordanian Arabic, and mixed Arabic–English prompts together, and require human review before making benchmark claims. [Cloudflare Developer Documentation source](https://github.com/cloudflare/cloudflare-docs)

## Project status

The project owner verified Python 3.12.12 and the local virtual environment in PowerShell. Acquisition and EDA are committed for the verified 33-article pilot. Stage 1.4 prepares reviewable documents from that same snapshot. [Stage 1 plan](docs/ROADMAP.md#stage-1-implementation-plan)

From PowerShell at the repository root, these read-only commands check the scaffold and local tools.

```powershell
git status --short --branch
uv --version
.\.venv\Scripts\python.exe --version
```

`git status` shows the branch and working-tree changes. `uv --version` identifies the installed uv executable. The final command checks which Python version the existing virtual environment can launch without synchronizing dependencies.

## Stage 1.1 schema checks

From PowerShell at the repository root, run the following commands.

```powershell
uv sync --locked --no-python-downloads
uv run --locked pytest
uv run --locked ruff check .
uv run --locked ruff format --check .
```

`uv sync` installs the locked project and development tools into `.venv` using the existing Python. `--locked` makes a stale lockfile an error. `pytest` runs the schema tests with synthetic records. The Ruff commands check lint rules and formatting. [uv locking and syncing](https://docs.astral.sh/uv/concepts/projects/sync/)

If pytest reports a Windows permission error while opening or clearing its temporary directory, give this run a fresh path under the current user's temp directory.

```powershell
$testTemp = Join-Path ([IO.Path]::GetTempPath()) ('supportiq-pytest-' + [guid]::NewGuid().ToString('N'))
uv run --locked pytest "--basetemp=$testTemp"
```

Use a new path for every run. pytest clears the directory supplied to `--basetemp`, so keep it dedicated to that run. This preserves the existing filesystem permissions. [pytest temporary directory configuration](https://docs.pytest.org/en/stable/how-to/tmp_path.html#temporary-directory-location-and-retention)

Pydantic is the runtime dependency for typed validation and JSON serialization. Use `model_validate` to validate a Python dictionary, `model_validate_json` for JSON input, and `model_json_schema` to inspect the generated field contract. Python validators also check relationships such as line range order. The development group contains pytest, pytest-cov, and Ruff. uv's build backend installs the package from `src/supportiq` so tests import it the same way as other Python code. [Pydantic validators](https://pydantic.dev/docs/validation/latest/concepts/validators/) · [uv build backend](https://docs.astral.sh/uv/concepts/build-backend/)

### Statement and branch coverage

Run the schema suite with instrumentation and check the branch floor from the JSON counts. Statement coverage shows which executable lines ran. Branch coverage also shows which destinations from decisions were reached. The initial minimum is 85% of branch destinations in `supportiq.schemas`. The coverage terminal total combines statements and branches. [Coverage.py branch measurement](https://coverage.readthedocs.io/en/latest/branch.html)

```powershell
$reportPath = Join-Path ([IO.Path]::GetTempPath()) 'supportiq-schema-coverage.json'
uv run --locked pytest --cov=supportiq.schemas --cov-branch --cov-report=term-missing "--cov-report=json:$reportPath"
if ($LASTEXITCODE -ne 0) { throw 'Schema tests failed.' }

@'
import json
import sys
from pathlib import Path

report = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
counts = report["totals"]
if not report["meta"]["branch_coverage"] or not counts["num_branches"]:
    raise SystemExit("Expected branch coverage measurements.")
branch_rate = counts["covered_branches"] / counts["num_branches"]
print(f"Schema branch coverage: {branch_rate:.2%}")
if branch_rate < 0.85:
    raise SystemExit("Schema branch coverage is below 85%.")
'@ | uv run --locked python - $reportPath
if ($LASTEXITCODE -ne 0) { throw 'Schema branch coverage gate failed.' }
```

| Module | What to look for |
| --- | --- |
| [Shared schema types](src/supportiq/schemas/_common.py) | Required record versions, reusable identifiers and hashes, topic labels, and validation that preserves text formatting. |
| [Corpus contracts](src/supportiq/schemas/corpus.py) | Metadata, articles, and chunks. A source span identifies a file at a specific commit and records its byte hash and inclusive line range. |
| [Benchmark contracts](src/supportiq/schemas/benchmark.py) | One split per scenario, four required prompts, and rubric fields selected by the expected outcome. `validate_pilot()` checks the approved split and outcome counts while the general dataset contract supports expansion. |
| [Corpus tests](tests/test_corpus_schemas.py) and [benchmark tests](tests/test_benchmark_schemas.py) | Valid JSON round trips and rejection of malformed inputs, including split assignments within individual prompt variants. |

## Verify the Stage 1.2 snapshot

From the repository root, use the acquisition command to capture the approved selection and the verification command to check the resulting files offline.

```powershell
uv run --locked python -m supportiq.data.acquire --selection data/manifests/cloudflare-pilot.selection.json
uv run --locked python -m supportiq.data.acquire --selection data/manifests/cloudflare-pilot.selection.json --verify
```

The selection describes the permitted paths, exact upstream Git identities, and byte lengths. A new acquisition downloads those bytes, checks each Git blob ID and published route, and records an independent SHA-256. A repeat acquisition validates and reuses the existing snapshot. `--verify` checks the snapshot and exported artifacts without network access. The acquisition report records file counts, licenses, and MDX components for review. [Selection and acquisition details](docs/STAGE_1_2_ACQUISITION.md) · [Corpus manifest](data/manifests/cloudflare-pilot.corpus.json) · [Acquisition report](docs/CLOUDFLARE_PILOT_ACQUISITION_REPORT.md)

## Run the Stage 1.3 EDA

Run from the repository root using the Windows account that owns the raw snapshot.

```powershell
uv sync --locked --no-python-downloads
uv run --locked --offline python -m supportiq.data.eda --config config/eda/cloudflare-pilot.json
```

`uv sync --locked` installs the tested development environment. The EDA command verifies the acquisition, profiles its pinned sources offline, and verifies the raw files again before exporting to `reports/eda/cloudflare-pilot/`. Pandas computes grouped statistics and quantiles. Matplotlib renders the PNGs without opening a window. The config controls the selection, output directory, similarity and outlier thresholds, and lexical rules. [EDA config](config/eda/cloudflare-pilot.json) · [EDA report](reports/eda/cloudflare-pilot/report.md)

The output includes `documents.jsonl` for per-article and per-partial measurements and `summary.json` for machine-readable totals. License files contribute to archive verification and byte totals. Shared partials are counted once in their own role. Token estimates are character-based sizing proxies. Keyword matches and near-duplicate scores are leads for review. [Summary metrics](reports/eda/cloudflare-pilot/summary.json)

## Run Stage 1.4 preprocessing

From the repository root, use the Windows account that owns the verified raw snapshot.

```powershell
uv sync --locked --no-python-downloads
uv run --locked --offline python -m supportiq.data.preprocess --config config/preprocess/cloudflare-pilot.json
```

The command verifies the raw snapshot, builds source-mapped documents offline, and checks the snapshot again before exporting. It writes `documents.jsonl` and a checksum manifest to `data/processed/cloudflare-pilot/`. The report directory contains the quality summary, the dependency and unresolved-content ledgers, and one preservation record per primary article. [Build config](config/preprocess/cloudflare-pilot.json) · [Quality report](reports/preprocessing/cloudflare-pilot/quality.md)

To verify reproducibility, run the builder twice with the same config and compare hashes for both output directories. Matching filenames and hashes mean both file sets contain the same bytes.

```powershell
$preprocessPaths = @('data/processed/cloudflare-pilot', 'reports/preprocessing/cloudflare-pilot')
$first = Get-ChildItem -Path $preprocessPaths -File | Get-FileHash -Algorithm SHA256
uv run --locked --offline python -m supportiq.data.preprocess --config config/preprocess/cloudflare-pilot.json
if ($LASTEXITCODE -ne 0) { throw 'Preprocessing failed.' }
$second = Get-ChildItem -Path $preprocessPaths -File | Get-FileHash -Algorithm SHA256
$differences = Compare-Object $first $second -Property Path, Hash
if ($differences) { $differences; throw 'Artifact hashes differ.' }
```

Stage 1.4 uses PyYAML's safe loader with extra checks for duplicate keys, anchors, aliases, and excessive nesting. The CommonMark parser in markdown-it-py supplies fenced code, headings, tables, and link tokens with HTML rendering disabled. MDX conversion uses explicit source-mapped rules, and the dependency resolver expands only literal partials declared in the verified snapshot. [Implementation notes and check commands](docs/STAGE_1_4_PREPROCESSING.md)

## Run Stage 1.5 enrichment

```powershell
uv run --locked --offline python -m supportiq.data.enrichment --config config/enrichment/cloudflare-pilot.json
```

The command verifies the prepared bundle and adds source-mapped metadata in a separate output directory. The taxonomy defines which terms qualify, and the reference review defines the scope of the reported precision and recall. [Taxonomy and reproducibility](docs/STAGE_1_5_ENRICHMENT.md) · [Pilot quality report](reports/enrichment/cloudflare-pilot/report.md)

## Run Stage 1.6 chunking

```powershell
uv run --locked --offline python -m supportiq.data.chunking --config config/chunking/cloudflare-pilot.json
```

The build validates the enriched articles and writes exact, source-mapped excerpts into a separate JSONL dataset. [Chunking design and reproducibility](docs/STAGE_1_6_CHUNKING.md) · [Pilot quality report](reports/chunking/cloudflare-pilot/report.md)

## Build and verify a corpus release candidate

```powershell
uv run --locked --offline python -m supportiq.data.release --config config/release/cloudflare-expanded.json build
```

Run from the repository root with an account that can read the verified raw snapshot. The command stages a content-addressed candidate in the ignored release registry and prints the article change report as JSON. The candidate stays inactive until an explicit, reviewed activation. [Release design, verification, and rollback guide](docs/STAGE_1_7_4_RELEASES.md)

## Planned stack

| Area | Technologies |
| --- | --- |
| Data and language | Python 3.12, uv, official Cloudflare MDX |
| Embeddings and search | PyTorch, FlagEmbedding, BGE-M3 benchmarked against Qwen3-Embedding-0.6B, Qdrant, BM25, hybrid retrieval, optional BGE-Reranker-v2-M3 |
| Local answering | Ollama with Qwen3.5-4B, LangChain, LangGraph |
| API and persistence | FastAPI, Pydantic, PostgreSQL |
| Evaluation and tooling | MLflow, pytest, pytest-cov, Ruff |
| UI and operations | Streamlit initially, React and TypeScript later, Docker Compose, GitHub Actions |
| Future diagnostics | Read-only DNS and SSL/TLS checks via MCP |

Core workflows will run locally with free components and without external LLM API keys. Model quality, resource use, and retrieval configuration will be measured during the relevant stages.

## Project documents

- [Repository working guide](AGENTS.md)
- [Architecture and data boundaries](docs/ARCHITECTURE.md)
- [Roadmap, Stage 1 plan, and acceptance criteria](docs/ROADMAP.md)
- [Revised 33-article acquisition proposal](docs/STAGE_1_2_ACQUISITION.md)
- [Decisions and open questions](docs/DECISIONS.md)

Cloudflare documentation is generally licensed under CC BY 4.0, with exceptions noted upstream. Corpus releases will preserve attribution and identify transformations. [Cloudflare licensing notices](https://github.com/cloudflare/cloudflare-docs#license-and-legal-notices)
