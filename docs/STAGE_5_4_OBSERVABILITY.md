# Stage 5.4 local observability

## Frozen overhead protocol

Use the same in-process FastAPI client and frozen CPU evidence with a synthetic in-memory persistence adapter. A cycle contains one readiness read, evidence searches with both eligible and empty results, structured feedback for a server-issued grant, and an invalid request. Warm both arms before measurement. Alternate the arm order in six paired blocks of ten cycles per arm. The only intervention is the local telemetry writer and middleware recording. Exercise real disk writes to an ignored local directory. Record status and grant-presence parity, per-route p95, worst per-route p95 delta, and incremental process peak working set. Use the limits of 5 ms added warm p95 and 16 MiB incremental working set. Also require zero dropped events under the representative serial workload. These measurements isolate instrumentation overhead on a CPU fixture. Existing live retrieval and persistence acceptance receipts remain the applicable timing evidence for those services.

## Operating contract

Set `SUPPORTIQ_TELEMETRY_DIR` to a private local directory, for example an ignored `logs` folder under the checkout with owner-only access. Start the usual evidence API, dashboard API, or standalone owner gateway. Use one process for each listener and one writer for each service prefix within that directory. The gateway mounted in the evidence service shares its writer. Each writer has a 256-event queue, four 2 MiB segments and seven-day maximum segment age under normal operation. Across all three prefixes the cap is 24 MiB of JSONL, excluding filesystem allocation overhead. Rotation may discard younger records. On startup and while running, including idle periods, the background writer checks segment age and size. If all services are stopped, cleanup resumes when each service next starts. Keep the directory private using existing OS permissions and give each duplicate trial its own directory. Log retention applies to the service segments and never modifies Windows settings or externally managed logs.

Records use fixed event names, route aliases, worker labels, optional HTTP status, elapsed time, and server-generated request identifiers. Diagnostic counters can be reproduced from retained JSONL with `python -m supportiq.telemetry <directory>`. They count process events, and latency buckets count events with durations. Rotation, restart, sink failure, and queue saturation limit the observation window. The separately recorded drop count is best effort. The writer performs disk I/O off the request path and does not make any application decision. Raw payloads, evidence counts, operational cohorts, IDs other than the request correlation ID, capability hashes, URLs, and provider exception text are excluded. Keep the logs out of Git and support screenshots.

A grant outcome of `issued` means the server prepared a successful search response containing a grant after the persistence worker returned. `browser_receipt` remains `unobserved`. An ASGI status records what the server sent to its HTTP stack. Confirming browser receipt requires client-side evidence, such as a browser acceptance assertion. The runtime sends no extra browser acknowledgement. A request deadline and a later worker commit can appear under the same server ID. The in-flight worker remains occupied until its native task finishes. `commit_unconfirmed` preserves uncertainty after a potentially ambiguous database acknowledgement. `unknown` covers failures for which the available signal cannot support a stronger diagnosis. Neither result changes retries or authorizes feedback.

| Diagnostic outcome | Recorded when |
| --- | --- |
| `connection_failure` | The adapter has a connection-class SQLSTATE, invalidated connection, or a driver connection failure during checkout. A failure during commit is handled conservatively. |
| `pool_timeout` | SQLAlchemy reports a pool acquisition timeout before the transaction. |
| `deadline` / `busy` | The request stops waiting at the existing deadline, or a previous operation still owns the worker. |
| `transaction_failure` | A known integrity or transaction rollback error establishes failure. |
| `lock_unavailable` / `statement_cancelled` | SQLSTATE reports a lock unavailable or statement cancellation. Those codes can have several causes. |
| `commit_unconfirmed` / `unknown` | Commit acknowledgement is ambiguous, or the exception has no reliable classification. |

## Verification

The original Phase 5.3 missing-grant attempt remains unresolved. Its browser check combined missing evidence and missing grant, and its saved API and PostgreSQL output contained service lifecycle messages only. The later trial recorded 13 excerpts and a grant, then two identical feedback attempts with one stored row. Controlled faults exercise plausible failure signatures independently. They provide no retrospective attribution to the original attempt. Current coverage includes connection, pool, lock, statement, transaction, ambiguous commit, and unknown failures, request deadline with a late commit, worker saturation and recovery, rejected requests, disabled persistence, and sink failure.

| CPU HTTP fixture | Disabled p95 (ms) | Enabled p95 (ms) |
| --- | ---: | ---: |
| Readiness | 5.815 | 6.054 |
| Search with evidence | 19.460 | 14.901 |
| Search with empty result | 21.589 | 17.537 |
| Feedback write acknowledgment | 18.819 | 19.949 |
| Invalid search | 6.337 | 7.358 |

Across 300 measured requests per arm the worst increase was **1.130 ms**. Peak sampled process working sets were **61.367 MiB** disabled and **61.277 MiB** enabled. The difference is within measurement noise. Response assertions matched and zero events were dropped. The test uses fixed evidence and no native database, socket, browser, or GPU. The memory figures are sampled process working set and do not establish the maximum under concurrent load. Sub-second spikes and prolonged sink outages are outside this profile.

```powershell
$receipt = "data/processed/phase54-overhead-" + [guid]::NewGuid().ToString("N")
uv run --locked --offline --no-sync python scripts/profile_phase54_telemetry.py $receipt
uv run --locked --offline --no-sync python -m supportiq.telemetry $receipt
uv run --locked --offline --no-sync python -m pytest -q tests/test_local_telemetry.py tests/test_evidence_mvp.py tests/test_dashboard_security.py tests/test_owner_web.py
```

Run `tests/test_grant_postgres_diagnostics.py` in an existing environment with the optional persistence extra. The adapter tests use SQLAlchemy exceptions and simulated transaction boundaries. They open no database connections.

The accepted Windows Python 3.12.12 CPU suite passed **892 tests** with **29 optional skips**. These were five Qdrant cases, nine native PostgreSQL cases, and fifteen SQLAlchemy fault-injection cases. The fifteen new skips are expected in the CPU environment, which omits the optional persistence extra. All fifteen passed separately in the existing persistence environment. Pure branch coverage passed at **2,293/2,690 aggregate (85.2416%)**, **495/520 enrolled (95.1923%)**, and **127/128 schemas (99.2188%)**.

The closeout telemetry suite passed **eight targeted tests**. It confirmed queue saturation and drop accounting, rotation, idle expiry, and restart preservation of current logs with removal at the seven-day boundary. It also verified the exact 1,024-byte record limit and the combined disk bound across the three writer prefixes. Production code did not change during closeout, so the accepted CPU suite and overhead measurements still apply. Ruff, formatting, offline lock consistency, whitespace, and ignore checks passed. Regression fixtures and an inspection of the profiling logs found no matching privacy sentinels for queries, capabilities, provider errors, or source content. No native database, browser, or GPU trial was repeated.

### CI #16 coverage correction

On commit `297dbba`, Ubuntu 24.04 passed 889 tests with 34 skips. The **Run regressions and verify pure branch coverage** step exited with code 1 because aggregate coverage was **2,284/2,690 (84.9071%)**. Enrolled coverage was **495/520 (95.1923%)** and schema coverage was **127/128 (99.2188%)**. React checks passed. Five Windows-only custody fixtures accounted for eight of the nine fewer covered branch destinations compared with the original Windows run. The remaining one-branch difference was unattributed. [Hosted Python job](https://github.com/osamasawalha01/SupportIQ/actions/runs/48268455516/job/148179791080#step:6:1)

The tests now use pure Windows paths and mock the platform and native checks, while explicitly testing that the production guard refuses a non-Windows host. Additional fixtures exercise linked log-file rejection, feedback cancellation and provider timeouts, malformed or disconnected requests, cross-site dashboard access, and privacy guard reinitialization. The coverage thresholds, enrollment, lockfile, and production code are unchanged.

The corrective verification used the CI dependency groups, Python 3.12.12, uv 0.12.7, and the same branch coverage checks. All shared dependency pins matched, with `colorama` present only on Windows. The targeted suite passed **172 tests**, and the full Windows CPU suite passed **904 tests with 29 expected skips**. Ruff, formatting, lockfile consistency, and whitespace checks passed.

| Coverage scope | Measured Windows after correction | Projected Ubuntu after correction |
| --- | ---: | ---: |
| Aggregate | 2,305/2,690 (85.6877%) | 2,304/2,690 (85.6506%) |
| Enrolled | 499/520 (95.9615%) | Pending hosted confirmation |
| Schemas | 127/128 (99.2188%) | Pending hosted confirmation |

The Ubuntu aggregate projection adds eight restored custody guard destinations and twelve additional measured Windows destinations to the CI #16 count. It assumes the other hosted coverage remains stable. Hosted verification of the correction is pending. The accepted overhead measurements were retained.

### CI #17 custody fixture correction

On Ubuntu, the `device` and `valid` custody tests failed at the drive-root check before reaching device validation. The fixture passed a `PureWindowsPath` vault, but the custody module's native `Path(vault.anchor)` constructed a `PosixPath`. The fixture now substitutes `PureWindowsPath` for the custody module's path constructor for the duration of each test. Production custody safeguards and the existing test assertions are unchanged.

A local reproduction using `PurePosixPath` confirmed both failures. With that POSIX default in place, the corrected fixture passed **all six cases** and covered **8/8 custody guard branch destinations**. Ruff, formatting, and whitespace checks passed. These results were measured on Windows with POSIX path semantics simulated. The aggregate Ubuntu projection above remains pending hosted verification.
