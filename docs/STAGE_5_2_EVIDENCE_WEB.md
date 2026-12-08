# Stage 5.2 bilingual evidence workspace

The React support workspace sends explicit searches to the loopback evidence API. It presents the returned evidence in server rank order, with complete plain-text excerpts, attribution, licensing, and links to canonical documentation and pinned source lines. The browser uses the existing evidence and feedback contracts. Feedback is available for a result when the API supplies an unexpired grant, including an empty result with a grant. The local Streamlit client remains available.

## Local startup and fallback

Install the pinned frontend tools and verify the local Python runtime using the [Stage 5.1 runbook](STAGE_5_1_FRONTEND.md). From the repository root on Windows, build the frontend and serve it alongside the existing API:

```powershell
Set-Location frontend
npm.cmd run build
Set-Location ..
$env:UV_PROJECT_ENVIRONMENT = 'data/processed/retrieval/.venv-dense'
uv run --locked --offline --no-sync python -m supportiq.evidence_api --frontend frontend/dist
```

Open `http://127.0.0.1:8000/en` for English or `http://127.0.0.1:8000/ar` for Arabic. The default uses the promoted 3,000-token retrieval profile. Native PostgreSQL feedback is optional. Enable it through the existing database options in the [feedback runbook](STAGE_4_3_FEEDBACK.md). For a live trial, use the same runbook's memory safeguards and the existing pinned local artifacts.

For the fallback, start Streamlit in its separate terminal using the [local MVP runbook](STAGE_3_4_EVIDENCE_MVP.md). The same listener accepts requests from the existing Streamlit server-side transport. To remove React hosting, relaunch the evidence API without `--frontend`.

## Request and rendering boundaries

- The optional host serves the built index only on explicit frontend routes. Static assets stay under their dedicated mount. API routes retain JSON errors. Enhanced response headers include a restrictive CSP, `no-store`, `nosniff`, and `no-referrer`.
- For browser evidence and feedback POSTs, exact origin and Fetch Metadata checks run before the existing handlers. Headerless local clients use the same handlers. Feedback authority comes from the existing capability lookup and citation ownership checks.
- The browser bounds decoded response bytes to 256 KiB before JSON parsing. Runtime checks gate rendering. Source links require the canonical HTTPS host or are built from validated pinned Cloudflare paths and line ranges. The browser keeps search and feedback state in memory.
- UI deadlines are 12 seconds for search and 3 seconds for feedback. Cancellation detaches stale results from the interface. The existing server owns its worker lifecycle. An unconfirmed feedback write can be retried with the exact same payload.

## Verification

Run the frontend lint, type, unit, build, and Playwright commands from the [foundation runbook](STAGE_5_1_FRONTEND.md). To save English and Arabic screenshots and per-response timings locally, set `SUPPORTIQ_PHASE52_ARTIFACTS` to an ignored output directory before running `npm.cmd run test:browser`. The 30-sample trial uses warm local fixture HTTP responses and browser resource timing. It measures from `responseEnd` through React's result commit and the following rendering frames. It excludes backend retrieval latency.

| Check | Result |
| --- | --- |
| Build and tooling | ESLint, strict TypeScript, Vite production build, Ruff, lock consistency, and generated contract drift checks passed. |
| Warm rendering on Windows Edge | 30 fixture responses, 15 per interface language. p50 **34.5 ms**, p95 **49.8 ms**, maximum **50.6 ms**. The p95 passed the 150 ms target. |
| Browser verification | 7 Playwright tests and 7 Vitest tests passed. Fixtures exercised bilingual routes, keyboard access and focus, 320 px Arabic reflow, citation rendering, malformed responses, cancellation, stale results, and identical feedback retry. Windows screenshots and timing data are in ignored `data/processed/phase52-browser/`. |
| API boundary and Python regression | 867 tests passed and 14 optional tests skipped. A targeted rerun confirmed a forged capability was rejected both with and without accepted browser headers. Pure branch coverage was **85.3792% aggregate**, **95.5253% enrolled**, and **99.2188% schemas**. |
| Guarded live smoke | Four browser-style API requests returned **13, 11, 11, and 14** excerpts for English, MSA, Jordanian Arabic, and mixed input. Streamlit transport returned the same ranked chunk IDs for the repeated English query. The listener exited cleanly. Minimum available RAM was **2.284 GiB**. The initial 3.719 GiB preflight blocked startup, and a fresh preflight passed after the earlier checks finished. |

The owner accepted these Phase 5.2 results. The live smoke used persistence disabled. React feedback was verified through browser fixtures and API tests. A live PostgreSQL-enabled browser workflow remains unverified. Hosted Phase 5.2 CI and manual bilingual screen-reader verification remain pending. The Stage 4 live latency receipts remain the backend performance reference.

Closeout checks rejected cross-origin search and feedback requests before the feedback handler could use the grant. A valid-looking forged grant was rejected with and without same-origin browser headers. The checked request URLs, browser storage, console output, API errors, and captured API logs contained zero synthetic query or capability leaks. The feedback retry sent the same payload twice and showed success only after acknowledgment.
