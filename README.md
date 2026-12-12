# SupportIQ

[![CI status](https://github.com/osamasawalha01/SupportIQ/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/osamasawalha01/SupportIQ/actions/workflows/ci.yml)

SupportIQ is a local-first Arabic–English technical support workspace grounded in official Cloudflare documentation. It retrieves source-mapped evidence for DNS, SSL/TLS, HTTP and origin, caching, security, and general diagnostics. Generated answers are disabled in the supported product. Start with the [current project state](docs/PROJECT_STATE.md) or the [session handover](docs/HANDOVER.md).

[Windows reviewer quickstart](QUICKSTART.md) · [Bilingual no-install walkthrough](docs/PORTFOLIO_WALKTHROUGH.md)

## Implemented

- **Versioned corpus.** Pinned Cloudflare MDX, reviewed textual dependencies, validated releases and rollback, and 1,243 structure-aware chunks from 152 articles. Chunks keep canonical URLs, source ranges, and evidence restrictions.
- **Multilingual retrieval.** BM25 and local Qdrant dense search were evaluated separately and with reciprocal rank fusion. The selected configuration uses BM25 + Qwen3-Embedding-0.6B.
- **Reproducible evaluation.** The synthetic development benchmark has 60 scenarios in 48 families, with English, Modern Standard Arabic, Jordanian Arabic, and mixed Arabic–English formulations. Pinned source passages support scoring, and a local SQLite-backed MLflow ledger records aggregate runs.
- **Local evidence workspace.** React and FastAPI provide bilingual search, ranked excerpts, pinned citations, and capability-scoped feedback. Streamlit provides a fallback. The evidence path runs with Ollama stopped. [React setup and verification](docs/STAGE_5_2_EVIDENCE_WEB.md) · [Streamlit runbook](docs/STAGE_3_4_EVIDENCE_MVP.md)
- **Optional PostgreSQL feedback.** Stage 4.3 verified structured bilingual feedback, short-lived capabilities, scoped retention and deletion, and evidence search during a database outage. PostgreSQL is opt-in. In the accepted Windows trial of 30 synthetic search and feedback pairs, warm HTTP p95 was 207.61 ms for evidence and 27.16 ms for feedback. [Runbook and closeout](docs/STAGE_4_3_FEEDBACK.md#stage-43-closeout)
- **Owner-only knowledge-gap review.** Deterministic buckets group related support signals for inspection. The owner can explicitly merge confirmed incidents and must attach a reproducible case and verified source before confirming a corpus gap. Review work stays outside the evidence search path. [Review workflow and verification](docs/STAGE_4_4_PHASE_3.md)
- **Bilingual AI quality dashboard.** Four owner-only React pages present verified retrieval, corpus, and experiment receipts alongside privacy-protected weekly operational aggregates. The CPU dashboard runs independently of evidence search and supports historical views with PostgreSQL disabled. [React setup and acceptance](docs/STAGE_5_3_OWNER_WEB.md) · [Streamlit fallback](docs/STAGE_4_5_PHASE_3.md)
- **Accepted end-to-end evidence workflow.** Stage 4 used frozen retrieval results with the real APIs and disposable PostgreSQL to verify citation provenance, secure feedback, owner review, dashboard suppression, and recovery after a restore. Earlier live retrieval measurements remain the performance baseline. [Stage 4 closeout](docs/STAGE_4_6_ACCEPTANCE.md)
- **Optional local observability.** Bounded logs record redacted request outcomes, latency, worker saturation, and server-issued feedback grant outcomes. Browser receipt requires separate client-side evidence. [Observability runbook](docs/STAGE_5_4_OBSERVABILITY.md)
- **Verified native Windows release.** The locked local release has reproducible packaging, independently verified manifest and archive checksums, and separate app, corpus, and database recovery procedures. [Deployment runbook](docs/STAGE_5_5_NATIVE_RELEASE.md) · [Release identity and verification](docs/VERIFICATION_INDEX.md#stage-55-final-release)

[Architecture and boundaries](docs/ARCHITECTURE.md) · [Corpus releases](docs/STAGE_1_7_4_RELEASES.md) · [Development benchmark](reports/benchmark/development-v2/quality.md)

The React workspace supports Arabic RTL and isolates mixed-direction identifiers in evidence and dashboard views. [Frontend toolchain](docs/STAGE_5_1_FRONTEND.md)

## Architecture

```mermaid
flowchart LR
    MDX["Pinned Cloudflare MDX"] --> PREP["Verify, parse, chunk"]
    PREP --> RELEASE["Versioned release and provenance"]
    RELEASE --> BM25["BM25"]
    RELEASE --> DENSE["Qwen3 embeddings and local Qdrant"]
    QUERY["Arabic–English query"] --> BM25
    QUERY --> DENSE
    BM25 --> RRF["Reciprocal rank fusion"]
    DENSE --> RRF
    RRF --> PACK["Evidence packing"]
    PACK --> EVAL["Development evidence scoring"]
    BENCH["Development benchmark and gold passages"] --> EVAL
    EVAL --> LEDGER["Local MLflow ledger"]
```

Gold evidence is used only for evaluation. Retrieval consumes the query and verified corpus, and packing consumes ranked chunks and the configured budget.

## Development retrieval results

| Configuration | All required evidence packed / 120 | Multi-document / 48 |
| --- | ---: | ---: |
| BM25 | 84 (70.0%) | 25 |
| BGE-M3 | 81 (67.5%) | 23 |
| Qwen3-Embedding-0.6B | 78 (65.0%) | 18 |
| BM25 + BGE-M3 | 88 (73.3%) | 26 |
| **BM25 + Qwen3-Embedding-0.6B** | **93 (77.5%)** | **26** |

The Stage 2 selection run used equal-weight RRF with `k=60`, 20 candidates per branch, 20 fused results, and rank-order packing under 2,000 estimated tokens. Its warm retrieval p95 was 123.68 ms on an RTX 3060 Laptop GPU. It covered 24/30 English, 23/30 Modern Standard Arabic, 22/30 Jordanian Arabic, and 24/30 mixed formulations. Stage 4.1 promoted the 3,000-token packing profile after separate runtime acceptance.

Packed evidence coverage measures whether the context contains all required reference evidence. The evaluation scored the 120 answerable formulations from 240 paired development queries. Downstream answer and citation quality were measured separately on a smaller development sample. [Selected configuration](config/retrieval/cloudflare-selected.json) · [Comparison and methods](docs/STAGE_2_4_RETRIEVAL_SELECTION.md) · [Machine-readable results](reports/retrieval/cloudflare-selection/comparison.json)

The controlled BGE reranker trial kept the candidate pools and context budget fixed within each depth. Reranking recovered five original packing misses, but packed evidence fell to 89/120 at depth 20 and 90/120 at depth 30. The depth-30 arm reached 27/48 on multi-document queries. Neither reranked arm met the overall, multi-document, or language gate, so SupportIQ retained the simpler configuration. [Reranker results and failure analysis](docs/STAGE_2_RERANKER_EXPERIMENT.md)

Stage 3.3 compared three independent changes across all 240 development formulations. Multilingual expansion left coverage unchanged. Decomposition reached 94/120 overall and 27/48 multi-document, short of the 96/120 and 29/48 targets. Native-cost packing traded one mixed-language gain for one Jordanian Arabic loss. All three passed the one-second warm p95 gate. SupportIQ retains the committed BM25 + Qwen3 configuration. [Stage 3.3 results and reproduction](docs/STAGE_3_3_RETRIEVAL_VARIANTS.md)

## Run the CPU checks

From a fresh checkout with uv installed, use the same locked Python 3.12.12 environment as the [CI workflow](.github/workflows/ci.yml).

```sh
uv sync --locked --python 3.12.12 --group dev --extra workflow --extra api --extra ui
uv run --locked --offline --no-sync ruff check .
uv run --locked --offline --no-sync ruff format --check .
uv run --locked --offline --no-sync python -m pytest -q -rs --cov=supportiq --cov-branch --cov-report=term --cov-report=json:coverage.json
uv run --locked --offline --no-sync python scripts/check_branch_coverage.py coverage.json
```

The CPU job uses tracked fixtures and synthetic data. It needs no GPU, model downloads, external API keys, private benchmark, or generated corpus. The checker uses covered branch destinations divided by total branch destinations and enforces the 85% aggregate and enrolled gates, plus the existing schema gate. Optional native PostgreSQL and Qdrant integration tests have separate local procedures. [PostgreSQL verification](docs/STAGE_4_3_PERSISTENCE.md#installation-and-verification-on-windows)

On Windows, if pytest cannot reuse its temporary directory, add a fresh `--basetemp` path:

```powershell
$testTemp = Join-Path ([IO.Path]::GetTempPath()) ('supportiq-pytest-' + [guid]::NewGuid().ToString('N'))
uv run --locked --offline --no-sync python -m pytest -q -rs "--basetemp=$testTemp"
```

## Reproduce the local experiments

1. Acquire the pinned public corpus and build a verified release. [Acquisition and expansion](docs/STAGE_1_7_2_EXPANDED_ACQUISITION_EDA.md) · [Processing](docs/STAGE_1_7_3_EXPANDED_PROCESSING.md) · [Release build and verification](docs/STAGE_1_7_4_RELEASES.md)
2. Run the lexical baseline on CPU. Provision the optional local model assets separately to reproduce GPU embeddings and live retrieval. [BM25](docs/STAGE_2_1_BM25.md) · [Dense indexing and GPU checks](docs/STAGE_2_2_DENSE.md) · [Hybrid retrieval](docs/STAGE_2_3_HYBRID.md)
3. Replay and compare rankings, or import the measured aggregate runs into local MLflow. [Selection and replay](docs/STAGE_2_4_RETRIEVAL_SELECTION.md) · [Local reranker and Ollama sizing checks](docs/STAGE_2_RERANKER_EXPERIMENT.md)

Initial setup may download Python, packages, or the public corpus. Model downloads are optional. Experimental execution uses verified local assets and public development data.

## Limitations and next stage

- Held-out evaluation is deferred and independent review of the development benchmark remains pending. The four language variants are paired observations.
- The evidence-first MVP defaults to 3,000 estimated tokens after Stage 4.1 runtime acceptance. The fixed-ranking development replay reached 99/120 overall and 30/48 multi-document, up from 93/120 and 26/48 at 2,000, with no net language regression. The 2,000-token profile remains available for rollback. [Runtime acceptance and rollback](docs/STAGE_4_1_RETRIEVAL_RUNTIME.md)
- Local generation, controlled synthesis, and the opt-in Groq study missed their quality gates. The local MVP displays verified evidence with generated answers disabled. Grounded answers and safe streaming remain deferred. [Feasibility results and reproduction](docs/STAGE_3_5_CLOSEOUT.md#experiment-records)
- Stage 4.2 reproduced retrieval coverage across all 240 development formulations and prepared blind materials for seven priority cases. Independent human adjudication remains pending. Evidence availability records retrieval output. Answerability still requires sufficient evidence for the question. [Evaluation and reviewer procedures](docs/STAGE_4_2_DEVELOPMENT_EVALUATION.md)
- A metadata-based merge candidate reached 46.15% precision on the frozen synthetic acceptance split, below the 90% gate. Incident merging requires owner authorization. [Merge evaluation](docs/STAGE_4_4_PHASE_2.md)
- The native release supports one active evidence search. In a disconnected two-client trial, 30 of 60 attempts succeeded and 30 returned explicit busy responses. The trial measured evidence search on one workstation. Concurrent feedback and dashboard capacity, collaborative access, and manual bilingual screen-reader verification remain open. The network gate and Python audit hook do not trace arbitrary native-library traffic. [Native release acceptance](docs/STAGE_5_5_NATIVE_RELEASE.md#acceptance-evidence)
- The optional owner DNS/TLS implementation passed disconnected synthetic acceptance. A separate ETW run qualified TCP and UDP observation over IPv4 and IPv6 loopback. Live acceptance is deferred until an independently verified, isolated default-deny network is available. Diagnostics are disabled by default. [Stage 6 closeout](docs/STAGE_6_4_NATIVE_ACCEPTANCE.md) · [Security boundaries](docs/SECURITY.md)

[Requirements](docs/REQUIREMENTS.md) · [Roadmap](docs/ROADMAP.md) · [Engineering decisions](docs/DECISIONS.md) · [Engineering history](docs/ENGINEERING_LOG.md) · [Verification index](docs/VERIFICATION_INDEX.md)

## License

SupportIQ’s original code is licensed under [MIT](LICENSE). Cloudflare material and optional models retain their upstream terms. [Third-party notices](THIRD_PARTY_NOTICES.md)
