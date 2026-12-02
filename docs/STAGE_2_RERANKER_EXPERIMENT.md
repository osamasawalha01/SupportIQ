# Controlled BGE reranker experiment

**Recommendation** Retain the committed BM25 + Qwen3 baseline with equal-weight RRF, depth 20 per branch, fused top 20, and rank-order packing under 2,000 estimated tokens. Neither reranked arm met the overall, multi-document, or language gate. All results use the 240 development formulations from 60 scenario groups. The evidence denominators are 120 answerable and 48 multi-document formulations. [Baseline](STAGE_2_4_RETRIEVAL_SELECTION.md) · [Comparison report](../reports/retrieval/cloudflare-reranker/comparison.json)

## Evidence results

| Branch depth and order | Packed all required /120 | EN /30 | MSA /30 | Jordanian /30 | Mixed /30 | Multi-document /48 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **20, RRF** | **93 (77.5%)** | 24 | 23 | 22 | 24 | 26 |
| 20, reranked | 89 (74.2%) | 23 | 20 | 22 | 24 | 26 |
| 30, RRF | 91 (75.8%) | 23 | 23 | 21 | 24 | 25 |
| 30, reranked | 90 (75.0%) | 23 | 20 | 23 | 24 | 27 |

- Depth 20 reranking gained five formulations and lost nine against its RRF control. Depth 30 reranking gained five and lost six against the depth-30 control, and gained five and lost eight against the selected depth-20 baseline.
- Both reranked arms recovered five of the eight original packing misses. At depth 30, fusion-cutoff misses fell from six to four, while packing misses rose from 12 to 15. The cross-encoder scores individual passages. Promoting individually relevant passages can displace evidence that a multi-document answer needs in combination.
- The six newly complete depth-30 unions still produced zero packed successes with either depth-30 ordering. The reranker also could not address the 11 answerable formulations where the depth-30 union still lacked complete evidence.
- The acceptance floor was 96/120 overall and 29/48 multi-document, with no language slice declining from the selected baseline. Both arms fell three formulations in MSA. These results do not support promoting either reranked configuration.

## Runtime and repeatability

The six required inference files were verified against the official revision `953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e`. The 2,293,242,108-byte download contains safetensors, tokenizer assets, and configuration. The experiment reused the existing locked Windows CUDA 12.8 environment. Artifacts and raw scores stay under the ignored retrieval working directory. [Pinned release](https://huggingface.co/BAAI/bge-reranker-v2-m3/tree/953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e) · [Artifact pins](../config/retrieval/bge-reranker-v2-m3.json)

The first GPU trial sampled eight development queries across four languages and passage-length ranges. Batch size four reduced reranker-only p95 from 1,437 ms to 734 ms. It changed two top-20 orders relative to batch size one with a maximum logit difference of 0.015625. The full comparison pinned batch size four and FP16. It scored 11,119 unique query–chunk pairs, sharing scores across depth windows. Pair length p50/p95/max was 241/666/2,185 tokens against the reranker's 8,192-token limit. There was no truncation or OOM.

| Uncached live path | First request (ms) | Warm candidate search p95 (ms) | Warm rerank p95 (ms) | Warm end-to-end p50 / p95 (ms) |
| --- | ---: | ---: | ---: | ---: |
| Depth 20 | 1,388 | 129 | 508 | 461 / 593 |
| Depth 30 | 604 | 198 | 774 | 678 / 871 |

The Qwen encoder and reranker fit together on the RTX 3060 in this test. Their peak CUDA reservation was 2,528 MiB, with no model swaps. Ollama was unloaded. Each arm includes 16 warm queries sampled across language and passage length. At that sample size p95 is the slowest warm observation. The first request values exclude artifact verification and model load. Depth 30 followed the depth-20 sample in the same process. The cached comparison has no live latency claim.

The saved depth-20 archives and the recaptured depth-30 candidate IDs matched their committed digests and shared prefixes. Two independent offline score replays produced byte-identical reports and reproduced both Stage 2.4 RRF controls. Eight queries rerun at batch size four matched both saved top-20 orders with zero logit drift. Each of the two live samples matched its cached top-20 order for all 16 warm queries. Gold facts are loaded only for evaluation. Reranker inputs are the original formulation and the original verified chunk text. Ranking preserves the chunk record and its evidence restrictions.

## Qwen generator context audit

Twelve draft prompts sampled representative and long packed contexts from the selected baseline, three per language. The loopback Ollama audit included the question, a short sizing instruction, and chunk text with citation IDs and URLs. At both the 4,096- and 8,192-token windows Ollama counted identical prompt lengths. The maximum was 3,416 tokens. All 12 fit with a 512-token reply reserve at 4,096, leaving 168 tokens in the longest sample before further overhead. Ollama reported roughly 2,995 MiB in VRAM at that window. The audit used one generated token to obtain prompt measurements. The final system prompt, conversation history, tool schemas, and full answer generation were outside this sizing check. Measure those in Stage 3 before adopting a context setting. The retrieval budget remains 2,000 estimated tokens. [Ollama context and memory](https://docs.ollama.com/context-length)

## Reproduce

From the repository root in PowerShell, reuse the existing dense and tracking environments, the verified active release and saved Stage 2 ranking archives. Provision the exact allowlisted reranker files from the pinned revision if they are absent. Each command writes a fresh file and refuses to overwrite it. Use an idle GPU and keep Ollama unloaded during the retrieval measurements.

    $dense = 'data/processed/retrieval/.venv-dense/Scripts/python.exe'
    $tag = [guid]::NewGuid().ToString('N')
    $scores = "rerank-scores-$tag.json"
    # Run capture only if the verified depth-30 candidate archive is missing.
    & $dense -B -m supportiq.data.reranker_experiment capture --name rerank-depth30-v1.json
    & $dense -B -m supportiq.data.reranker_experiment feasibility --name "rerank-feasibility-$tag.json"
    & $dense -B -m supportiq.data.reranker_experiment score --batch 4 --name $scores
    & $dense -B -m supportiq.data.reranker_experiment live --batch 4 --scores $scores --name "rerank-live-$tag.json"
    foreach ($suffix in 'a', 'b') {
        .venv/Scripts/python.exe -B -m supportiq.data.reranker_experiment replay --scores $scores --name "rerank-replay-$tag-$suffix.json"
    }
    .venv/Scripts/python.exe -B -m supportiq.data.generator_context_audit --name "rerank-context-$tag.json"
    data/processed/retrieval/.venv-tracking/Scripts/python.exe -B -m supportiq.data.reranker_tracking

The context command uses the existing local Ollama tag and refuses to run with a model already resident. The tracking command validates and imports the published aggregate comparison into the existing local SQLite ledger and artifact store. Reimport verifies the same four records. Spot-check the replay hashes and metrics separately from hardware timings. [Baseline artifact and tracking setup](STAGE_2_4_RETRIEVAL_SELECTION.md#local-ledger-and-reproduction)

## Regression and coverage verification

The final owner-run regression suite passed **594 tests in 70.58 seconds**. It reported one non-blocking `PytestCacheWarning` due to Windows cache permissions. The saved coverage JSON recorded **93.15% statement coverage** (5,884/6,317) and **92% combined coverage** in the terminal. Pure branch coverage uses branch destinations alone.

| Pure branch coverage gate | Final owner-run result | Minimum |
| --- | ---: | ---: |
| Aggregate | 1,734/1,950 (88.9231%) | 85% |
| Enrolled | 251/258 (97.2868%) | 85% |

The enrolled count includes all five extension modules and the previously enrolled shared retrieval code. In the original 553-test run, the two experiment runners had been exercised by direct commands outside pytest and had zero automated coverage. Aggregate pure branch coverage was 1,620/1,926 (84.1121%) before hardening.

The hardening suite passed **99 targeted tests**. It uses mocked GPU, Ollama, and MLflow boundaries with synthetic artifacts. Tests exercise invalid weights before model loading, malformed or failed inference, score-cache tampering, control and live replay parity, invalid Ollama counts and allocation readback, context reserve overflow, cleanup during a failed request, and failed or corrupt tracking writes. A CPU-only replay of the original score cache matched the recorded comparison SHA-256.

| Extension module | Pure branch coverage in final owner run |
| --- | ---: |
| `generator_context_audit.py` | 31/32 (96.88%) |
| `reranker.py` | 22/22 (100%) |
| `reranker_candidates.py` | 14/14 (100%) |
| `reranker_experiment.py` | 55/60 (91.67%) |
| `reranker_tracking.py` | 5/6 (83.33%) |

The 85% gates apply to the aggregate and the enrolled scope. The single missed destination in `reranker_tracking.py` is direct module dispatch. The remaining missed destinations cover entry points, CLI mode dispatch, and progress output. Mocked tests complement the recorded live runs, which supply the CUDA timing, memory, and Ollama tokenization measurements. The tracking tests exercise application failure handling. The earlier local MLflow round trips verify storage and reimport, and real SQLite process-failure recovery remains untested.

Run final regression verification in the existing dense environment. A fresh, dedicated temporary directory avoids Windows pytest reuse issues.

    $dense = 'data/processed/retrieval/.venv-dense/Scripts/python.exe'
    $tag = [guid]::NewGuid().ToString('N')
    $report = "data/processed/retrieval/coverage-reranker-$tag.json"
    $env:COVERAGE_FILE = "data/processed/retrieval/.coverage-reranker-$tag"
    & $dense -B -m pytest -q --basetemp "data/processed/retrieval/pytest-reranker-$tag" --cov=supportiq --cov-branch --cov-report=term "--cov-report=json:$report"
    if ($LASTEXITCODE -ne 0) { throw 'Regression suite failed.' }
    @'
    import ast
    import json
    import sys
    from pathlib import Path

    report = json.loads(Path(sys.argv[1]).read_bytes())
    assert report["meta"]["branch_coverage"]
    entire_files = {
        "hybrid_retrieval.py", "hybrid_evaluation.py", "retrieval_context.py",
        "retrieval_evaluation.py", "generator_context_audit.py", "reranker.py",
        "reranker_candidates.py", "reranker_experiment.py", "reranker_tracking.py",
    }
    methods = {
        "retrieval_selection.py": {"paired", "replay", "aggregate", "require_prefix"},
        "retrieval_tracking.py": {"run_cards", "numeric_metrics"},
    }
    hits = destinations = 0
    visited = set()
    for filename, row in report["files"].items():
        path = Path(filename)
        if path.name in entire_files:
            covered = row["summary"]["covered_branches"]
            total = row["summary"]["num_branches"]
        elif path.name in methods:
            functions = [
                node for node in ast.parse(path.read_text(encoding="utf-8")).body
                if isinstance(node, ast.FunctionDef) and node.name in methods[path.name]
            ]
            def count(arcs):
                return sum(any(node.lineno <= line <= node.end_lineno for node in functions)
                           for line, _ in arcs)
            covered = count(row["executed_branches"])
            total = covered + count(row["missing_branches"])
        else:
            continue
        visited.add(path.name)
        hits += covered
        destinations += total
    assert visited == entire_files | methods.keys()
    summary = report["totals"]
    for name, covered, total in (
        ("aggregate", summary["covered_branches"], summary["num_branches"]),
        ("enrolled", hits, destinations),
    ):
        print(f"{name}: {covered}/{total} ({covered / total:.4%})")
        if covered * 100 < 85 * total:
            raise SystemExit(f"{name} pure branch coverage below 85%")
    '@ | & $dense -B - $report
    if ($LASTEXITCODE -ne 0) { throw 'Pure branch coverage gate failed.' }
    Remove-Item Env:COVERAGE_FILE
