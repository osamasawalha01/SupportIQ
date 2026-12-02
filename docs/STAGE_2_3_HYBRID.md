# Stage 2.3 · Offline hybrid retrieval

**Status · Owner review pending.** These development experiments compare two BM25–dense hybrids on the existing verified release, benchmark, and evidence mappings. The three committed standalone runs provide the reference results. [Approved plan](STAGE_2_RETRIEVAL_PLAN.md) · [Standalone comparison](../reports/retrieval/cloudflare-dense/summary.json) · [Hybrid aggregate](../reports/retrieval/cloudflare-hybrid/summary.json)

## Implementation

- **Rank fusion.** BM25 and one dense branch each supply up to 20 scoped candidates. Equal-weight reciprocal rank fusion adds `1 / (60 + rank)` for each branch where a chunk appears, with ranks starting at one. This compares ordinal positions across BM25 and cosine retrieval. The retriever deduplicates by chunk ID, breaks ties by that ID, and keeps the top 20 verified chunks with their original provenance and restrictions. [RRF implementation](../src/supportiq/data/hybrid_retrieval.py) · [Configuration](../config/retrieval/cloudflare-rrf.json) · [Original RRF paper](https://cormack.uwaterloo.ca/cormack/cormacksigir09-rrf.pdf)
- **Replay first.** The replay loader validates the committed configuration, corpus manifest, benchmark checksum, dense model and index identities, and canonical ranking digests. It checks all 240 ordered formulation keys, branch statuses, and in-scope candidate lists. Replay uses ordinal positions. The live runner builds the same BM25 branch and opens the existing verified Qdrant index for one dense model at a time. [Archive validation](../src/supportiq/data/hybrid_evaluation.py) · [Hybrid runner](../src/supportiq/data/hybrid_baseline.py)
- **Branch outcomes.** A valid empty list contributes no candidates, so the other successful branch still contributes. Operational failures and timeouts have distinct statuses and produce no fused evidence. Invalid evidence, duplicate IDs within a branch, and scope violations abort verification. The evaluator uses the same whole-chunk packer, evidence rules, and 2,000 estimated-token budget as the standalone runs. [Evidence scorer](../src/supportiq/data/retrieval_evaluation.py)

## Development results

All five methods used the same 240 formulations. Evidence scores use the 120 answerable formulations, including 48 on multi-document groups.

| Method | Passage recall @5 / @10 | Fact recall @5 / @10 | MRR @10 | Binary gold nDCG @10 | All facts @5 / @10 | Packed all facts |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| BM25 | 68.11% / 81.14% | 61.25% / 75.83% | 0.639 | 0.620 | 63 / 86 | 84/120 |
| BGE-M3 | 72.33% / 82.28% | 67.08% / 76.25% | 0.704 | 0.664 | 71 / 85 | 81/120 |
| Qwen3-Embedding-0.6B | 68.36% / 77.17% | 63.75% / 71.25% | 0.663 | 0.622 | 66 / 78 | 78/120 |
| BM25 + BGE-M3 | 79.36% / 84.00% | 72.50% / 78.33% | 0.721 | 0.685 | 79 / 88 | 88/120 |
| BM25 + Qwen3 | 77.14% / 87.19% | 73.75% / 84.17% | 0.680 | 0.679 | 81 / 95 | 93/120 |

| Packed all facts | BM25 | BGE-M3 | Qwen3 | BM25 + BGE-M3 | BM25 + Qwen3 |
| --- | ---: | ---: | ---: | ---: | ---: |
| English | 24/30 | 24/30 | 22/30 | 23/30 | 24/30 |
| Modern Standard Arabic | 19/30 | 19/30 | 20/30 | 20/30 | 23/30 |
| Jordanian Arabic | 19/30 | 17/30 | 16/30 | 21/30 | 22/30 |
| Mixed Arabic–English | 22/30 | 21/30 | 20/30 | 24/30 | 24/30 |
| Multi-document | 25/48 | 23/48 | 18/48 | 26/48 | 26/48 |
| Groups succeeding in all four languages | 18/30 | 15/30 | 13/30 | 17/30 | 19/30 |

| Paired packed evidence gains / losses | Against BM25 | Against BGE-M3 | Against Qwen3 |
| --- | ---: | ---: | ---: |
| BM25 + BGE-M3 | 9 / 5 | 11 / 4 | 16 / 6 |
| BM25 + Qwen3 | 12 / 3 | 19 / 7 | 17 / 2 |

The Qwen hybrid achieved the highest packed evidence coverage and improved MSA by four and Jordanian Arabic by three formulations against BM25. BGE hybrid had the higher MRR. Both recovered only one additional multi-document formulation against the BM25 total. Paired gains coexist with losses, including an English regression in the BGE hybrid.

### Where evidence was lost

| First failing stage among answerable formulations | BM25 + BGE-M3 | BM25 + Qwen3 |
| --- | ---: | ---: |
| A branch execution failed or timed out | 0 | 0 |
| Candidate union lacked complete evidence | 12 | 17 |
| Fusion cut complete evidence from the top 20 | 9 | 2 |
| Context packing dropped required evidence | 11 | 8 |
| Packed evidence complete | 88 | 93 |

The first failing stage is exclusive. This distinguishes a missing candidate from an available candidate lost before the model's context. At that stage, 24 BGE hybrid and 20 Qwen hybrid formulations had a partially present joint evidence option. Eleven and twelve multi-document formulations respectively had at least one fully supported fact and another missing. The exercised gold mappings required no article-restriction complements. A synthetic fixture confirms that a restricted option stays incomplete when its declared support is missing.

Fusion consolidated 1,540 shared BGE-branch candidates and 1,589 shared Qwen-branch candidates across 240 queries. Packed context still included 10 and 9 exact-text duplicates under distinct IDs respectively, plus one overlapping same-document pair per hybrid. No context-packing loss contained either duplicate type, so the data do not attribute context-budget misses to these duplicates. Identical text at distinct pinned sources remains distinguishable by provenance.

The lexical branch returned 20 valid empty lists in both runs. The dense branch returned candidates for all 240 formulations, so every hybrid query returned candidates. Candidate presence supplies no answer or workflow quality claim. The single depth and rank constant were used throughout. Reranking was deferred because the stronger hybrid's largest loss category was missing candidate evidence, which a reranker cannot recover from the same pool.

## Live parity and resource use

One fresh offline GPU process per hybrid verified both branch rankings and statuses against replay for all 240 formulations. Fused rankings, packed IDs, scores, and diagnostics matched exactly. Both live runs recorded zero branch execution failures and zero timeouts. The table reports one live timing sample per hybrid on the RTX 3060 with FP16 and concurrency 1. Four warm-up queries were excluded. End-to-end times cover the two sequential retrieval branches and fusion through return of the fused candidates. Context packing and scoring run afterward.

| Live measure | BM25 + BGE-M3 | BM25 + Qwen3 |
| --- | ---: | ---: |
| Setup including verified inputs, archives, and model load | 91.99 s | 22.67 s |
| First retrieval after setup | 803.59 ms | 810.37 ms |
| Warm end-to-end p50 / p95 | 38.59 / 50.66 ms | 80.99 / 123.68 ms |
| Warm lexical p50 / p95 | 0.77 / 3.29 ms | 0.74 / 3.01 ms |
| Warm dense encoding p50 / p95 | 18.35 / 25.89 ms | 60.99 / 97.32 ms |
| Warm vector search p50 / p95 | 18.09 / 26.11 ms | 18.33 / 24.75 ms |
| Warm fusion p50 / p95 | 0.046 / 0.069 ms | 0.044 / 0.057 ms |
| Peak process working set | 4,266 MiB | 3,155 MiB |
| Peak GPU reservation | 1,114 MiB | 1,170 MiB |

The Qwen hybrid gained nine packed successes over BM25 and took longer per query. Fusion added under 0.07 ms at p95 in both runs. Single-process cold setup varied and was measured once per model. Measurements apply to this laptop and the pinned development data. They establish no held-out or end-to-end answer results.

## Verification

The focused hybrid, dense, and lexical regression suites passed 41 tests. In the owner's saved 523-test run, aggregate pure branch coverage was 1,548 of 1,722 destinations (89.89547038%). The enrolled hybrid fusion, archive and diagnostic evaluation, and shared evidence modules covered 82 of 82 destinations and each passed the 85% gate. Fixtures cover shared IDs, ties, invalid scope, incomplete archives, missing complements, and the difference between empty branches, errors and timeouts. [Regression tests](../tests/test_hybrid_retrieval.py)

`hybrid_baseline.py` has no automated coverage in that run (0 of 134 statements and 0 of 22 branch destinations). Successful replay and live experiments exercised the runner for both hybrids. CLI failure branches for invalid archive filenames, mismatched reference pins, stale index receipts, and report-write errors remain uninstrumented. The runner checks these identities before retrieval and opens reports exclusively to protect existing outputs. Automated tests cover the underlying archive validation, index verification, and retrieval failure handling. The documented parity assertion is required when accepting a live report. The closeout used the saved coverage database.

## Reproduce from PowerShell

Run from the repository root with read access to the active release. The default ignored archives are `bm25-final-a.json`, `dense-bge-m3-eval-a.json`, and `dense-qwen3-0.6b-eval-a.json` under `data/processed/retrieval`. Use `--archives BM25.json BGE.json QWEN.json` to supply other filenames in that directory if their ranking digests match the committed receipts. Replay requires the base environment and uses no GPU.

```powershell
$runId = [guid]::NewGuid().ToString('N')
foreach ($model in @('bge-m3', 'qwen3-0.6b')) {
    uv run --locked --offline --no-cache --no-sync python -B -m supportiq.data.hybrid_baseline replay $model --output "data/processed/retrieval/$runId-$model-replay.json"
    if ($LASTEXITCODE -ne 0) { throw "Replay failed for $model." }
}
```

For live parity and timings, use the already provisioned Stage 2.2 environment and its existing verified models and indexes.

```powershell
$env:UV_PROJECT_ENVIRONMENT = Join-Path (Get-Location).Path 'data\processed\retrieval\.venv-dense'
$env:UV_PYTHON_DOWNLOADS = 'never'
$env:HF_HOME = Join-Path (Get-Location).Path 'data\processed\retrieval\hf-cache'
$env:HF_HUB_DISABLE_TELEMETRY = '1'
foreach ($model in @('bge-m3', 'qwen3-0.6b')) {
    uv run --locked --offline --no-cache --no-sync python -B -m supportiq.data.hybrid_baseline live $model --output "data/processed/retrieval/$runId-$model-live.json"
    if ($LASTEXITCODE -ne 0) { throw "Live verification failed for $model." }
}
@'
import json
import sys
from pathlib import Path

root = Path("data/processed/retrieval")
for model in ("bge-m3", "qwen3-0.6b"):
    replay, live = [
        json.loads((root / f"{sys.argv[1]}-{model}-{mode}.json").read_bytes())
        for mode in ("replay", "live")
    ]
    assert live.pop("live_branch_mismatches") == 0
    live.pop("runtime")
    assert live == replay and len(replay["ranked_and_packed"]) == 240
    print(model, "matched all branch rankings and fused results")
'@ | uv run --locked --offline --no-cache --no-sync python -B - $runId
if ($LASTEXITCODE -ne 0) { throw 'Hybrid parity check failed.' }
```
