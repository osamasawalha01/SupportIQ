# Stage 3.4 evidence-first local MVP

SupportIQ exposes ranked excerpts from the verified Cloudflare corpus. The browser displays the document excerpt and source links so the reader can check them. The service has no generation endpoint. The Stage 3.4 comparison below used BM25 + Qwen3, equal-weight RRF, depth 20, and the 2,000-estimated-token packing budget. Stage 4.1 promoted the 3,000-token default. [Runtime acceptance and rollback](STAGE_4_1_RETRIEVAL_RUNTIME.md)

## API

| Endpoint | Result |
| --- | --- |
| `POST /v1/evidence/search` | Send JSON with a single `query` string. The server checks a 32 KiB body limit before JSON parsing, accepts at most 2,000 Unicode characters, and uses the original query. |
| `GET /health/live` | Reports that the API process is serving. |
| `GET /health/ready` | Reports the verified release ID or HTTP 503. Verification and a warm-up run before the first ready response. |
| `GET /openapi.json` | Local schema for client integration. |

Successful searches return `status`, `request_id`, `release_id`, `retrieval_ms`, and ordered `evidence`. Each evidence item carries its issued ID, original fused rank, document and chunk IDs, title, headings, excerpt, canonical Cloudflare URL, pinned source checksums and line ranges, attribution, and license. The API omits restricted evidence that requires a verified complement. The UI escapes text and derives pinned GitHub links from the validated source ranges.

HTTP 200 with `no_eligible_evidence` means the search found no eligible excerpts. It does not classify the question. Error bodies carry only a stable `code` and a `request_id`.

| HTTP status | Meaning |
| --- | --- |
| 413 / 415 / 422 | Body limit, unsupported media or encoding, or invalid request |
| 503 | Startup unavailable, busy worker, or retriever failure |
| 504 | Body read or retrieval deadline |
| 500 | Internal or evidence integrity failure |

The API and UI bind to loopback. A single worker thread owns the model and Qdrant index from startup through shutdown. A five-second response deadline does not cancel a native CUDA operation. The worker stays occupied until that operation finishes and rejects overlapping searches. Logs contain request outcome, evidence count, timing, and release identity. Query text, excerpts, and provider exceptions are excluded from those events. The current trust boundary is the local machine and the configured public corpus.

## Install and start

From the repository root, use Python 3.12.12 and uv. Prepare the verified active release and selected local index using the existing release and dense retrieval runbooks. The API verifies existing artifacts and warms the encoder during startup. A first startup can take over a minute on the measured laptop. Missing or incorrect local artifacts leave readiness unavailable. Restart after resolving the local configuration. [Release setup](STAGE_1_7_4_RELEASES.md) · [Dense index setup](STAGE_2_2_DENSE.md)

In the API terminal, synchronize the API extra into the existing dense environment. Run the sync only when setting up or changing the locked environment.

```powershell
$env:UV_PROJECT_ENVIRONMENT = 'data/processed/retrieval/.venv-dense'
uv sync --locked --python 3.12.12 --extra dense --extra api
uv run --locked --offline --no-sync python -B -m supportiq.evidence_api
```

In a separate PowerShell terminal without the dense environment override, synchronize the UI extra into the standard environment.

```powershell
uv sync --locked --python 3.12.12 --extra ui --extra api --extra workflow --group dev
uv run --locked --offline --no-sync streamlit run src/supportiq/evidence_ui.py --server.address 127.0.0.1 --server.headless true --server.fileWatcherType none --browser.gatherUsageStats false
```

Open the UI at `http://127.0.0.1:8501`. Check the API with `Invoke-RestMethod http://127.0.0.1:8000/health/ready`. Stop each process with Ctrl+C in its terminal. Initial package and corpus provisioning can require internet access. The startup commands use local artifacts. Ollama can stay stopped.

## Verification

Use the existing CPU CI command with the `api`, `ui`, and `workflow` extras. The lock pins FastAPI 0.165.0, Uvicorn 0.55.0, Streamlit 1.68.0, and httpx2 2.17.0 for the Starlette test client. Tests use a synthetic scope, provider fixtures, FastAPI lifespan tests, and Streamlit AppTest. A delayed provider test verifies that a timed-out request holds the only worker until its native call returns. Fixtures also cover oversized and streamed bodies, invalid citation URLs, restricted passages, redacted errors, and both interface languages.

Run the 30-query latency probe with an already-ready local API. The probe writes a compact aggregate and keeps test query text out of the output.

```powershell
New-Item -ItemType Directory -Force 'data/processed/stage3.4' | Out-Null
uv run --locked --offline --no-sync python -B scripts/profile_evidence_mvp.py data/processed/stage3.4/profile.json
```

The Windows RTX 3060 Laptop GPU run completed 30 of 30 serial requests with Ollama stopped. It covered 8 English, 8 MSA, 7 Jordanian Arabic, and 7 mixed requests. The 29 warm requests measured 85.27 ms HTTP p50 and 148.29 ms p95 against the one-second goal. Retrieval alone measured 145.23 ms p95. The first measured request after startup warm-up took 163.77 ms. Server startup and warm-up took 110.25 seconds. Sampled board VRAM peaked at 1,293 MiB, and the API process peak working set was 3.10 GiB. Four separate language spot checks matched the committed eligible evidence IDs and original fused ranks. The API shut down gracefully, reopened the existing index, and reported the same ready release after restart. [Aggregate profile](../reports/mvp/evidence-local/summary.json)

The CPU suite passed 703 tests with five optional Qdrant skips. Pure branch coverage passed at 87.7768% aggregate, 95.8140% enrolled, and 100% for schemas. The browser smoke checked both languages, Arabic RTL layout, mixed-language literals, keyboard-only submission, and canonical source links. Screenshots are stored in the ignored local Stage 3.4 output directory.

## Closeout and limitations

The owner accepted the engineering and performance results. Readiness took **110.25 seconds** at initial startup and **120.94 seconds** after the measured graceful restart. Both include release and index verification, encoder loading, and warm-up. The **148.29 ms** warm HTTP p95 covers serial requests after readiness on the measured laptop. The profile covers neither concurrent traffic nor startup on other hardware.

The 2,000-token development baseline covered **93/120 overall** and **26/48 multi-document**. A successful response shows eligible excerpts. An empty result cannot establish that a topic is unsupported. Held-out evaluation and independent review remain pending. [Retrieval results](STAGE_3_3_RETRIEVAL_VARIANTS.md)

Generated answers remain disabled and generator selection remains paused. Stage 3.2 missed its answer-quality objectives. The evidence-first MVP is an intermediate milestone toward grounded answering. Authentication, private corpora, persistent feedback, and broad deployment are later stages. [Generation closeout](STAGE_3_2_GROUNDED_RAG.md#closeout)
