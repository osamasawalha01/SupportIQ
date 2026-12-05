# Stage 4.1 retrieval budget acceptance

The experiment compared the deployed 2,000-estimated-token evidence pack against the 3,000-token profile. The owner accepted the results and promoted 3,000 as the runtime default. The promoted profile pins the byte hash of the original configuration and can override only the evidence budget. The corpus, index, BM25 parameters, Qwen3 encoder, equal-weight RRF, branch and fused candidate limits, pack order, evidence restrictions, and API and UI contracts are shared. The original retrieval configuration and its evaluation receipt remain unchanged. [2,000-token baseline](../config/retrieval/cloudflare-selected.json) · [Original receipt](../reports/retrieval/cloudflare-dense/summary.json)

## Offline replay and UI check

The replay verifies saved rankings and submits all 240 development formulations per profile through FastAPI with the live retriever replaced by those ranked hits. It scores all-required source evidence for the 120 answerable formulations, including 48 multi-document, using the existing mapping and scorer. It checks every response against the expected rank, excerpt, source spans, canonical URL, attribution, eligibility, and budget. The largest responses and responses with the most evidence cards pass through the existing 256 KiB response reader and Streamlit renderer in English and Arabic. Streamlit removes whitespace on otherwise blank HTML lines. The check preserves all nonblank excerpt text, including code indentation.

| Development replay | Selected 2,000 | Candidate 3,000 |
| --- | ---: | ---: |
| Complete evidence | 93/120 | 99/120 |
| Multi-document complete evidence | 26/48 | 30/48 |
| English / MSA / Jordanian / mixed, each out of 30 | 24 / 23 / 22 / 24 | 26 / 24 / 24 / 25 |
| API payload p95 | 19,642 bytes | 26,331 bytes |
| Largest API payload | 25,262 bytes | 31,287 bytes |
| Most evidence items | 19 | 20 |

Six formulations gained complete evidence and none lost it. Coverage, response validation, and UI rendering passed for the replay. These are development evidence metrics. Answer correctness, clarification, abstention and generated citation support remain unmeasured in the evidence-first MVP.

## Matched runtime profile

Both profiles completed the same 30 serial loopback requests, with eight English, eight MSA, seven Jordanian Arabic, and seven mixed requests each. The run used the existing RTX 3060 Laptop GPU with 6,144 MiB, Python 3.12.12, and one evidence worker. All 30 pairs had identical fused ranking digests. Both API output lists matched the corresponding ranked input replay, including issue IDs, original rank, chunk ID and exact excerpt checksum.

| Runtime measure | Selected 2,000 | Candidate 3,000 |
| --- | ---: | ---: |
| Warm HTTP p50 / p95, 29 requests | 82.55 / 111.16 ms | 86.99 / 158.83 ms |
| Warm retrieval p95 | 107.45 ms | 155.46 ms |
| First HTTP request after readiness | 132.07 ms | 145.95 ms |
| Payload p50 / p95 | 15,937 / 21,703 bytes | 22,840 / 27,485 bytes |
| Peak API working set | 3.10 GiB | 3.10 GiB |
| Sampled peak board VRAM | 1,303 MiB | 1,303 MiB |
| Fresh process to readiness | 67.72 s | 22.60 s |

The candidate added 47.67 ms at warm HTTP p95 and 5,782 bytes at payload p95 in this run. It remained within the one-second latency gate. The candidate changed 29 of 30 evidence lists, adding 108 excerpt occurrences and displacing three in three requests. A larger rank-order budget can fit a higher-ranked chunk that displaces a shorter one. The fixed-ranking development replay found no all-required evidence loss. Neither live arm was separately graded for evidence sufficiency.

The candidate restarted and reopened the verified index in 22.61 seconds. Switching back to the selected profile reopened it in 19.14 seconds. Both reproduced the respective first response and ranking digest. These were fresh processes in sequence with the operating-system file cache left intact. The shorter candidate startup does not establish a budget-related startup improvement. No OOM, API errors, response truncation, or evidence restriction violations were observed. Existing synthetic tests cover empty evidence, invalid requests, blocked citation URLs, busy workers, and deadlines. Two preliminary harness starts produced no profiled responses. The completed run used a file signal for graceful shutdown, avoiding blocking reads from child stdin during Windows dependency initialization.

The 3,000-token profile met the measured development and serial-runtime gates and is now the default. The comparison used one laptop and serial traffic. Broader latency and resource performance remain unmeasured. [Machine-readable report](../reports/mvp/evidence-budget-candidate/summary.json)

## Regression verification

The Windows CPU suite passed 732 tests in 74.31 seconds and skipped five optional Qdrant tests because the CPU environment omits the client. The installed dense runtime verified index reopen in the live comparison. Statement coverage was 6,787/7,365 (92.15%). Pure branch coverage passed the established 85% gates at 1,909/2,174 aggregate (87.8105%), 418/436 enrolled (95.8716%), and 80/80 schemas (100%). Ruff lint and format checks, offline dependency-lock consistency, and whitespace checks passed.

After promotion, the default profile reached readiness in 25.10 seconds and returned the same ranking and eligible evidence as the accepted 3,000-token profile on both smoke requests, one English and one mixed. The targeted promotion run passed 63 API, UI, and retrieval tests, including explicit rollback selection and receipt identity checks. The paired performance experiment was retained as recorded.

## Reproduce on Windows

Use the configured environments, existing verified release, local Qdrant index and Qwen3 encoder. The matched hardware profile needs the loopback API port free and Ollama stopped. It uses the same 30 Stage 3.4 queries, startup warm-up, GPU and worker policy for each arm. It takes separate startup and readiness measurements, records each response before scoring parity, and reopens the candidate once before switching back to the selected profile. Raw logs and per-request receipts stay in the ignored output directory. The commands below use only local inputs and loopback HTTP.

```powershell
$env:STREAMLIT_BROWSER_GATHER_USAGE_STATS = 'false'
& '.venv/Scripts/python.exe' -B scripts/replay_stage41.py
& 'data/processed/retrieval/.venv-dense/Scripts/python.exe' -B scripts/profile_stage41.py data/processed/stage4.1/reproduction
```

The reproduction directory must be new. To run a targeted smoke against the accepted 3,000-token live receipts, use the output from a prior paired profile. The smoke takes a fresh default service through startup and one English and one mixed-language request.

```powershell
& 'data/processed/retrieval/.venv-dense/Scripts/python.exe' -B scripts/profile_stage41.py data/processed/stage4.1/default-smoke --verify-default data/processed/stage4.1/reproduction/candidate-receipts.json
```

For normal use, start the evidence API without a profile flag. To roll back, stop that process and restart with `--profile selected`. The UI uses the same loopback endpoint in both modes.

```powershell
& 'data/processed/retrieval/.venv-dense/Scripts/python.exe' -B -m supportiq.evidence_api
# Rollback after stopping the default process
& 'data/processed/retrieval/.venv-dense/Scripts/python.exe' -B -m supportiq.evidence_api --profile selected
```
