# Stage 4.4 Phase 3 — Owner review and aggregate handoff

The review repository is optional and runs outside the evidence API. Deterministic review buckets are the only automated grouping path. The rejected metadata experiment and its frozen receipts remain unchanged. [Phase 2 comparison](STAGE_4_4_PHASE_2.md)

## Authorization and operational reads

Use one dedicated database per owner review domain. The migration creates narrow views for observation signals and detached feedback. The views omit capability digests, idempotency digests, and unrelated database content. The reviewer login can use these views and the review tables. The evidence API login has no access to them. The repository also verifies the configured owner and domain on every transaction. A feedback grant is insufficient for owner access. The role credential and owner context belong to trusted local operator code. Future UI authentication must establish this context server-side. Do not reassign a populated database to another owner.

For an existing installation, create the dedicated reviewer role as a cluster administrator before upgrading the schema. Fresh installations use the updated bootstrap file. Assign the password interactively using `psql` and `\password supportiq_reviewer`. Grant the role `CONNECT` only to the dedicated database. After the migration, use the migration role to provision one owner and domain in `supportiq.review_owner`. The role provisioning and Alembic revision were exercised on disposable PostgreSQL only.

Use `PostgresOwnerReview.read_signals` for owner drilldown and `read_buckets` for the review queue. Reads use a bounded repeatable-read snapshot. They fail closed above 10,000 observations instead of silently truncating. Source sections resolve against the original pinned release through `release_sections`. Resolve releases within the configured local corpus registry, and scope the lookup to the current read. Missing or invalid release metadata leaves the feedback unanchored. For legacy observations with multiple feedback rows, the view uses the latest feedback by timestamp and ID. Stage 4.3 feedback capabilities normally produce one feedback row per observation.

## Decisions, evidence, and deletion

Open cases from a current scoped observation with an unanswered or feedback signal. Decisions use controlled fields and revision checks under row locks. Confirmation of a corpus gap requires a release-matched, owner-approved public reproduction, a matching SHA-256 for its local artifact, and a checked section resolved from that release. Put only public or synthetic material in the curated reproduction directory. The checks verify artifact and source identity. The owner's review still establishes whether those sources support the decision.

Manual incident merges require affirmative owner authorization and both current revisions. Only open investigations with matching release and retrieval profile can merge. Both rows are locked in ID order, and member reassignment, removal of the absorbed case, and revision increment commit together. The survivor returns to investigation without inheriting a prior finding.

The review tables store controlled decisions, an optional public reproduction ID, and live foreign-key links. They hold no copies of source observations, citation text, or user material. Deletion of a supporting observation or selected feedback removes the linked case in the same transaction. This intentionally withdraws the whole case even when another member survives. It avoids carrying a disposition or evidence pointer derived from deleted material. The read path hides expired cases immediately. The existing retention purge removes the stored case when the expired observation is deleted. Old backups remain subject to the Stage 4.3 backup retention and deletion procedure.

## Dashboard handoff

The typed handoff returns fixed cells for persisted observations, no-evidence observations and detached feedback. It includes the time window, denominator unit, expiry, and suppression status. Small cells and complementary totals are suppressed together. Detached feedback never inherits retired release, profile or language dimensions. The repository derives counts from live links and saves no export or cache. The dashboard UI, any wider export surface, and cross-window privacy controls remain later work. Database errors surface as review unavailability and leave evidence search independent of persistence.

## Verification

The disposable PostgreSQL 17.12 run passed two tests covering upgrade, downgrade and re-upgrade, role denial, scope and release checks, owner merges, proof tamper rejection, concurrent revision conflicts, deterministic reads, suppression, deletion and expiry. A separate check against the stopped trial database returned the typed unavailable error. Shutdown was verified. The tests used synthetic records and a synthetic pinned-section resolver. The production resolver verifies the original release on disk and was not included in the database timing.

Final CPU verification passed 810 tests with 12 optional skips. Pure branch coverage passed the existing 85% gates at 2,038/2,380 aggregate (85.63%), 429/448 enrolled (95.76%), and 117/118 schemas (99.15%). The optional native tests above ran separately. Ruff and whitespace checks passed.

For 20 serial reads of a 105-row synthetic snapshot, p95 was **3.19 ms** including the owner check, database query, and row materialization. The local PostgreSQL trial peaked at **174.42 MiB** aggregate process working set across up to ten processes, with **5.15 GiB** minimum sampled available host RAM and **48.20 MiB** final disposable cluster footprint. The working-set sum can include shared pages. These figures exclude grouping, source verification, and GPU retrieval. The accepted Phase 2 grouping benchmark remains **0.050 seconds** and **0.95 MiB** on 10,000 preloaded rows. [Grouping measurements](STAGE_4_4_PHASE_2.md#engineering-checks)

To repeat the native tests, use the disposable setup in the [PostgreSQL runbook](STAGE_4_3_PERSISTENCE.md#installation-and-verification-on-windows), assign the reviewer role a separate test password, then run the two targeted tests. They must run in a disposable database on a non-default loopback port. The first test exercises a destructive downgrade and re-upgrade.

~~~powershell
uv run --locked --offline --no-sync python -m pytest -s -q tests/test_postgres_persistence.py::test_upgrade_downgrade_and_reupgrade tests/test_postgres_persistence.py::test_owner_review_native
~~~

## Final acceptance review

The actual pinned local Cloudflare release was verified offline. The resolver mapped all **1,243 chunks from 152 documents** to **1,210 source sections**. The check matched each section to the chunk's document, source revision, and heading line path. It loaded no retriever or model.

The CPU coverage report omits the optional PostgreSQL path. The earlier native test covers owner and domain denial, a cross-release merge rejection, proof tampering, competing revisions, role denial for capability storage, and withdrawal after deletion and expiry. The final native regression adds direct role permission checks and a transaction rollback check. A duplicate case opening must roll back the newly inserted case after its member conflicts. The native one-step downgrade from revision 0003 to 0002 checks that observations, citations, feedback, and an existing capability survive and that authorized identical replay still works. Re-upgrade recreates empty review state and requires owner provisioning again. No migration was applied to a production database.

The reviewer role is a trusted dedicated local credential. Application code supplies the owner and domain context and enforces lifecycle and approval rules. Direct access to the reviewer credential carries review-table write permissions. Stage 4.5 must keep that credential server-side. The reviewer cannot read capability digests, mutate the operational feedback table, alter the owner registry, or create objects in the application schema. The evidence application role cannot read or write review storage.

### Aggregate differencing limitation

Current complementary suppression applies within a single returned snapshot. It does not protect arbitrary overlapping windows or comparisons across refreshes. For example, two visible windows can report 8 searches with 4 no-evidence outcomes and 7 searches with 3 no-evidence outcomes. If the windows differ by one observation, subtraction reveals that observation's outcome even though all four counts exceed the three-record threshold. Detached feedback counts are also susceptible to window differencing.

Stage 4.5 should keep the interface owner-only and use fixed, nonoverlapping UTC reporting cohorts instead of exposing arbitrary window and filter combinations. Before broader sharing, test overlap, complementary totals, and differences across snapshots after refresh or deletion. Existing suppression alone does not justify public exports.

The production review repository imports deterministic buckets only. The rejected candidate remains callable from the offline evaluator, with its frozen inputs and receipts preserved. No automatic merge route, corpus update, or dashboard was added.

Final CPU regression passed **810 tests with 13 optional skips**. Pure branch coverage was **85.63% aggregate, 95.76% enrolled, and 99.15% schemas**. The new permission and rollback test passed separately on disposable PostgreSQL, and trial shutdown was verified. This acceptance review did not rerun the accepted grouping, database latency, or combined runtime benchmarks.
