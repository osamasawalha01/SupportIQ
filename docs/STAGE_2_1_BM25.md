# Stage 2.1 · Offline BM25 baseline

**Status · Owner review pending.** These are development results on the verified active Cloudflare release. The run covered 152 articles, 1,243 chunks, and all 240 formulations from 60 scenario groups and 48 scenario families. Retrieval quality is scored on the 120 formulations of the 30 answerable groups. [Approved plan](STAGE_2_RETRIEVAL_PLAN.md) · [Benchmark review](../reports/benchmark/development-v2/quality.md) · [Machine-readable results](../reports/retrieval/cloudflare-bm25/summary.json)

## Implementation

- **Lexical index.** In-memory BM25 precomputes term weights for the verified, configured public scope. Term frequency contributes with diminishing returns, and length normalization controls the advantage of longer chunks. The configuration fixes `k1 = 1.2`, `b = 0.75`, and a 20-candidate limit. Equal scores sort by chunk ID. The ranked result carries the original chunk, including heading hierarchy, canonical URL, pinned source ranges, and evidence restrictions. [Retriever](../src/supportiq/retrieval.py) · [Configuration](../config/retrieval/cloudflare-bm25.json)
- **Multilingual analyzer.** The search representation normalizes common Arabic letter variants, removes diacritics and tatweel, and maps Arabic and Persian digits to ASCII. It separates adjacent Arabic and Latin text and retains intact technical terms such as error codes, hostnames, IPv6 literals, command flags, and compound headers. Case-folded tokens allow variants to match. An additional exact-case token rewards the original spelling of technical terms. The index leaves the source text unchanged. Arabic words still need lexical overlap with the corpus. [Analyzer](../src/supportiq/retrieval.py)
- **Evidence scoring.** The evaluator resolves all 61 gold excerpts through the verified release to pinned source ranges and their core chunk owners. Every owner of a passage must be present. A required fact succeeds when all passages in any approved option are present. Restricted passages require the mapped complementary evidence. Overlap alone gives no extra credit. The runner uses only the approved development file, verifies its canonical checksum, and queries the retriever with formulation text. [Evidence scorer](../src/supportiq/data/retrieval_evaluation.py) · [Baseline command](../src/supportiq/data/retrieval_baseline.py)
- **Metric definitions.** Passage recall and fact recall are macro-averaged over answerable formulations. MRR uses the first rank at which an eligible gold passage is completely retrieved. Binary gold nDCG uses the judged core owners for single-owner, unrestricted passages and assigns zero gain to unjudged chunks. All 120 answerable formulations qualify under those conditions on this release. The judgments are sparse, so the nDCG values describe ranking against recorded gold, without exhaustively grading every retrieved chunk. Joint success requires every required fact. The packer considers up to 20 candidates in rank order and skips whole chunks that cannot fit within 2,000 estimated tokens. [Scoring protocol](STAGE_1_8_1_BENCHMARK_PROTOCOL.md#evaluation-and-freeze)

## Development results

| Cutoff | Passage recall | Required-fact recall | MRR | Binary gold nDCG | All required facts |
| --- | ---: | ---: | ---: | ---: | ---: |
| Top 5 | 68.11% | 61.25% | 0.630 | 0.569 | 63/120 (52.50%) |
| Top 10 | 81.14% | 75.83% | 0.639 | 0.620 | 86/120 (71.67%) |
| 2,000-token pack | 80.64% | 74.58% | — | — | 84/120 (70.00%) |

| Formulation | Fact recall@10 | Joint success@10 | Packed joint success |
| --- | ---: | ---: | ---: |
| English | 83.33% | 24/30 | 24/30 |
| Modern Standard Arabic | 68.33% | 19/30 | 19/30 |
| Jordanian Arabic | 68.33% | 19/30 | 19/30 |
| Mixed Arabic–English | 83.33% | 24/30 | 22/30 |

- **Cross-language evidence.** At the packing budget, 18 of 30 answerable groups succeeded in all four languages. Packed joint success was 59/72 for straightforward formulations and 25/48 for multi-document formulations. Related groups and language variants are paired observations, so these counts describe this development set.
- **Empty results and non-answer cases.** 220 queries returned candidates and 20 were empty, with zero timeouts. The empty results covered one straightforward, nine clarification, and ten out-of-domain formulations. BM25 also returned candidates for all unsupported in-domain formulations and 14 of 24 out-of-domain formulations. Those hits help diagnose retrieval behavior. Their presence does not establish answer sufficiency and is outside the answer-evidence denominator.
- **Runtime.** Two fresh Windows 11 processes on Python 3.12.12 used the CPU at concurrency 1. The first lookup after index construction took 2.90–2.93 ms. After four untimed warm-up queries, the 240 timed lookups had p50 of 0.47–0.57 ms and p95 of 2.57–2.91 ms, including tokenization, scoring, and ranking. Input verification took 505–513 ms and index construction took 159–200 ms. Peak process working set was 98.2–98.4 MiB, including verified corpus records and evaluation. GPU execution was unnecessary.
- **Repeatability.** Both offline runs matched exactly for all rankings, packed chunk IDs, metrics, and input pins after excluding the runtime measurements. The summary contains the canonical query result checksum and both runtime profiles.

The results set the lexical reference for future comparisons. The largest measured gaps were complete multi-document evidence and Arabic-only retrieval. The existing provisional targets, chunking settings, and benchmark annotations remain the basis for subsequent review.

## Verification

The retrieval, benchmark v2, and release suites passed 126 tests. The three new modules covered 89 of 92 branch destinations (96.74%). Every module passed the 85% pure branch gate. Fixtures cover tokenization, scope filtering, deterministic ties, pinned evidence alternatives and complements, whole-chunk packing, incomplete results and timeouts, and output protection. Ruff linting and formatting also passed. [Retrieval tests](../tests/test_retrieval_baseline.py)

## Reproduce from PowerShell

Use the development account with read access to the active corpus release. From the repository root, run the same pinned config in two fresh processes. The output path is ignored by Git and uses a new name on each run.

```powershell
$runId = [guid]::NewGuid().ToString('N')
foreach ($run in @('a', 'b')) {
    uv run --locked --offline --no-cache --no-sync python -B -m supportiq.data.retrieval_baseline --config config/retrieval/cloudflare-bm25.json --output "data/processed/retrieval/bm25-$runId-$run.json"
    if ($LASTEXITCODE -ne 0) { throw 'Offline lexical retrieval failed.' }
}
```

Compare the two JSON objects after removing their top-level `runtime` fields.

```powershell
@'
import json
import sys
from pathlib import Path

runs = [json.loads(Path(path).read_bytes()) for path in sys.argv[1:]]
for run in runs:
    run.pop("runtime")
assert runs[0] == runs[1] and len(runs[0]["queries"]) == 240
print("Identical development rankings and scores across 240 formulations.")
'@ | uv run --locked --offline --no-cache --no-sync python -B - "data/processed/retrieval/bm25-$runId-a.json" "data/processed/retrieval/bm25-$runId-b.json"
if ($LASTEXITCODE -ne 0) { throw 'Reproducibility check failed.' }
```

Each report records the corpus release and manifest hash, the canonical benchmark checksum, analyzer and configuration identity, aggregate metrics, and public development outcome rows without prompt text. The verified local release and the committed benchmark are read-only inputs to the run.
