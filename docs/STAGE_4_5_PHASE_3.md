# Stage 4.5 Phase 3 — Bilingual owner dashboard

The separate Streamlit dashboard is for the owner of a trusted local deployment. It uses the existing versioned API contracts for sign-in, status, weekly operational measurements, and verified receipts. The dashboard imports no database or retrieval adapter. It makes no new network connection beyond the dashboard API at `127.0.0.1:8766`.

| Page | Content |
| --- | --- |
| Overview | Dashboard API and persistence configuration, the server-selected UTC cohort, and the authorized no-eligible-evidence result. The displayed end date is exclusive. A database outage, optional persistence being disabled, and an intentionally withheld result have distinct states. Persistence configuration alone does not establish database readiness. |
| Retrieval Quality | Paired complete-evidence results across scenario and language slices, explicit counts and denominators, evidence availability, and the historical warm HTTP p95 comparison. The accessible table repeats the chart values. The benchmark, release, profiles, scorer, and receipt digests are available in expandable provenance. |
| Knowledge Review | The rejected synthetic grouping evaluation, its denominators, and the offline grouping run. Independent review of the synthetic labels remains pending. The view contains no incident drilldowns, operational corpus-gap counts, or case actions. |
| Corpus & Experiments | Pinned manifest inventory and restriction counts, release and upstream identities, and separate historical local and cloud generation receipts. Runtime generation is disabled, runtime metrics are unavailable, independent adjudication is pending, and held-out evaluation is deferred. |

English and Arabic share the layout. Arabic sections and navigation run right-to-left. Digests, timestamps, model names, and counts use bidirectional isolation. The charts use baseline texture and a contrasting promoted fill, with semantic tables for assistive technology. Native Streamlit controls support keyboard navigation, and provenance panels use native disclosure controls. Historic receipts without a timestamp are labeled accordingly. The UI does not use file modification dates as measurement dates.

## Session and privacy behavior

Streamlit stores the bearer only in server-side session memory. The owner secret uses a password widget cleared on form submission. Each render revalidates the session through the local API and fetches current values directly for the selected page. The open dashboard also revalidates every 30 seconds. Only owner interaction extends the UI idle timer. Both the absolute and idle deadline are checked before requesting or displaying protected results. Logout clears the local state before attempting API revocation. Failed revalidation clears the protected view and returns to sign-in. An unavailable database result clears the previous counts while the owner session remains usable.

Operational values are never stored in Streamlit's data cache, session state, or browser storage. Scheduled revalidation bounds how long an already displayed value can remain visible after an external change while the browser is connected and active. The API controls release of every new operational result. The UI has no cohort chooser, alternate slices, or drilldowns.

**Recovery requires a trusted operator.** An older SQLite ledger and matching older witness restored together can appear valid. Stop the dashboard before any restore. On known or uncertain rollback, use new guard paths, burn the current and earlier cohorts, and reapply pending data deletion and retention before resuming publication. Do not reconnect the dashboard to a restored pair. The dashboard cannot prove the freshness of both files or retract values already displayed. [Phase 2 recovery procedure](STAGE_4_5_PHASE_2.md#release-guard-and-recovery)

## Local startup and verification

Start the Phase 2 API with the owner verifier in the API process and the usual loopback port 8766. It can run with persistence disabled. Then start the dashboard from the checkout root in a separate terminal using the existing CPU API and UI extras.

```powershell
uv run --locked --offline --no-sync streamlit run src/supportiq/dashboard_ui.py --server.address 127.0.0.1 --server.port 8504 --server.headless true --server.fileWatcherType none --browser.gatherUsageStats false --client.toolbarMode minimal --theme.base light --theme.primaryColor '#007568'
```

Open `http://127.0.0.1:8504` and sign in with the owner secret. No part of this flow requires an evidence service, model, or cloud credential.

```powershell
uv run --locked --offline --no-sync python -m pytest -q tests/test_dashboard_ui.py tests/test_dashboard_client.py tests/test_dashboard_receipts.py tests/test_dashboard_security.py tests/test_branch_coverage_checker.py
```

The focused verification passed 62 tests. The full CPU suite passed 864 tests with 14 optional skips. Pure branch coverage passed at 2,175/2,548 aggregate (85.3611%), 491/514 enrolled (95.5253%), and 127/128 schemas (99.2188%). Dashboard transport covered 12/12 measured branch destinations and the UI covered 40/44. Ruff, offline lock consistency, and whitespace checks passed.

An isolated headless Edge run used only the loopback API, synthetic operational data, and verified historical receipts. It exercised keyboard sign-in, page navigation and provenance disclosure, English and Arabic layouts at 1440 px and 390 px, browser storage checks, clearing counts after a synthetic outage, and sign-out. Screenshots and browser artifacts remain in ignored local output. The browser test covers keyboard and semantic table behavior. Manual screen-reader verification remains pending. [Phase 4 performance and integration](STAGE_4_5_CLOSEOUT.md)
