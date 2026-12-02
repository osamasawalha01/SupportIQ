# Stage 2.4 retrieval selection and handoff

The selected configuration is **BM25 + Qwen3-Embedding-0.6B**, equal-weight RRF with k=60, 20 candidates per branch, 20 fused results, and rank-order packing under a 2,000 estimated-token budget. It uses the pinned active 1,243-chunk Cloudflare release and existing FP16 local Qdrant index. The results are development evidence from 60 scenario groups in 48 families with four paired formulations per group. Independent review and held-out evaluation remain pending. [Selected configuration](../config/retrieval/cloudflare-selected.json) · [Aggregate report](../reports/retrieval/cloudflare-selection/comparison.json)

## Comparison

| Configuration | Packed all required / 120 | EN / 30 | MSA / 30 | Jordanian / 30 | Mixed / 30 | Multi-document / 48 | Warm retrieval p95 (ms) | Process RAM / GPU peak reservation (MiB) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| BM25 | 84 | 24 | 19 | 19 | 22 | 25 | 2.57–2.91 | 98 / CPU |
| BGE-M3 | 81 | 24 | 19 | 17 | 21 | 23 | 44.09–51.53 | 4,303 / 1,114 |
| Qwen3 | 78 | 22 | 20 | 16 | 20 | 18 | 105.38–234.39 | 3,095 / 1,170 |
| BM25 + BGE-M3 | 88 | 23 | 20 | 21 | 24 | 26 | 50.66 | 4,266 / 1,114 |
| **BM25 + Qwen3, depth 20** | **93** | **24** | **23** | **22** | **24** | **26** | **123.68** | **3,155 / 1,170** |
| BM25 + Qwen3, depth 30 | 91 | 23 | 23 | 21 | 24 | 25 | 259.45 | 3,152 / 1,170 |
| BM25 + Qwen3, section-diverse packing | 89 | 23 | 22 | 21 | 23 | 26 | Saved-ranking replay | No live measurement |

All full evaluations use 240 development formulations. Memory is the peak from one saved process per live configuration. Baseline latency ranges come from two saved runs where available. The hybrids and depth-30 trial each have one measured live sample. Warm retrieval includes query encoding, search, and fusion where applicable. Stage 2.3 records the finalist's cold retrieval separately (810.37 ms). GPU runs used one FP16 model with batch size and concurrency 1 on the RTX 3060 Laptop GPU with 6 GiB. The depth-30 timing sample followed its probe and warm-up. Differences in encoder latency between processes limit causal attribution to depth. [Stage 2.3 methodology](STAGE_2_3_HYBRID.md)

The finalist gained 12 formulations and lost three against BM25. It covered 19 answerable groups in all four languages, compared with 18 for BM25 and 17 for the BGE hybrid. Packed coverage reached **77.5%**, three successes short of the 80% development target. Multi-document coverage remains 26/48. The BGE hybrid is the faster quality comparator. Reranking, rewriting, and fine-tuning remain deferred.

### Depth and packing diagnostics

- **Depth.** The 17-query probe revisited the formulations whose depth-20 branch union lacked required evidence. Depth 30 recovered complete evidence in six unions and placed it in the fused top 20 for two. That justified one full pass. The depth-20 prefixes matched for both branches on all 240 formulations. Depth 30 gained zero and lost two packed successes, including one Jordanian and one multi-document result. Incomplete unions fell from 17 to 11, fusion-cutoff misses rose from two to six, and packing misses rose from eight to 12.
- **Packing.** The eight original packing misses include six multi-document and two straightforward formulations. Their contexts consumed 1,966–1,993 estimated tokens. Exact duplicates and overlapping packed pairs did not account for the losses. One replay admitted the highest-ranked hit per document heading path first and then considered additional hits from those sections. It used document IDs, headings, ranks, and token estimates, returning selected chunks in their original order. It gained zero and lost four packed successes, one per language.
- **Isolation.** Gold passage mappings determine diagnosis, paired scores, and which cases belong in the evaluation-only probe. Retrieval receives query text and a verified corpus scope. Packing receives ranked chunks and a budget. MLflow receives aggregate records.

## Local ledger and reproduction

The tracking extra pins MLflow Skinny for the tracking client, SQLAlchemy for SQLite access, and Alembic for schema migration. The importer uses explicit local URIs, disables telemetry, and requires no running server. It checks historical metrics and ranking receipts against the committed summaries. On every import it checks the stored parameters, numeric metrics, and aggregate JSON card. A canonical SHA-256 identity and an exclusive writer lock prevent duplicate imports. An interrupted run resumes under the same identity. If a process dies holding the lock, confirm that no writer remains before removing the local lock file. The database and artifacts live in ignored `data/processed/retrieval/mlflow/` and use the account's filesystem controls. [MLflow local SQLite tracking](https://mlflow.org/docs/latest/ml/tracking/tutorials/local-database/)

In PowerShell, provision the tracking extra once and then run both imports offline.

    $env:UV_PROJECT_ENVIRONMENT = 'data/processed/retrieval/.venv-tracking'
    uv sync --locked --python 3.12.12 --extra tracking --no-dev
    uv run --locked --offline --no-cache --no-sync python -B -m supportiq.data.retrieval_tracking
    uv run --locked --offline --no-cache --no-sync python -B -m supportiq.data.retrieval_tracking
    Remove-Item Env:UV_PROJECT_ENVIRONMENT

A fresh ledger imports five historical configurations and three trial records. The second call verifies all eight and adds zero. The section-diverse packing trial has quality metrics from replay.

Verify the finalist in two separate offline processes using the active release and the verified Stage 2.1 and 2.2 ranking archives. Use the normal project environment provisioned with the existing development tools.

    $tag = [guid]::NewGuid().ToString('N')
    foreach ($suffix in 'a', 'b') {
        uv run --locked --offline --no-cache --no-sync python -B -m supportiq.data.retrieval_selection verify --name "selection-$tag-$suffix.json"
        if ($LASTEXITCODE -ne 0) { throw 'Retrieval verification failed' }
    }
    $a = (Get-FileHash "data/processed/retrieval/selection-$tag-a.json").Hash.ToLowerInvariant()
    $b = (Get-FileHash "data/processed/retrieval/selection-$tag-b.json").Hash.ToLowerInvariant()
    $reference = Get-Content 'reports/retrieval/cloudflare-selection/comparison.json' -Raw | ConvertFrom-Json
    if ($a -ne $b -or $a -ne $reference.reproducibility.report_sha256) { throw 'Replay differs' }

The two replays reproduced branch IDs, ranked IDs, packed IDs, and evidence scores. The ranked and packed result digest also matches the saved Stage 2.3 live result. To reproduce a rejected variant, replace `verify` with `packing` in the normal project environment or `depth` in the existing optional dense environment. Give each run a fresh JSON basename. Compare the quality and ranking digests separately from wall-clock and resource measurements. [Saved ranking inputs and dense environment](STAGE_2_3_HYBRID.md)

## Verification

The owner-run suite passed 537 tests in 66.27 seconds. The saved coverage database recorded 5,394/5,868 statements (91.92%) and 1,593/1,816 branch destinations (87.72%). The combined statement and branch score was 90.93%. All 124 enrolled branch destinations were covered, meeting the 85% minimum. The enrolled scope includes the context, evidence, fusion, and archive-validation modules, plus the deterministic paired comparison, replay, aggregation, prefix validation, and ledger normalization functions. Ruff and the 140-package lock check passed.

Full-module automated branch coverage was 13/36 for `retrieval_selection.py`, 23/50 for `retrieval_tracking.py`, and 1/22 for the reused `hybrid_baseline.py`. The successful depth-30 live run, finalist CLI replays, and SQLite import and reimport exercise the main orchestration paths outside pytest. The ledger retained eight distinct finished runs after reimport, including with an unrelated tracking URI inherited from the shell. Automatic fault injection still does not cover GPU or CLI failures, interrupted artifact writes, stale tracking locks, or recovery from a partially written or manually altered SQLite ledger.

## Stage 3 retrieval result contract

1. Read the versioned configuration. Verify the public release and manifest, BM25 configuration digest, and dense model, encoder, and Qdrant index receipt. Construct both branches from the verified scope and pass the scoped hybrid retriever to `retrieve_context`. The trusted integration supplies the release identity and budgets. Load these corpus artifacts independently of the benchmark.
2. Render the `packed` records in their returned order. Each retains its chunk ID, text, headings, source map and line ranges, pinned revision, canonical URL, attribution, license, and evidence policy. Use packed IDs as the citation allowlist. The result also carries scoped ranked hits, estimated budget use, and retrieval latency.
3. Handle `empty`, `timeout`, and execution `error` separately. Those outcomes carry no packed context. Integrity mismatches raise and must fail closed. A chunk flagged `requires_additional_evidence` needs complementary support for the claim even when it ranks first. If the evidence is insufficient, the answer workflow can clarify or abstain. Actual generation-model context limits and citation validation remain Stage 3 work.

[Retrieval result contract](../src/supportiq/data/retrieval_context.py) · [Evidence review policy](STAGE_1_4_CONTENT_REVIEW.md)
