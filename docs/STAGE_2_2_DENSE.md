# Stage 2.2 · Offline dense retrieval

**Status · Owner review pending.** This stage compares BGE-M3 and Qwen3-Embedding-0.6B against the committed BM25 baseline on the pinned public development inputs. [Approved plan](STAGE_2_RETRIEVAL_PLAN.md) · [BM25 baseline](STAGE_2_1_BM25.md) · [Machine-readable comparison](../reports/retrieval/cloudflare-dense/summary.json)

## Runtime and model choices

- The optional `dense` extra is isolated from the original development environment. The tested pins are PyTorch `2.10.0+cu128`, FlagEmbedding `1.3.5`, Transformers `4.57.6`, and Qdrant client `1.16.2`. The NVIDIA driver is 610.62 on Windows 11 with Python 3.12.12. An FP16 CUDA kernel and synthetic XLM-R and Qwen3 architectures ran on the RTX 3060 Laptop GPU at compute capability 8.6 before model acquisition. [Dependency declaration](../pyproject.toml) · [Official PyTorch wheel index](https://download.pytorch.org/whl/cu128/torch/)
- BGE-M3 uses FlagEmbedding's dense CLS pooling with no query prefix. Qwen3 pools the last token of each single, unpadded input and adds a fixed English retrieval instruction to queries only. Both run in evaluation and inference mode with FP16 CUDA weights, then L2-normalize the pooled representation in FP32 for cosine search. Batch size and query concurrency are both one. CPU mode uses FP32 and creates a separate index identity. [Encoder](../src/supportiq/dense_encoder.py) · [BGE-M3 model card](https://huggingface.co/BAAI/bge-m3) · [Qwen3 model card](https://huggingface.co/Qwen/Qwen3-Embedding-0.6B)
- The model lock pins official revisions, sizes, and upstream SHA-256 or Git blob hashes for nine inference files. BGE's repository publishes its PyTorch weights as `pytorch_model.bin`, loaded with `weights_only=True`. Qwen uses safetensors. Both adapters load only verified local snapshots with remote code disabled. The BGE sparse and ColBERT weights were outside the download allowlist. [Artifact lock](../config/retrieval/dense-models.json) · [BGE-M3 pinned snapshot](https://huggingface.co/BAAI/bge-m3/tree/5617a9f61b028005a4858fdac845db406aefb181) · [Qwen3 pinned snapshot](https://huggingface.co/Qwen/Qwen3-Embedding-0.6B/tree/97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3)

## Index and evaluation

Profile each verified corpus chunk and every development query before indexing. The effective token limit uses the most restrictive model, tokenizer, and configured bounds. Both profiling and real encoding include special tokens and reject oversize inputs before a model forward pass. The build tests the longest observed document and query on the configured device before constructing the collection.

Each model and device configuration gets its own persistent Qdrant local store and one 1,024-dimensional cosine collection. The build verifies all chunk identities, release labels, vector geometry, and a vector digest before publishing the finished directory. Evaluation reopens the store and verifies the same manifest and digest. Exact search filters by the verified release before returning candidates, then resolves the IDs back to complete approved chunks. Equal scores rounded to six decimal places break ties by chunk ID. A tie at the candidate boundary is resolved over the full local collection. [Index and retriever](../src/supportiq/data/dense_index.py) · [Qdrant local mode](https://github.com/qdrant/qdrant-client#local-mode)

The benchmark runner gives each retriever the same 240 formulations and scores the same 120 answerable formulations at depths 5 and 10 and a 2,000 estimated-token packing budget. It uses the existing required-fact alternatives, gold source mappings, and restriction checks. Wall time around the retrieval call includes tokenization, query encoding, device synchronization, vector search, and resolving chunk IDs. Encoding and vector search are also timed independently. Cold query timing is the first query after model initialization and verified index open. Warm timings exclude it and the four warm-up queries. [Dense runner](../src/supportiq/data/dense_baseline.py) · [Evidence scorer](../src/supportiq/data/retrieval_evaluation.py)

## Token lengths and index builds

| Measure | BGE-M3 | Qwen3-Embedding-0.6B |
| --- | ---: | ---: |
| Effective context limit | 8,192 | 32,768 |
| Chunk tokens, p50 / p95 / max | 150 / 546 / 2,141 | 118 / 431 / 3,995 |
| Longest query including formatting | 141 | 154 |
| Verified vectors | 1,243 | 1,243 |
| Index build and verification | 29.82 s | 83.09 s |
| Peak GPU allocation / reservation | 1,138 / 1,172 MiB | 3,615 / 3,736 MiB |
| Peak process working set | 4.21 GiB | 3.04 GiB |
| Local index size | 12.26 MiB | 12.26 MiB |

Both models encoded every chunk without truncation or out-of-memory failures. Qwen's tokenizer metadata advertises 131,072 tokens, so the configured 32,768-position model bound controls the effective limit. The Stage 1 maximum was 1,913 estimated tokens, compared with 3,995 actual Qwen tokens at the longest input. Peak GPU figures come from the PyTorch allocator across the longest-input smoke test and the build. The process working set includes the Python runtime, corpus validation, and model loading. [Stage 1 chunk sizes](../reports/chunking/cloudflare-expanded/report.md)

The initial BGE index was rejected on reopen. Qdrant local normalized vectors in memory on insertion and returned the original stored representation on reload. The builder now closes and reopens the staged store before recording its checksum. Verification on every later open compares against that persisted representation.

## Development comparison

| Metric | BM25 | BGE-M3 | Qwen3-Embedding-0.6B |
| --- | ---: | ---: | ---: |
| Passage recall @5 / @10 | 68.11% / 81.14% | 72.33% / 82.28% | 68.36% / 77.17% |
| Required-fact recall @5 / @10 | 61.25% / 75.83% | 67.08% / 76.25% | 63.75% / 71.25% |
| MRR @5 / @10 | 0.630 / 0.639 | 0.697 / 0.704 | 0.654 / 0.663 |
| Binary gold nDCG @5 / @10 | 0.569 / 0.620 | 0.626 / 0.664 | 0.589 / 0.622 |
| All facts @5 / @10 | 63 / 86 | 71 / 85 | 66 / 78 |
| Packed fact recall | 74.58% | 74.17% | 71.67% |
| Packed all-required evidence | 84/120 | 81/120 | 78/120 |

| Packed all-required evidence | BM25 | BGE-M3 | Qwen3-Embedding-0.6B |
| --- | ---: | ---: | ---: |
| English | 24/30 | 24/30 | 22/30 |
| Modern Standard Arabic | 19/30 | 19/30 | 20/30 |
| Jordanian Arabic | 19/30 | 17/30 | 16/30 |
| Mixed Arabic–English | 22/30 | 21/30 | 20/30 |
| Multi-document formulations | 25/48 | 23/48 | 18/48 |
| Answerable groups succeeding in all four languages | 18/30 | 15/30 | 13/30 |

BGE-M3 put the first eligible passage earlier and covered more complete cases at rank 5. BM25 covered the most complete cases at the fixed packing budget. On the paired formulations, BGE recovered 12 cases BM25 missed and lost 15 that BM25 covered. Qwen recovered 14 and lost 20. Both dense systems returned candidates for all 240 formulations, including non-answer cases. Returning candidates is separate from establishing sufficient evidence.

## Latency and repeatability

Ranges show two fresh processes per dense model and the two committed BM25 baseline runs. The dense processes reopened the verified index before each evaluation.

| Measure (ms) | BM25 | BGE-M3 | Qwen3-Embedding-0.6B |
| --- | ---: | ---: | ---: |
| Cold first retrieval | 2.90–2.93 | 608.1–657.1 | 632.9–946.6 |
| Warm retrieval p50 | 0.47–0.57 | 35.54–38.63 | 75.96–76.42 |
| Warm retrieval p95 | 2.57–2.91 | 44.09–51.53 | 105.38–234.39 |
| Warm query encoding p50 / p95 | — | 17.06–17.81 / 23.20–26.80 | 57.77–58.36 / 85.07–185.29 |
| Warm exact vector search p50 / p95 | — | 17.59–19.40 / 22.50–25.69 | 17.69–18.04 / 24.51–52.81 |

Model loading after tokenizer initialization took 5.02–5.03 s for BGE and 1.49–2.36 s for Qwen. Index opening and full verification took 0.65–0.73 s and 0.48–0.79 s respectively. Warm evaluation peak GPU reservation was 1,114 MiB for BGE and 1,170 MiB for Qwen. Qwen's p95 varied substantially between the two runs, and the cause was not isolated. These are single-query measurements on this laptop and the pinned development set. The measurements cover GPU FP16 and Qdrant local mode.

For each model, all 240 ordered rankings, packed chunk IDs, and evidence metrics matched across both runs. Observed cosine score deltas were zero with a predeclared tolerance of `1e-6`. Both indexes held exactly 1,243 verified points and had distinct identities.

## Verification

The dense and lexical retrieval suites passed 26 tests. The enrolled core modules covered 45 of 50 branch destinations (90.00%). Artifact verification reached 85.00% and index validation reached 93.33%. Synthetic tests exercise corrupt assets, token boundaries, wrong index identity, incomplete writes, altered vectors, scope constraints, and cutoff ties. The pinned FlagEmbedding dependency graph emits a PEFT deprecation warning for Transformers 4.x. The tested imports, GPU builds, and retrieval runs succeed with the locked versions. [Regression tests](../tests/test_dense_retrieval.py)

### Closeout audit

The owner's saved database from the 508-test run measured 1,489 of 1,648 branch destinations (90.35194175%). Combined coverage counts statements and branches together. The previously reported 90.00% measured pure branch coverage in the two enrolled deterministic modules.

| Module | Owner-run branch coverage | Verification scope |
| --- | ---: | --- |
| `dense_assets.py` | 17/20 (85.00%) | Enrolled. Deterministic asset pins, sizes, digests, and allowlists. Provisioning also completed live. |
| `dense_index.py` | 28/30 (93.33%) | Enrolled. Deterministic identity, scope, corruption, and reopen checks. |
| `dense_encoder.py` | 8/20 (40.00%) | Token and vector checks use fixtures. Both CUDA FP16 forward paths and their real model loads ran live. |
| `dense_baseline.py` | 1/22 (4.55%) | Both index builds, tokenizer profiles, and all four evaluation processes ran live. The coverage database tracks the automated test run separately. |
| All four modules | 54/92 (58.70%) | Includes CUDA inference and experimental orchestration. |
| Enrolled deterministic modules | 45/50 (90.00%) | Matches the original targeted measurement. Both modules meet the 85% gate. |

Five closeout cases verify that an overlength input stops before model forward and that incorrect gold or corpus counts, corrupt model assets, and a missing published manifest stop evaluation before Qdrant opens. All 13 dense tests passed in the targeted run. Enrolled branch coverage remained 45/50. The non-axis cosine regression also passed. Both finalized indexes have matching receipts across their build and two fresh evaluation processes. The FP32 CPU lane and device-failure behavior remain outside the measured live runs.

The lockfile grew from 29 to 109 entries for the optional `dense` extra and its platform-specific transitive dependencies. The base and development constraints, and the versions, sources, and records of the existing external packages, match the prior lock. Only the approved PyTorch CUDA 12.8 index supplements PyPI. The runtime measurements remain those recorded in the original experiments.

## Reproduce from PowerShell

Use the development account with read access to the active corpus. This installs the locked extra into the separate ignored environment. The download command is only needed to provision a fresh model directory.

```powershell
$env:UV_PROJECT_ENVIRONMENT = Join-Path (Get-Location).Path 'data\processed\retrieval\.venv-dense'
$env:UV_PYTHON_DOWNLOADS = 'never'
$env:HF_HOME = Join-Path (Get-Location).Path 'data\processed\retrieval\hf-cache'
$env:HF_HUB_DISABLE_IMPLICIT_TOKEN = '1'
$env:HF_HUB_DISABLE_TELEMETRY = '1'
uv sync --locked --extra dense --python 3.12.12
if ($LASTEXITCODE -ne 0) { throw 'Dense environment setup failed.' }

foreach ($model in @('bge-m3', 'qwen3-0.6b')) {
    uv run --locked --no-sync python -B -m supportiq.data.dense_assets $model
    if ($LASTEXITCODE -ne 0) { throw "Artifact verification failed for $model." }
}
```

After provisioning, build each index once per fingerprint. Repeat the evaluate commands for additional timing runs. Run each command in a fresh process so only one model occupies the GPU at a time.

```powershell
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
$runId = [guid]::NewGuid().ToString('N')
foreach ($model in @('bge-m3', 'qwen3-0.6b')) {
    uv run --locked --offline --no-cache --no-sync python -B -m supportiq.data.dense_baseline build $model --output "data/processed/retrieval/$runId-$model-build.json"
    if ($LASTEXITCODE -ne 0) { throw "Index build failed for $model." }
    foreach ($pass in @('a', 'b')) {
        uv run --locked --offline --no-cache --no-sync python -B -m supportiq.data.dense_baseline evaluate $model --output "data/processed/retrieval/$runId-$model-$pass.json"
        if ($LASTEXITCODE -ne 0) { throw "Development evaluation failed for $model." }
    }
}
```

Models, Qdrant stores, and per-query experiment artifacts live under the ignored `data/processed/retrieval/` directory.

Check repeatability of the two evaluations per model.

```powershell
@'
import json
import sys
from pathlib import Path

root = Path("data/processed/retrieval")
for model in ("bge-m3", "qwen3-0.6b"):
    first, second = [
        json.loads((root / f"{sys.argv[1]}-{model}-{run}.json").read_bytes())
        for run in ("a", "b")
    ]
    assert first["index"] == second["index"]
    assert first["queries"] == second["queries"] and len(first["queries"]) == 240
    assert first["results"] == second["results"]
    delta = max(
        abs(a - b)
        for left, right in zip(first["query_scores"], second["query_scores"], strict=True)
        for a, b in zip(left, right, strict=True)
    )
    assert delta <= 1e-6, (model, delta)
    print(model, f"identical rankings and metrics, max cosine score delta {delta:.3g}")
'@ | uv run --locked --offline --no-cache --no-sync python -B - $runId
if ($LASTEXITCODE -ne 0) { throw 'Dense repeatability check failed.' }
```
