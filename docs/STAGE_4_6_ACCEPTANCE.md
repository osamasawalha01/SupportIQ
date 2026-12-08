# Stage 4 closeout and end-to-end acceptance

**Status on December 8, 2026 · The owner accepted all nine Stage 4.6 checks.** Stage 4 engineering is complete for the trusted local evidence-first MVP. The integration used real HTTP, frozen CPU retrieval inputs, and disposable PostgreSQL 17.12. Earlier receipts retain the live retrieval, development evaluation, and serial performance measurements.

## Acceptance matrix

| Requirement | Accepted evidence reused | Stage 4.6 result |
| --- | --- | --- |
| Promoted retrieval, citation eligibility, and provenance | The 3,000-token replay covered 99/120 answerable and 30/48 multi-document formulations, with six gains and zero losses. [Stage 4.1](STAGE_4_1_RETRIEVAL_RUNTIME.md) | The evidence API packed two saved ranked inputs and an explicit synthetic empty ranking. The English and Jordanian Arabic inputs issued 13 and 18 excerpts. The empty input issued none. The returned excerpt, canonical URL, pinned source ranges, license, and attribution matched the verified release. No emitted passage required additional evidence. |
| Reproducible evaluation | The 240-formulation receipt replayed byte-for-byte and the local MLflow import was idempotent. [Stage 4.2](STAGE_4_2_DEVELOPMENT_EVALUATION.md) | The authenticated dashboard returned the verified retrieval receipt and reported runtime generation disabled. The blind packet for seven cases and 28 formulations is ready. Independent adjudication and held-out validation remain pending. |
| Secure feedback, transactions, and evidence service independence | Native capability and role tests, database recovery, and PostgreSQL-free cold-start checks passed. [Stage 4.3](STAGE_4_3_FEEDBACK.md#stage-43-closeout) | HTTP rejected forged and expired capabilities and a citation from another observation. Two submissions overlapped under a native PostgreSQL lock. The first saved, the overlapping request returned unavailable, identical replay succeeded, and conflicting replay was rejected. Exactly one feedback record persisted with the issued citation, corpus, and profile identities. During a real database outage, evidence search returned the same excerpts without an observation capability and feedback returned unavailable. The original submission replayed successfully after restart. |
| Deterministic buckets, source resolution, and owner control | Native rollback, role, revision, and withdrawal tests passed. The pinned section resolver was verified separately. Automated merging was rejected at 46.15% precision. [Stage 4.4](STAGE_4_4_PHASE_3.md) | The same persisted feedback observation resolved to the pinned section. Repeated reads returned identical buckets for one linked feedback signal and three no-evidence observations. The owner opened the case and moved it to investigation. A foreign owner, a stale revision, and an unsupported gap confirmation were rejected. |
| Dashboard authorization, outage recovery, and privacy | Native role, expiry, outage, and withdrawal verification passed, including PostgreSQL-free access to historical receipts. The 10,000-observation CPU profile met all gates. [Stage 4.5](STAGE_4_5_CLOSEOUT.md) | A feedback capability could not authorize the dashboard. The first owner read disclosed **3/7** under a controlled SQL lock overlap. The competing request returned unavailable without counts, and the guard recorded one decision. A real PostgreSQL outage withheld counts while historical receipts stayed available. Restart restored the unchanged **3/7** result before deletion. |
| Retention, deletion, and capability revocation | Native retention and explicit-deletion tests passed. Review and dashboard withdrawal passed separately. [Stage 4.3](STAGE_4_3_FEEDBACK.md) · [Stage 4.5](STAGE_4_5_CLOSEOUT.md) | The purge removed two aged observations and one expired feedback record. Younger retained feedback lost its observation and citation links. Deletion of the reviewed observation withdrew its dependent case and revoked its feedback capability. Three of the six remaining observations had no evidence. The dashboard returned `suppressed` with the value omitted even though both groups still met the small-count threshold. |
| Current-schema backup and restore | Stage 4.3 restored the earlier operational schema. Stage 4.5 exercised guard backup mismatch and simulated a restored population. [Persistence](STAGE_4_3_PERSISTENCE.md) · [Guard recovery](STAGE_4_5_PHASE_2.md#release-guard-and-recovery) | A real custom-format dump restored revision `0004_dashboard_reads` in a separate disposable database. The trial reapplied database grants, replayed deletion and retention before serving, and verified that the deleted case and capability were absent. The dashboard role retained its narrow read access and lacked base-table and temporary-object privileges. A new guard initialized under the trusted-operator procedure withheld the previously disclosed cohort. |
| Privacy, accessibility, and regression | Browser checks covered bilingual layout, keyboard navigation, semantic tables, and provenance. The final CPU suite passed 865 tests with 14 optional skips. [Dashboard UI](STAGE_4_5_PHASE_3.md) · [CPU regression](STAGE_4_5_CLOSEOUT.md) | The trial application logs excluded the tested query and credentials. Dumps, guard state, and raw traces remain in ignored local storage. The installed speech voices were English-only, so manual bilingual screen-reader verification remains pending. The unchanged production and test code retains pure branch coverage of 2,175/2,548 aggregate (85.3611%), 491/514 enrolled (95.5253%), and 127/128 schemas (99.2188%). |

## Memory safeguards and retained performance

| Preflight | Minimum available RAM | Result |
| --- | ---: | --- |
| Initial synchronized screen | 4.858 GiB | Passed |
| First disposable provisioning window | 4.799 GiB | Passed |
| First evidence window with PostgreSQL running | 4.688 GiB | Blocked |
| Second disposable provisioning window | 4.840 GiB | Passed |
| Second evidence window with PostgreSQL running | 4.642 GiB | Blocked |
| Resume at 14:37 Asia/Amman | 4.463 GiB | Blocked before provisioning |
| Resume at 14:44 Asia/Amman | 6.744 GiB | Passed |
| Successful run, provisioning | 6.618 GiB | Passed |
| Successful run, evidence API window | 6.433 GiB | Passed |
| Successful run, dashboard API window | 6.404 GiB | Passed |
| Successful run, restored dashboard window | 6.346 GiB | Passed |

The blocked attempts respected the 4.7 GiB startup gate and left no trial services running. Across 63 synchronized samples in the successful run, the minimum available RAM was **6.303 GiB**, minimum commit headroom was **12.675 GiB**, maximum commit utilization was **56.61%**, and measured page-outs were zero. No required counters were rejected after priming. All trial listeners closed and PostgreSQL shutdown was verified.

| Retained serial gate | Accepted measurement | Limit |
| --- | ---: | ---: |
| Evidence HTTP p95 with feedback enabled | 207.61 ms | 1,000 ms |
| Feedback HTTP p95 | 27.16 ms | 300 ms |
| Grouping at 10,000 preloaded rows | 0.050 s and 0.95 MiB | 5 s and 256 MiB |
| Dashboard aggregate API p95 | 98.97 ms | 500 ms |
| Dashboard refresh p95 | 206.25 ms | 2,000 ms |
| Incremental dashboard process-tree working set | 213.28 MiB | 512 MiB |

The two controlled overlaps verify correctness under lock contention. Concurrent-load throughput and latency remain unmeasured. The frozen-input integration verifies HTTP, persistence, and evidence handling. Live retrieval performance remains covered by the earlier accepted receipts. Generated-answer quality, independent adjudication, held-out validation, and production scalability remain outside the Stage 4 evidence. Recovery still depends on a trusted operator when both guard files were restored or their history is uncertain.

The Stage 4.3 combined receipt records the completed search and feedback workload, followed by a resource block during a separate PostgreSQL-free startup. The successful cold-start receipt supplies the PostgreSQL-free verification. The Stage 4.6 closeout reused the accepted CPU suite and native, browser, and performance results. Executable production code and tests remain unchanged.

## Reproduction and receipts

The local harness and receipts are in ignored `data/processed/` storage on the trial workstation. From the checkout root, run the harness with the existing locked CPU and persistence environments and free loopback ports 8000 and 8766. The runner enforces the synchronized gates before provisioning and each service window. The evidence and dashboard APIs use sequential windows. Owner review runs through its dedicated repository role. All database data and credentials are disposable.

```powershell
.\.venv\Scripts\python.exe -B data/processed/stage46-acceptance.py
```

The successful run's first and last synchronized samples were recorded at 14:44:58 and 14:46:00 Asia/Amman. The completed check record and backup were verified by SHA-256.

| Receipt in `data/processed/stage46-run-d4c4b62b75d346ef9cf82b38f478f133/` | SHA-256 |
| --- | --- |
| `summary.json` | `9ea4e1d3558137973074da790990544d508903a7547022abd3837f2db5825ad3` |
| `resources.jsonl` | `7b0edf69492edc79aeba77f98cfefd3faf9b6803e729ea72c6d75e9bfce21de0` |
| `synthetic-backup.dump` | `8643199873eaa9b5bf197276d9cd1f1aa37a572283473c2b09a945322fce6ad7` |
