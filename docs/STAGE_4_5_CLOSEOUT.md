# Stage 4.5 acceptance report

**Status on December 8, 2026 · Stage 4.5 complete for trusted local operation.** The owner accepted the Phase 4 performance and integration results. All three performance gates passed on the 10,000-observation synthetic trial. Manual screen-reader verification remains pending. [Dashboard runbook](STAGE_4_5_PHASE_3.md)

## Synchronized preflight

No previous Phase 4 run directory, dashboard listener, PostgreSQL process, or unfinished cluster startup was present. The first synchronized preflight used the existing Windows PDH collector and memory guard on volume `C:`. All five samples from 13:52:01 to 13:52:05 Asia/Amman were valid for the required counters.

| Check | Result |
| --- | --- |
| Available physical RAM | **4.210–4.231 GiB**, with a minimum **0.490 GiB below** the 4.7 GiB gate |
| Minimum commit headroom | **14.946 GiB** |
| Page-outs | **0 per second** in all five samples |
| Rejected required samples after priming | **0** |

The first preflight blocked on physical RAM headroom. The process snapshot showed active desktop, IDE, and security processes. No dashboard workload was running. Follow-up diagnostic readings rose to 4.949–5.339 GiB. Only then did the runner repeat the synchronized preflight. All five samples passed with 5.411–5.443 GiB available and at least 15.065 GiB of commit headroom.

During the successful run, the 49 post-preflight samples recorded at least **4.351 GiB RAM available**, at least **13.828 GiB commit headroom**, at most **52.66% commit used**, and **zero measured page-outs**. No required readings were rejected after priming. The accepted 2 GiB runtime floor, commit and paging guards, and telemetry freshness checks stayed in force.

## Checks completed without the combined workload

- A CPU integration test exercised the promoted-profile evidence API with a stubbed retriever and PostgreSQL disabled. A SQL-backed dashboard snapshot was represented by a blocked test adapter. Evidence search still returned verified-shape source citations during the pending read, and the dashboard returned `unavailable` with its counts omitted when released. This tests request-path isolation.
- Existing CPU and browser results cover authentication expiry, suppression and withdrawal, and clearing displayed counts. The focused recovery test checks that an unchanged cohort can be shown again after a simulated outage and that a subsequent membership change suppresses it without replacement counts. Phase 2 native tests retain their evidence for read-only role permissions and migration rollback.
- The English and Arabic screenshots show matching metrics and table order, mirrored Arabic layout, and directionally isolated numbers and identifiers. The 390 px view wraps navigation and stacks cards. Existing Edge checks exercised keyboard navigation, semantic tables, and keyboard access to provenance. Sampled foreground/background contrast ratios were 12.06:1 for body text, 6.28:1 for muted text, and 9.48:1 for the hero caption. Manual screen-reader verification remains open.
- The final CPU regression included the Phase 4 test additions and passed **865 tests** in 143.31 seconds. It skipped five optional Qdrant tests and nine native PostgreSQL tests. All three 85% pure branch gates passed at **2,175/2,548 aggregate (85.3611%)**, **491/514 enrolled (95.5253%)**, and **127/128 schemas (99.2188%)**. Ruff, offline lock consistency, and whitespace checks passed. The accepted browser, native, and performance runs were retained because their runtime files were unchanged.

## Live acceptance

| Gate | Status |
| --- | --- |
| 30 serial CPU-only refreshes against 10,000 synthetic PostgreSQL observations | **30/30**, paired aggregate request and browser refresh measurements |
| Warm aggregate API p95 at or below 500 ms | **98.97 ms** |
| Warm browser refresh p95 at or below 2 seconds | **206.25 ms** |
| Incremental API and Streamlit process-tree working set at or below 512 MiB | **213.28 MiB** sampled peak |
| Live PostgreSQL outage and recovery | Stopping PostgreSQL removed counts from the API and browser. Restarting it reproduced the same cohort result. |
| Native deletion and privacy withdrawal | The retention repository deleted one observation and its unanswered row. The API and browser then suppressed the cohort without replacement counts. |
| Owner-session expiry | Advancing the test session clock beyond the configured absolute lifetime produced HTTP 401. The browser cleared protected content and returned to sign-in. |
| PostgreSQL-free operation | The dashboard API restarted with PostgreSQL stopped and persistence disabled. Verified evaluation receipts remained accessible and operational counts were absent. |

The successful run lasted from 13:54:58 through the last synchronized sample at 13:55:51 Asia/Amman. The disposable PostgreSQL 17.12 cluster used loopback SCRAM authentication and migration `0004_dashboard_reads`. The browser warmed the dashboard before collecting exactly 30 serial refreshes. Each refresh had one aggregate API request. HTTP timings include loopback transport and response validation. Browser timings cover the refresh action through the completed Streamlit run and render. The two p95 values use the nearest-rank method. Sampled working set sums the dashboard API and Streamlit process trees. PostgreSQL and the browser contribute to the system RAM guard. The actual weekly publication window was eligible, so the cohort clock needed no adjustment. The timing hook is installed once per Streamlit process. A targeted test verified four reruns produced exactly four timing records before the native trial.

The 10,000-row trial measures serial dashboard behavior on this workstation using synthetic data. The run leaves concurrent-load performance and manual screen-reader verification open. The evidence search isolation check used the promoted profile with stubbed retrieval because this acceptance run required CPU-only operation. The previously accepted retrieval benchmark remains the performance reference for evidence search. The PostgreSQL-free check exercised the API and verified receipts. The session-expiry check advanced the test session clock across the real expiry rule. Restoring both guard files requires trusted-operator recovery. [Recovery procedure](STAGE_4_5_PHASE_2.md#release-guard-and-recovery)

On the trial workstation, run the saved local harness from the checkout root in a quiet session. The harness stays outside the tracked checkout and needs the existing Windows installation, locked environments, and free loopback ports. It stops if any preflight or runtime guard fails.

```powershell
.\.venv\Scripts\python.exe -B data/processed/stage45-phase4-trial.py
```

The runner, dated preflight receipt, screenshots, and trial outputs stay under ignored local storage. The successful trial summary SHA-256 is `66ad407317bc3c167425d52667c6f97035a988de358c770bf5a3d1f9944752d7`. All trial listeners closed, PostgreSQL shutdown was verified, and the synthetic bootstrap password file was removed. The tracked changes contain the dashboard implementation, synthetic regression tests, and documentation.
