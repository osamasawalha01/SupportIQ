# Stage 4.3 — Optional structured feedback

The local evidence-first MVP keeps its 3,000-estimated-token retrieval profile and starts without PostgreSQL by default. Feedback stores structured codes only. Search text, excerpts, client IPs, and browser identifiers are excluded from the database writes. Feedback and empty-evidence signals inform later review.

## API and trust boundary

- `POST /v1/evidence/search` can return an optional `feedback` object with a capability and its UTC expiry. The API generates a random 256-bit bearer capability for one observation and a separate random internal scope. It returns the capability only after the observation, delivered citation set, and capability hash commit together. The database stores the SHA-256 digest and expiry. The API and Streamlit keep credentials and capability values out of URLs and logs.
- `POST /v1/feedback` accepts JSON with `capability`, a controlled `code` and an optional `citation` chunk ID from the returned evidence. Bodies are capped at 2 KiB before parsing. The endpoint derives the scope and observation from the hash lookup, validates expiry and relies on a scoped foreign key for citation ownership. A grant lasts 10 minutes and authorizes one feedback record. Identical repeats return `{"status":"saved"}` only after PostgreSQL confirms the transaction. Changing a submitted choice returns `409 feedback_conflict`.
- Forged, expired and revoked capabilities share `403 invalid_feedback_capability`. A citation outside the observation returns `422 feedback_citation_unavailable`. A disabled, busy or unavailable database returns `503 feedback_unavailable`. An unconfirmed write may have completed after the HTTP deadline, so the client should retry with the same choices. Evidence search still returns its evidence or empty result if the database path fails, times out or is occupied. A search without a grant shows no feedback controls.
- Streamlit offers English and Arabic structured controls, with an optional ranked evidence item and confirmation only after acknowledgment. A grant stays in the current Streamlit session result and is replaced on the next search. The bearer is intended for this loopback, single-owner MVP. Anyone who acquires the bearer can use it within its lifetime. User authentication and deployment beyond loopback require a separate design.

## Activation and capacity

Install the optional `persistence` extra alongside the API, UI and dense extras in your selected environment. Apply the migrations under the owner role using the [database runbook](STAGE_4_3_PERSISTENCE.md). The evidence API prompts for the application-role password when you opt in. A normal startup leaves persistence disabled.

```powershell
uv run --locked --offline --no-sync python -m supportiq.postgres supportiq --port 5432
uv run --locked --offline --no-sync python -m supportiq.evidence_api --feedback-database supportiq --feedback-port 5432
```

Feedback uses one background thread and one pooled loopback connection with no overflow or waiting queue. Observation attachment has a 350 ms HTTP wait limit. Feedback submission has a 750 ms HTTP wait limit. An operation that times out keeps the database slot until the driver returns. PostgreSQL client connection, statement and lock timeouts are 2 seconds, 1 second and 500 ms respectively. These are configuration limits. The Phase 2 native trial measured 179 MiB aggregate PostgreSQL process working set at one point with ten processes, and Phase 1 measured 87.6 MiB peak idle working set. Neither measurement establishes combined runtime headroom. Combined testing still requires at least 2 GiB available RAM and no sustained paging.

## Owner maintenance

`purge` removes expired grants and applies the 30-day observation and 90-day feedback retention rules. Scoped deletion commands prompt for the migration-role password, return aggregate status, and require an explicit flag for destructive operations. The scope and row identifiers come from authorized local operational records. Explicit deletions revoke applicable capabilities, including when feedback is deleted before the grant expires. Stop issuing grants and drain requests before deleting a scope that is still in use.

```powershell
uv run --locked --offline --no-sync python -m supportiq.persistence_admin supportiq --port 5432 purge
uv run --locked --offline --no-sync python -m supportiq.persistence_admin supportiq --port 5432 delete-observation $ScopeId $ObservationId --confirm-delete
uv run --locked --offline --no-sync python -m supportiq.persistence_admin supportiq --port 5432 delete-feedback $ScopeId $FeedbackId --confirm-delete
uv run --locked --offline --no-sync python -m supportiq.persistence_admin supportiq --port 5432 delete-scope $ScopeId --confirm-delete
```

Use the existing [disposable PostgreSQL procedure](STAGE_4_3_PERSISTENCE.md#installation-and-verification-on-windows) for migration, transaction, deletion and backup verification. Run the API and UI tests on the CPU with mocked retrieval and persistence. The tests exercise expiry and ownership in native PostgreSQL separately.

```powershell
uv run --locked --offline --no-sync python -m pytest -q tests/test_evidence_mvp.py tests/test_persistence_contracts.py tests/test_persistence_admin.py
```

## Verification

The Phase 3 CPU suite passed 763 tests and skipped five optional Qdrant cases and six native PostgreSQL cases. The disposable native PostgreSQL run passed all six cases, including expired and forged capability rejection, scope and citation ownership, concurrent replay, revocation, retention and backup restore. The feedback worker is enrolled in branch coverage. Its remaining unmeasured branch handles a cancelled executor future during lifecycle cleanup. The tests cover the application timeout path and verify that the running database task still owns its slot until completion.

## Phase 4 resource preflight

The revised guard samples available RAM, commit, page-ins and page-outs together with CPU and disk counters. Use the workload and page-file volumes when choosing `--volume`. On the development laptop both were on `C:`. The command exits with failure if the preflight blocks startup.

```powershell
uv run --locked --offline --no-sync python scripts/stage43_memory_guard.py --volume C:
```

The guard requires 4.7 GiB available before startup and 2 GiB throughout operation. It stops when system commit reaches 90%, when commit headroom falls below 2 GiB, or when required memory samples are stale for more than four seconds. The page-out rule stops on five distinct one-second intervals at or above 100 page-outs/s, or five intervals with positive page-outs and under 2.5 GiB available. Page-ins include hard faults on regular file-backed memory and are diagnostic. Correlate disk latency with read/write rates. Use the revised guard for the next trial. [Microsoft paging counter guidance](https://learn.microsoft.com/en-us/troubleshoot/windows-client/performance/how-to-determine-the-appropriate-page-file-size-for-64-bit-versions-of-windows#performance-counters)

On December 5, 2026, the revised idle capture blocked startup. Available RAM was 4.567–4.581 GiB across five synchronized intervals. Page-outs stayed at zero, and commit headroom stayed above 12.6 GiB. Seven synthetic guard tests passed. Combined runtime verification remains pending.

The next preflight passed, but the trial stopped during combined startup when the old CSV reader rejected an invalid counter value. Its CSV-based error path omitted the counter identity and native status. The saved trace ends at the last valid row, so it cannot establish which counter failed or why.

The revised collector uses Windows PDH directly. For rejected readings, it records the counter path, UTC timestamp, original raw values, formatted value when available, and native return codes and sample statuses. Preflight reports include these entries. The local trial runner saves them in `counter-issues.jsonl`. Available RAM, committed bytes, commit limit, and page-outs are required. Page-ins, CPU, and disk rates and latencies remain diagnostic. Invalid diagnostic values are recorded and shown as missing. Invalid or stale required data still stops the trial. [Microsoft PDH sample status guidance](https://learn.microsoft.com/en-us/windows/win32/perfctrs/checking-pdh-interface-return-values)

A collector-only idle probe confirmed that seven rate and latency counters returned invalid formatted data on the initial reading and that all counters were valid on the next two readings. The collector retains initialization diagnostics and excludes the priming reading from the guard. The previous trial had already collected valid readings for more than a minute before the rejected row. The normal initial reading therefore does not explain that abort. [Microsoft guidance on counter initialization](https://learn.microsoft.com/en-us/windows/win32/api/pdh/nf-pdh-pdhgetformattedcountervalue)

On the UTC+03:00 host, the query FILETIME encoded local wall time. The original collector attached UTC to that clock reading and made the first usable sample appear three hours in the future. The collector now interprets the local FILETIME using the host time zone and writes UTC. The guard uses the monotonic collection clock for elapsed time and sample freshness. It also checks wall-clock consistency and rejects missing, duplicate and out-of-order timestamps. The original query and counter FILETIME values remain available for diagnostics. [Microsoft PDH counter timestamp definition](https://learn.microsoft.com/en-us/windows/win32/api/pdh/ns-pdh-pdh_raw_counter)

A later attempt reached the 170-second readiness deadline. The diagnostic trace showed that Qdrant's native NumPy import was blocked while a Windows thread waited on piped stdin. Releasing that read let the import resume. The corrected trial runner uses closed stdin, a unique stop file for each API process, and direct-to-file startup logs. Two targeted subprocess checks imported Qdrant, served a loopback smoke request, and exited cleanly after their own stop signals. Both temporary control directories were removed. [NumPy Windows issue](https://github.com/numpy/numpy/issues/24290)

The combined portion of the December 6 trial completed all 30 synthetic search and feedback pairs after 87.53 seconds of API startup. Warm HTTP p95 was 207.61 ms for evidence and 27.16 ms for feedback. Available RAM stayed at or above 2.958 GiB, and commit headroom stayed at or above 7.322 GiB. Peak API and PostgreSQL working sets were about 2,231 MiB and 130 MiB respectively. Board VRAM peaked at 1,293 MiB. Idempotent replay, outage isolation, recovery, retention and deletion passed. The combined API exited gracefully and PostgreSQL shut down.

During the subsequent PostgreSQL-free startup, the fast RAM monitor measured 1.949 GiB available and stopped the trial. The default API had yet to reach readiness and required forced shutdown. Both trial API processes and PostgreSQL were verified stopped. The owner accepted the successful combined measurements and approved a separate cold start for the outstanding check.

## Stage 4.3 closeout

The owner accepted Stage 4.3, including the combined trial and the separate PostgreSQL-free cold start.

The separate December 6 PostgreSQL-free cold start passed. Synchronized preflight measured at least 4.776 GiB available RAM and 12.221 GiB of commit headroom. The API reached readiness in 23.45 seconds and returned HTTP 200 with 11 verified passages and no feedback capability for the synthetic Error 522 query. The response took 96.13 ms and used the promoted 3,000-estimated-token profile. Startup logs confirmed that persistence was disabled. PostgreSQL stayed stopped. The API exited with code 0 and removed its stop-file directory.

The default run sampled a minimum of 2.240 GiB available RAM and 7.306 GiB of commit headroom. Board VRAM peaked at 1,293 MiB, and the API process tree peaked at 2,622 MiB of aggregate working set. The margin over the 2 GiB floor was 0.240 GiB in the saved one-second samples. Keep resource preflight in use for future trials. The 96.13 ms request is a smoke measurement. The 207.61 ms evidence p95 and 27.16 ms feedback p95 came from the separate 30-pair combined run.

The evidence-first MVP remains local and generated answers remain disabled. Persistence is opt-in. Maintenance is owner-run. The trial uses synthetic data on one Windows laptop and does not establish concurrent-load or production deployment performance. Sanitized trial logs, temporary runner files and the original receipts remain in the ignored `data/processed/stage4.3/` workspace directory.

Final CPU regression passed 783 tests in 76.57 seconds and skipped five optional Qdrant tests and six native PostgreSQL tests. Those six PostgreSQL tests passed in the separate disposable integration run. Pure branch coverage was 1,961/2,252 aggregate (87.08%), 429/448 enrolled (95.76%), and 84/84 for schemas (100%), meeting all three 85% gates. Ruff lint and formatting, offline lockfile consistency, and Git whitespace checks passed.

| Local receipt under `data/processed/stage4.3/` | SHA-256 |
|---|---|
| `phase4-combined-8c25d9b4aa/result.json` | `851f163a7dc782df689b25389b58a06ac3c2a3d6c02305d5524aef681a3893d9` |
| `phase4-default-preflight-20261206-202246.json` | `c05cb751926f1e679d02d2edb86bdbe3107f5741a955a397efd99b4e70e61c39` |
| `phase4-default-smoke-16d8257989/result.json` | `c6ae20ec15ad6eb9812fe66d3849cff03083b30df40e832060ac5ce259fdcdda` |
