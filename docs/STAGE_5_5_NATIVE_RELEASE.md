# Stage 5.5 native release acceptance

## Frozen capacity protocol

Use the promoted 3,000-estimated-token evidence profile, one native retrieval worker, and existing request deadlines. Test the default PostgreSQL-free release first. A client attempt sends one request using a new loopback HTTP connection. Warm with four serial searches, one per formulation. Verify readiness and use the same pinned release before and after the run.

Two clients begin each of 30 waves together. Complete one wave before beginning the next, with a 100 ms pause between waves. Cycle in fixed order through “What does Cloudflare Error 522 mean?”, “ماذا يعني خطأ Cloudflare 524؟”, “شو يعني Error 521؟”, and “كيف أتحقق من DNS proxy status؟”. Assign consecutive positions to the clients and repeat the list. This is 60 attempts. Count final HTTP 200 responses whose evidence and provenance pass validation as successful, explicit 503 busy as saturation, and everything else as an unexpected failure. Require at least 30 successes and at least 50% completion, warm evidence HTTP p95 at most one second among successes, zero unexpected failures and provenance violations, and recovery on a single search after the last wave. Report the latency of busy responses separately, successful throughput per wall-clock second, attempted throughput, and all denominators. The 50% bound characterizes one useful response per pair under deliberate overlap. It does not promise two searches can execute in parallel.

Only consider four clients if the two-client run passes, at least 90% of requests succeed, and resource monitoring shows sufficient additional headroom. Use the same 30-wave design for any approved escalation. Keep the hard memory, commit, freshness, and paging safeguards. Record the reason for omitting a tier. Feedback and owner dashboard performance retain their accepted serial limits. If separately profiled, report their own workload and results with the same success and saturation separation. Never infer concurrent feedback throughput from the search-only trial.

## Package and provision

Run the packaging tools from a trusted SupportIQ checkout with Python 3.12.12 and uv 0.12.7. Build the React distribution from the exact source commit with the Node and npm pins in the frontend runbook. Compare independently built package manifests and release archives. Keep the release manifest checksum in a separate, trusted release receipt and give that value to the verifier. A checksum copied from beside an untrusted archive does not establish origin. Verify and extract into a new private directory using the reviewed tool. The application archive uses a small explicit Git allowlist and includes empty tracked package files, lockfiles, React assets, benchmark-derived aggregate receipts, migrations, and notices. Models, indexes, raw data, full benchmarks, logs, databases, and keys stay outside it. Only the approved public model, corpus, and index are copied into a disposable evidence workspace.

```powershell
$commit = git rev-parse HEAD
$source = (Get-Location).Path
$release = Join-Path $source ('data/processed/release-' + [guid]::NewGuid())
New-Item -ItemType Directory $release | Out-Null
# Build frontend/dist from the unchanged frontend tree at $commit.
uv run --locked --offline --no-sync python -B -m supportiq.deployment build $source $commit frontend/dist "$release/package"
# The release operator records the independently verified manifest digest.
uv run --locked --offline --no-sync python -B -m supportiq.deployment archive "$release/package" $expectedManifest "$release/supportiq.zip"
uv run --locked --offline --no-sync python -B -m supportiq.deployment unpack "$release/supportiq.zip" $expectedManifest "$release/extracted"
uv run --locked --offline --no-sync python -B scripts/stage55_runtime.py "$release/extracted" $expectedManifest "$release/evidence" --retrieval-assets $source
```

Check the command exit code at every step and discard a failed staging directory. Provision the profile-specific locked environment and public assets separately before disconnecting. Use an environment outside the package or staged application directory. Keep the install cache outside that verified tree too. For a disconnected check, stop Ollama, PostgreSQL, and any existing evidence listener, disconnect networking, and run from the trusted tools checkout using the existing API-plus-dense Python environment. Point the tool at the trusted manifest digest. The trial requires port 8000 free and refuses active network adapters. This is deliberately an isolated acceptance procedure, independent of normal loopback operation alongside an internet-connected desktop.

```powershell
& $EvidencePython -B scripts/stage55_trial.py "$release/extracted" $expectedManifest "$release/evidence" "$release/acceptance"
```

The trial supervises the API with closed stdin, direct-to-file output, a unique stop file, and a 170-second readiness deadline. It checks the synchronized resource guard before launch and throughout startup and operation. It separates worker busy responses from operational failures. A Python audit hook denies and records non-loopback socket attempts without logging destinations. The disconnected adapter gate covers the test environment independently of the Python hook. The hook has no visibility into arbitrary native code. Inspect the acceptance receipt and the process exit after shutdown. A blocked trial does not authorize a retry with weaker guards.

### Run the existing candidate without Codex

Open PowerShell in the SupportIQ checkout under your normal Windows account. Close Ollama and stop any existing evidence listener or local PostgreSQL trial through their normal shutdown procedures. The trial uses the already installed dense environment and the staged candidate below. It performs no dependency synchronization or downloads.

```powershell
$candidate = (Resolve-Path 'data/processed/phase55-package-fc81647d57a34727abe710dfa8919c93').Path
$python = (Resolve-Path 'data/processed/retrieval/.venv-dense/Scripts/python.exe').Path
$expected = 'e7d7267c8c5440053b8f6f0d42bc08f94ec598335eb670ee347080484516c335'
$output = Join-Path $candidate ('disconnected-' + [guid]::NewGuid().ToString('N'))
```

Manually disconnect networking while keeping that PowerShell window open. The read-only check below must return zero. If an adapter still reports `Up`, leave the trial stopped and record the count. The runner applies the same gate independently.

```powershell
@(Get-NetAdapter -ErrorAction Stop | Where-Object Status -eq 'Up').Count
```

Run the trial and allow its cleanup to finish before reconnecting. Keep the output directory new so any earlier blocked trial remains available for diagnosis.

```powershell
& $python -B scripts/stage55_trial.py (Join-Path $candidate 'extracted') $expected (Join-Path $candidate 'evidence-runtime') $output
$trialExit = $LASTEXITCODE
if (Test-Path (Join-Path $output 'acceptance.json')) { Get-Content (Join-Path $output 'acceptance.json') }
"Exit code $trialExit. Local receipt directory $output"
```

The runner performs only the remaining default-profile offline smoke, the frozen two-client workload, and post-burst recovery after its preflight passes. It never starts Ollama or PostgreSQL. It does not start four clients automatically. Share the sanitized `acceptance.json` after reconnecting. Keep startup logs, detailed resource samples, and any failed-run diagnostics in the ignored local directory. If the two-client result reaches at least 90% completion and all latency, integrity, and resource gates pass, review the headroom before deciding whether to run four clients.

This archive is a candidate from `2d12750`. The final archive, its manifest checksum, and its identified Git commit must be regenerated and verified together from the eventual accepted release commit.

#### First disconnected attempt

The resource preflight passed and all adapters were disconnected. The service subprocess exited with code 1 during Python imports, before Uvicorn, model initialization, or CUDA. Its packaged source path lacked the new deployment tooling. The trial runner imported that tooling globally even though only the parent needs it. The previously accepted live runner used the checkout and already closed stdin with `DEVNULL`. The disconnected attempt used the same stdin setup. Its traceback establishes an import failure.

The runner now loads deployment verification only in the parent, identifies an early exit separately from the 170-second deadline, and records secondary shutdown errors in `cleanup_errors`. An import-only check against the unchanged staged candidate reproduced the original failure and verified the corrected child import. Six targeted tests passed. The trial was not repeated. No trial processes, port 8000 listener, or temporary stop directory remained.

## Operator profiles and recovery

- From the staged working root with the verified environment, use the existing `supportiq.evidence_api` entry point with `--frontend frontend/dist` for ordinary loopback evidence operation. The default 3,000-token configuration and evidence eligibility checks are the same as the accepted baseline. If PostgreSQL is disabled, no feedback capability should appear. Use the existing Streamlit commands when the React workspace is unavailable. [Evidence workspace](STAGE_5_2_EVIDENCE_WEB.md) · [Evidence runtime and rollback](STAGE_4_1_RETRIEVAL_RUNTIME.md)
- For owner views, start the CPU dashboard API on port 8766, then the trusted localhost HTTPS gateway. With operational reporting enabled, start native PostgreSQL first. Use an existing, locally trusted certificate matching localhost and keep the private key in owner-only storage. Use the system trust store and keep certificate verification enabled. End the browser gateway and API before stopping PostgreSQL. Start separate service windows on a constrained workstation. [Owner gateway](STAGE_5_3_OWNER_WEB.md) · [Dashboard API and trust boundaries](STAGE_4_5_PHASE_2.md)
- Keep database services loopback-only with SCRAM and separate migration, application, reviewer, and dashboard roles. Enter passwords through the existing interactive prompts and provision the dashboard verifier and guard key through the existing private process configuration. Keep credentials and local configuration outside package and log directories. Retain the 30-day observation and 90-day feedback maintenance instructions. Before an upgrade, take a protected, verifiable backup and rehearse any changed migration on a disposable copy. Recreate roles and database-level grants before attaching a restored database. Apply retention and replay deletions before reconnecting operational views. Initialize a fresh privacy guard through trusted-operator recovery so restored data cannot release already decided cohorts. [PostgreSQL operations](STAGE_4_3_PERSISTENCE.md) · [Verified restore](STAGE_4_6_ACCEPTANCE.md)
- Roll back application files by stopping the application and selecting the previous verified package and matching dependency environment. Roll back corpus release independently with the existing verified compare-and-swap pointer procedure, and start only a retrieval profile whose release and index pins agree. Roll back the database independently with schema compatibility verification or the isolated restore procedure. Reserve destructive downgrade-to-base for explicitly approved disposable or recovery work. [Corpus rollback](STAGE_1_7_4_RELEASES.md)
- The original missing feedback grant remains unresolved. For a recurrence, inspect the private, bounded JSONL diagnostics using the server-generated request ID. Check whether the server issued a grant, the database worker was busy or timed out, or commit was unconfirmed. Browser receipt needs separate client-side confirmation. Never copy queries, tokens, provider messages, or operational counts into an incident report. [Feedback diagnostics](STAGE_5_4_OBSERVABILITY.md)

## Acceptance evidence

| Requirement | Phase 5.5 evidence |
| --- | --- |
| Reproducible release archive | Two production React builds and two packages from tracked commit `2d127504601d88b46e3e70a6d11020874242fe01` matched. The application archive was **2,404,900 bytes**. Manifest SHA-256 `e7d7267c8c5440053b8f6f0d42bc08f94ec598335eb670ee347080484516c335`. ZIP SHA-256 `2620c4fa976f2087f9116a0b29daa0ea6c1a729194a07f29d47a2bdf79418302`. The second archive was extracted and verified against the independent first-build digest. This is a candidate from the approved source commit. Phase 5.5 tooling is still under review. |
| Retrieval assets | Staged workspace used **1,227,011,237 bytes** of file contents, excluding Python packages, backups, and runtime working files. Verified 152 articles, 1,243 Qdrant points, persisted vector checksum on reopen, and 3,000-token profile identity. This reopened the staged index on CPU without loading the encoder. |
| Packaged CPU dashboard and authorization | The extracted application authenticated a synthetic owner and served typed historical receipts with PostgreSQL and generation disabled. It served both English and Arabic React routes and denied an unauthenticated owner gateway session request. The checks ran in-process. Earlier guarded browser, live PostgreSQL, and privacy receipts remain the reference for those boundaries. |
| Packaged Streamlit and HTTPS | AppTest rendered both extracted Streamlit applications in English and Arabic and verified evidence empty-state behavior using a fixture. A TLS handshake using the packaged gateway's Uvicorn SSL context accepted a process-trusted localhost certificate and rejected untrusted and wrong-host certificates. The handshake ran in memory. The transient key and certificate were removed. Windows trust was unchanged. The earlier live browser HTTPS receipt remains valid. [Owner dashboard](STAGE_5_3_OWNER_WEB.md) |
| Offline runtime and readiness | The corrected trial passed with **85.828 s** live startup, under the 170-second deadline, and a successful bilingual smoke. The runner verified no active adapters at its network checkpoints. The Python audit hook recorded **zero non-loopback socket attempts**. The disconnected result does not establish general native-library network tracing or disconnected operation of every optional profile. |
| Bounded concurrent load | The frozen two-client trial finished **30/60 successful**, **30 explicit busy**, and **0 unexpected**. Successful p95 was **109 ms** and busy p95 **16 ms**. Throughput was **5.304 successful requests/s** and **10.608 total attempts/s**. Post-burst single-request recovery passed. This supports **one active search** with explicit backpressure. The 50% success rate passed the two-client gate and fell below the 90% escalation threshold. The owner accepted no four-client trial. |
| Resources and shutdown | Five preflight samples stayed at or above **6.021 GiB available RAM** and **9.973 GiB commit headroom**. Across 98 runtime samples, minimum available RAM was **3.345 GiB**, minimum commit headroom **4.802 GiB**, and maximum commit utilization **82.98%**. One interval peaked at **181.66 page-outs/s**. It did not sustain across five intervals, and no page-outs occurred below 2.5 GiB available RAM. No required counter was rejected after priming. Host CPU averaged **11.12%**, with **51.46%** sampled peak. Peak sampled disk read and write latency were **0.543 ms** and **1.165 ms**. Peak board VRAM was **1,293 MiB**. The service exited with code 0, logged completed shutdown, and released port 8000. No trial process or stop directory remained. |
| App and retrieval rollback | Verified the current candidate, an independently packaged earlier app at `4e5abf6`, then the current candidate again. The earlier frontend and dependency inputs matched, so the existing build was reused. This was package selection verification with no service attached. Preserve the verified 2,000-token profile and independently tested corpus pointer rollback. [Retrieval rollback](STAGE_4_1_RETRIEVAL_RUNTIME.md) · [Corpus rollback](STAGE_1_7_4_RELEASES.md) |
| Database and privacy recovery | Reused the Stage 4.6 native restore and deletion replay at migration `0004_dashboard_reads`, with role and privacy guard verification. No schema, role, or backup tooling changed. Concurrent feedback and dashboard capacity remain unmeasured. Manual bilingual screen-reader verification remains pending. [Stage 4 acceptance](STAGE_4_6_ACCEPTANCE.md) |
| Regression and portability | The accepted locked Windows CPU suite recorded **936 passed and 29 expected optional skips**. Its saved coverage was rechecked at **2,368/2,770 aggregate (85.4874%)**, **499/520 enrolled (95.9615%)**, and **127/128 schemas (99.2188%)**. The startup and reporting corrections affect the local trial script and its fixtures, outside the measured package source. The six trial regressions passed after the correction, so the prior CPU source coverage remains applicable. The package module is included in aggregate coverage at 63/80 branches. Ruff, formatting, and whitespace checks passed. Ubuntu confirmation for the eventual release commit remains pending. |
| Docker and production deployment | Deferred. No production migration, certificate trust change, model download, or operational deployment was performed. |

## Final release procedure after commit acceptance

Use a clean checkout at the exact accepted Git commit, including the Phase 5.5 tooling. Reuse the approved pinned Python and Node environments and verified provisioning caches. Review the staged archive notices and file inventory before distribution. Keep secrets, protected records, database backups, private benchmarks, and public model and index binaries outside the application archive.

1. From the clean checkout, record the full commit ID. Build React twice from the locked environment into separate ignored directories. Keep the command exit codes and use clean build outputs.
2. Run `supportiq.deployment build` twice with that commit and the two frontend outputs. Verify the commit and manifest digests match across builds. Run `supportiq.deployment archive` on each and compare ZIP SHA-256 checksums.
3. Record the commit, manifest checksum, and ZIP checksum in the owner-approved release receipt. Use that separately trusted manifest checksum to unpack the second ZIP into a fresh location. Verify that the packaged source commit matches the accepted commit, check the asset pins and reports, and perform a targeted startup smoke only if the final runtime bytes or configuration differ from the candidate.
4. Preserve the accepted candidate and its measurements under their existing identities. Keep the previous verified application package, required environment, and corpus/index pairing for rollback. Treat the final archive as a separate artifact. Do not label the candidate archive as the final release.
