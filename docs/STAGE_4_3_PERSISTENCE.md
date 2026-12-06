# Stage 4.3 Phase 2 — PostgreSQL persistence

SupportIQ uses native PostgreSQL 17.12 for optional, local operational storage. The evidence MVP keeps its 3,000-estimated-token retrieval profile and starts without PostgreSQL by default. Generated answers remain disabled. [Phase 3 feedback integration and maintenance commands](STAGE_4_3_FEEDBACK.md)

## Record and transaction boundaries

| Table | Contents and constraints |
|---|---|
| `observation` | Server-issued UUID, server-derived opaque scope, release and profile identities, language, latency, creation time and an idempotency digest. No query, IP address, user-agent or contact information. |
| `citation` | Returned chunk identifiers in rank order, attached to the observation by a scoped foreign key. The future API supplies verified citations from its delivered response. The repository checks membership in that set. |
| `unanswered` | Structured reason for no candidates or no eligible evidence. This signal does not establish that the question is unsupported or classify an operational failure. No free text is stored. |
| `feedback` | Structured code, server-issued feedback operation UUID and optional citation. Scoped foreign keys reject an observation or citation from another observation or scope. Feedback codes are signals for review. |
| `evaluation` | Verified development receipt, benchmark, release, profile, scorer and MLflow run identities. The verified receipt and MLflow retain metrics, denominators and artifacts. |

The provider-independent protocols accept validated records and UUID scopes from trusted application code. A retry reuses the same operation UUID. PostgreSQL arbitrates concurrent inserts on the scoped primary key and the repository rejects a changed payload. Observation creation and its child rows commit together. Evaluation writes similarly enforce unique receipt and MLflow run identities.

The migration role owns the dedicated schema and can perform destructive maintenance. The application role can select and insert the operational rows it needs. Row-level security applies a transaction-local scope to operational rows and denies access when no scope is set. The application credential is a trusted server credential that can set scope. The feedback capability lookup binds each submission to its stored internal scope and observation. Keep the application credential on the API server.

## Retention and deletion

- The owner invokes the retention repository with a timezone-aware clock. Expire observations and their returned citations and unanswered signals at 30 days. Expire structured feedback at 90 days. Feedback retained after observation expiry loses its observation ID and citation pointer. The opaque feedback UUID and replay digest survive until feedback expiry. New feedback cannot attach to an observation that reached its expiry.
- Explicit observation deletion removes still-linked feedback in the same transaction. After retention unlinks feedback, use the feedback UUID or delete the entire scope. Revoke access to that scope and drain its writes before requesting permanent scope deletion. The repository serializes the deletion with current writes. API-level revocation and scheduling retention are later work.
- Run backups under owner control, outside Git, with the same access restrictions as the database. The tested schema dump preserves schema owners, policies and grants. Recreate cluster roles and apply dedicated database CONNECT grants separately when restoring into a new cluster. Use a backup expiration policy consistent with your deletion obligations. Apply expired-data cleanup and any outstanding deletion requests to a restore before making it available. A database delete does not erase an earlier backup.

## Installation and verification on Windows

From the repository root in a normal PowerShell session, use the approved, extracted PostgreSQL binaries. Keep the evidence API and Ollama stopped during the tests.

```powershell
$env:UV_PROJECT_ENVIRONMENT = 'data/processed/stage4.3/.venv-persistence'
uv sync --locked --python 3.12.12 --extra persistence
$pg = Join-Path $env:LOCALAPPDATA 'SupportIQ/PostgreSQL/17.12-3/server/bin'
$trial = Join-Path (Resolve-Path 'data/processed/stage4.3') ('phase2-test-' + [guid]::NewGuid().ToString('N'))
$port = 55432
if ([Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners() |
    Where-Object Port -eq $port) { throw 'Choose another unused test port.' }
New-Item -ItemType Directory -Path $trial
& "$pg/initdb.exe" -D "$trial/cluster" -U postgres -A scram-sha-256 -W -E UTF8 --locale=C
& "$pg/pg_ctl.exe" start -D "$trial/cluster" -l "$trial/postgres.log" -w -o "-h 127.0.0.1 -p $port"
```

`initdb -W` prompts for the disposable cluster administrator password. In the following block, `psql` prompts for credentials on the terminal. Assign unique test passwords to both login roles from the interactive `psql` prompt using `\password supportiq_migrate` and `\password supportiq_app`, then exit with `\q`.

```powershell
& "$pg/createdb.exe" -h 127.0.0.1 -p $port -U postgres -W supportiq_phase2_test
& "$pg/psql.exe" -X -h 127.0.0.1 -p $port -U postgres -W -d supportiq_phase2_test -f migrations/postgresql/bootstrap.sql
& "$pg/psql.exe" -X -h 127.0.0.1 -p $port -U postgres -W -d supportiq_phase2_test
```

Run the integration tests on this empty database. The tests prompt for the three synthetic passwords without echo, test the upgrade and rollback, verify concurrency and permissions, and compare restored records and database ownership behavior in a disposable database. Stop the cluster even if the tests fail.

```powershell
$env:SUPPORTIQ_TEST_PG_BIN = $pg
$env:SUPPORTIQ_TEST_PG_PORT = [string]$port
try {
  uv run --locked --offline --no-sync python -m pytest -s -q -p no:cacheprovider --basetemp "$trial/pytest" tests/test_postgres_persistence.py
} finally {
  & "$pg/pg_ctl.exe" stop -D "$trial/cluster" -m fast -w
  Remove-Item Env:SUPPORTIQ_TEST_PG_BIN, Env:SUPPORTIQ_TEST_PG_PORT
}
```

For an explicitly selected local database after role bootstrap, `uv run --locked --offline --no-sync python -m supportiq.postgres DATABASE --port PORT` upgrades the schema and prompts for the migration-role password. The `--downgrade-to-base` flag drops the application tables and is appropriate only for disposable rollback validation or an explicitly approved recovery after backup. Hosted CPU CI runs domain contract tests without PostgreSQL and skips the gated native integration tests. Combined evidence API and PostgreSQL resource acceptance remains deferred.

## Measured local trial

Phase 1 measured 1.05 seconds to start, 87.6 MiB peak aggregate idle PostgreSQL process working set, and 0.735 ms write p95 over 150 serial synthetic commits. During the idle samples, the host averaged 26.9% CPU, with 3,170 page-ins/s at p95 and no page-outs. These are host-wide CPU and paging measurements.

The Phase 2 disposable database trial verified SCRAM for all three roles and passed the four native integration tests. The cluster took 1.92 seconds to start and occupied 63.8 MiB after migration, writes and disposable restore. A point-in-time sample during the suite showed 179 MiB aggregate PostgreSQL process working set across ten processes. The sum can include shared pages. Shutdown was verified. The integration trial did not remeasure write latency or characterize sustained RAM, CPU or paging under combined load.

The final CPU regression run passed 751 tests and skipped five optional Qdrant tests and the four native PostgreSQL cases. Pure branch coverage was 1,919/2,206 aggregate (86.99%), 424/442 enrolled (95.93%), and 84/84 for schemas (100%). The existing Streamlit smoke test timed out at three seconds in the sandbox and passed in the final run outside it.
