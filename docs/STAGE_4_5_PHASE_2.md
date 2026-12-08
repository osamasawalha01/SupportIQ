# Stage 4.5 Phase 2 — Owner API and private operational aggregates

The dashboard has a separate, single-process CPU FastAPI service. Its startup loads the Phase 1 verified receipt views. It does not start or inspect the evidence worker, encoder, Qdrant, Ollama, or MLflow. Without PostgreSQL the receipt views remain available and operational statistics report `disabled`. With persistence configured the status endpoint reports configuration only. It does not claim database or evidence API readiness. Operational outages return a typed unavailable result without old counts.

## Owner API

| Route | Boundary |
| --- | --- |
| `POST /v1/dashboard/session` | Exchange the owner secret in a JSON body of at most 256 bytes. Reject invalid media, encodings, fields, and oversized or slow bodies. Rate limit to five credential attempts per minute across the loopback service. |
| `DELETE /v1/dashboard/session` | Revoke the authenticated session and return HTTP 204. |
| `GET /v1/dashboard/status` | Report the dashboard process status and whether persistence is configured. |
| `GET /v1/dashboard/evaluation`, `GET /v1/dashboard/corpus` | Return the same allowlisted, typed aggregate projections verified in Phase 1. |
| `GET /v1/dashboard/operations` | Use the server-selected cohort and configured owner/domain. The only numeric response is the no-eligible-evidence fraction when both complementary groups pass suppression and the release guard authorizes disclosure. Unavailable, disabled, and suppressed responses omit value and counts. |

The listener binds to IPv4 loopback with proxy headers and access logs disabled. The service checks allowed hosts and rejects browser origin and fetch headers. Phase 3 should call it from the Streamlit backend. No cookie or feedback capability grants dashboard access. The session token has a distinct prefix, 15-minute absolute expiry, five-minute idle expiry, and server-side revocation. At most four session digests are kept in memory, and restart invalidates them. The configured owner secret verifier and guard key have separate purposes. Keep all secret material out of logs, Git, CLI arguments, and Streamlit browser state.

One bounded worker handles operational snapshots. PostgreSQL gets a two-second connection timeout, a one-second statement timeout, and a half-second lock timeout through the existing local engine. HTTP waits at most 2.5 seconds for the snapshot. A timed-out operation keeps its worker slot until it stops, so another read cannot queue behind it or reuse its result. Calls with query parameters, arbitrary windows, filters, and drilldown routes receive no data. All responses produced by the app carry `Cache-Control: no-store`.

## PostgreSQL permissions

The bootstrap provisions a dedicated `supportiq_dashboard` login with default read-only transactions. Migration `0004_dashboard_reads` grants schema usage and `SELECT` on `dashboard_owner` and `dashboard_population`. The first relation checks the configured owner and domain. The second uses a PostgreSQL security barrier and contains only server-internal keys, observation creation time, and presence of the unanswered record for retained observations. It exposes neither feedback nor source content. The reader uses a bounded repeatable-read, read-only transaction, validates the role and binding before querying the population, and refuses a snapshot above 10,000 rows. It never caches row data.

In an existing dedicated database, provision the new login as a cluster administrator before applying the migration. Use the role attributes and database grants in [bootstrap.sql](../migrations/postgresql/bootstrap.sql), including removal of `PUBLIC` database privileges, and assign its password through interactive `psql \password supportiq_dashboard`. Follow the established runbook for a disposable trial. For deployments on a cluster that hosts other databases, restrict this login to the authorized database with an earlier specific loopback SCRAM rule and a reject rule for other databases before broader `pg_hba.conf` entries. Downgrade drops the two dashboard views and revokes schema usage. The separate cluster login remains an operator-managed provisioned role. [Native PostgreSQL runbook](STAGE_4_3_PERSISTENCE.md#installation-and-verification-on-windows)

## Release guard and recovery

The API serves only the most recent closed Monday-to-Monday UTC cohort after a 24-hour grace period. It never falls back to another cohort. SQLite serializes the read and first decision with `BEGIN IMMEDIATE`. The guard retains the most recent decision and its cohort as a high-water mark. A separate keyed witness authenticates that state. Membership fingerprints bind the owner domain, cohort, ordered observation keys, and unanswered flags, without persisting rows or counts.

Reopening an unchanged snapshot can return the original result after restart. Changed membership or flags permanently withdraw that cohort even when counts coincide. An initially withheld cohort cannot later become visible. The witness is replaced before the SQLite transaction commits. A crash between those writes leaves a mismatch and fails closed. A copied old SQLite backup with the current witness, a stale witness with the current SQLite file, and missing or corrupt state cannot authorize a new result. Keep the witness separate from SQLite and PostgreSQL backup sets in owner-only storage. A restored copy of both files is indistinguishable from their original state if an operator bypasses the restore procedure.

Before any restore or recovery, stop the dashboard. Preserve existing guard files for audit outside the active configuration. On known or uncertain rollback, initialize a new pair of guard paths and burn the current UTC week and all prior cohorts. Apply pending deletions and retention to a restored database before connecting the dashboard. Reusing a restored guard pair is unsafe. The same reset procedure applies to lost state or a guard-key change. Until this procedure is complete, serve with persistence disabled or leave operational results unavailable. The owner may remember a disclosed value or notice a withdrawal. The system withholds replacement counts. It cannot retract a result already delivered or guarantee detection of an unannounced privileged restore.

## Local commands

Run from the checkout root with the existing API extra. For optional database access, use a locked environment that also has the existing persistence extra.

Create an owner secret with the `siq-owner.` prefix followed by 32 random bytes encoded as unpadded URL-safe Base64. Keep it in the owner's local secret store. Set `SUPPORTIQ_DASHBOARD_OWNER_VERIFIER` to the SHA-256 hex digest of the complete secret. For persistence, set `SUPPORTIQ_DASHBOARD_GUARD_KEY` to a separate stable random key of at least 32 bytes in hex. Both variables belong to the launching process.

```powershell
uv run --locked --offline --no-sync python -m supportiq.dashboard_api serve
```

After the owner has provisioned PostgreSQL and approved its schema migration, initialize new guard paths in existing owner-only directories. Save the real owner and domain IDs in the launching session. The service prompts for the database password.

```powershell
$guardOptions = @('--domain-id', $OwnerDomainId, '--guard-db', $GuardDatabase, '--guard-witness', $GuardWitness)
uv run --locked --offline --no-sync python -m supportiq.dashboard_api initialize-guard @guardOptions
uv run --locked --offline --no-sync python -m supportiq.dashboard_api serve @guardOptions --database $Database --database-port $DatabasePort --owner-id $OwnerId
```

Use a separate terminal for a session request. The secret and bearer are handled in memory and are not printed. In Windows PowerShell, the protected prompt prevents the secret from appearing in terminal history.

```powershell
$secret = Read-Host 'Dashboard owner secret' -AsSecureString
$credential = [pscredential]::new('owner', $secret)
$grant = Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8766/v1/dashboard/session' -ContentType 'application/json' -Body (@{secret=$credential.GetNetworkCredential().Password} | ConvertTo-Json -Compress)
$auth = @{Authorization = "Bearer $($grant.token)"}
Invoke-RestMethod -Uri 'http://127.0.0.1:8766/v1/dashboard/status' -Headers $auth
Invoke-RestMethod -Method Delete -Uri 'http://127.0.0.1:8766/v1/dashboard/session' -Headers $auth | Out-Null
Remove-Variable secret, credential, grant, auth
```

The synthetic suite covers owner authentication, session limits and revocation, disabled persistence, denial, outage, bounded timeouts, suppression, concurrent disclosure decisions, membership changes, restart, and backup and restore safeguards. The native opt-in test requires the disposable bootstrap including the dashboard role and its synthetic password.

```powershell
uv run --locked --offline --no-sync python -m pytest -q tests/test_dashboard_security.py tests/test_dashboard_receipts.py tests/test_branch_coverage_checker.py
uv run --locked --offline --no-sync python -m pytest -q -s tests/test_postgres_persistence.py::test_dashboard_read_role_and_migration_rollback
```

## Verification

The focused regression run passed 38 tests. The full CPU suite passed 840 tests with 14 optional skips. All three 85% pure branch gates passed at 2,123/2,492 aggregate (85.1926%), 479/502 enrolled (95.4183%), and 127/128 schemas (99.2188%). The CPU report excludes execution of native PostgreSQL. Some process entry point and HTTP error-handling branches remain unexercised. Ruff, offline lock consistency, and whitespace checks passed.

Two tests passed on disposable PostgreSQL 17.12, including role denials after deliberately overriding the default read-only transaction setting, owner/domain mismatch, and the revision 0004 downgrade and re-upgrade. Downgrade preserved the operational observation and owner binding. Shutdown was verified. Backup tests restored actual copies of the SQLite ledger or witness. The source database restore boundary was exercised with a synthetic recovered population, and the operator procedure remains required for a real restoration. No production database was migrated.
