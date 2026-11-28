# SupportIQ

SupportIQ is a portfolio project for an Arabic–English technical support copilot. Its first scope is Cloudflare DNS, SSL/TLS, and HTTP troubleshooting. The planned copilot will cite official documentation, ask a focused question when details are missing, and explain when the available evidence cannot support an answer.

The project will start with approximately 30 curated Cloudflare MDX articles and a pilot benchmark of 30 manually verified support scenarios. Each scenario will have English, Modern Standard Arabic, Jordanian Arabic, and mixed Arabic–English prompts. Assign all four variants together to one partition, with 20 development and 10 held-out scenario groups. This prevents translation variants from leaking across the split. We will expand and verify the benchmark before making production-quality claims. [Cloudflare Developer Documentation source](https://github.com/cloudflare/cloudflare-docs)

## Project status

The project owner verified Python 3.12.12 and the local virtual environment in PowerShell. The [Stage 1 implementation plan](docs/ROADMAP.md#stage-1-implementation-plan) is approved, beginning with project structure, dependencies, schemas, and tests. Document acquisition and preprocessing follow Stage 1.1 review and approval.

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

Pydantic is the runtime dependency for typed validation and JSON serialization. Use `model_validate` to validate a Python dictionary, `model_validate_json` for JSON input, and `model_json_schema` to inspect the generated field contract. Python validators also check relationships such as line range order. The development group contains pytest and Ruff. uv's build backend installs the package from `src/supportiq` so tests import it the same way as other Python code. [Pydantic validators](https://pydantic.dev/docs/validation/latest/concepts/validators/) · [uv build backend](https://docs.astral.sh/uv/concepts/build-backend/)

| Module | What to look for |
| --- | --- |
| [Shared schema types](src/supportiq/schemas/_common.py) | Required record versions, reusable identifiers and hashes, topic labels, and validation that preserves text formatting. |
| [Corpus contracts](src/supportiq/schemas/corpus.py) | Metadata, articles, and chunks. A source span identifies a file at a specific commit and records its byte hash and inclusive line range. |
| [Benchmark contracts](src/supportiq/schemas/benchmark.py) | One split per scenario, four required prompts, and rubric fields selected by the expected outcome. `validate_pilot()` checks the approved split and outcome counts while the general dataset contract supports expansion. |
| [Corpus tests](tests/test_corpus_schemas.py) and [benchmark tests](tests/test_benchmark_schemas.py) | Valid JSON round trips and rejection of malformed inputs, including split assignments within individual prompt variants. |

## Planned stack

| Area | Technologies |
| --- | --- |
| Data and language | Python 3.12, uv, official Cloudflare MDX |
| Embeddings and search | PyTorch, FlagEmbedding, BGE-M3 benchmarked against Qwen3-Embedding-0.6B, Qdrant, BM25, hybrid retrieval, optional BGE-Reranker-v2-M3 |
| Local answering | Ollama with Qwen3.5-4B, LangChain, LangGraph |
| API and persistence | FastAPI, Pydantic, PostgreSQL |
| Evaluation and tooling | MLflow, pytest, Ruff |
| UI and operations | Streamlit initially, React and TypeScript later, Docker Compose, GitHub Actions |
| Future diagnostics | Read-only DNS and SSL/TLS checks via MCP |

Core workflows will run locally with free components and without external LLM API keys. Model quality, resource use, and retrieval configuration will be measured during the relevant stages.

## Project documents

- [Repository working guide](AGENTS.md)
- [Architecture and data boundaries](docs/ARCHITECTURE.md)
- [Roadmap, Stage 1 plan, and acceptance criteria](docs/ROADMAP.md)
- [Decisions and open questions](docs/DECISIONS.md)

Cloudflare documentation is generally licensed under CC BY 4.0, with exceptions noted upstream. Corpus releases will preserve attribution and identify transformations. [Cloudflare licensing notices](https://github.com/cloudflare/cloudflare-docs#license-and-legal-notices)
