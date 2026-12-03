# Stage 3.3 independent retrieval experiments

## Fixed protocol

Use the committed Cloudflare release, BM25 + Qwen3 index and receipts, 20 candidates per branch call, fused top 20, and the 2,000 estimated-token evidence budget. Evaluate all 240 development formulations per arm. The acceptance targets are 96/120 packed answerable, 29/48 packed multi-document, no net language regression, and warm retrieval p95 at most 1,000 ms. Use the existing evidence scorer and separately report what survives runtime restrictions. Gold and the other language variants of a scenario remain outside each retrieval call.

The expansion glossary maps Arabic technical phrases to approved English document terminology. Concepts are drawn from corpus terminology across DNS, origin, TLS, cache, WAF, and error diagnostics. The runner verifies that every English target occurs in the pinned corpus. Aliases are explicit translations or common transliterations. One augmented lexical query appends at most three terms and preserves the original query text. Decomposition uses a single explicit question-clause boundary, requires enough text on both sides, and retains technical literals in each subquery. Ambiguous or multiple boundaries leave the original search alone. Both arms preserve the original hybrid search. A weighted reciprocal-rank contribution from the best added search admits new candidates without counting agreement among several derived searches multiple times.

Packing reuses the verified baseline top 20. It anchors the ordering through the first eligible chunk and prefers lower native-token costs within groups of three remaining ranks. It keeps the estimator cap and restores original order for selected whole chunks. The native Qwen3.5 tokenizer supplies standalone chunk costs. The same pinned template independently renders and checks both full prompts, with an 8K window and 512-token reserve. The audit includes the query, current assessed instructions and evidence schema. The workload has no conversation history. The tokenizer-only audit invokes no chat generation.

One uncached original hybrid call per formulation supplies the baseline plus paired timing components for independent expansion, decomposition, and packing. Expansion runs before decomposition. Each additional query is uncached. The reported end-to-end estimate sums the measured original search and the arm's measured work for the same formulation. Packing also reports the cost with a native prompt audit. The encoder and tokenizer run in separate processes or phases. Record the first request separately from the remaining 239 and keep hardware measurements separate from quality hashes.

## Development results

**Retain the committed BM25 + Qwen3 baseline.** No independent arm reached both packed evidence targets. Decomposition was the only net gain, with one additional English multi-document success. The baseline result digest matched the committed receipt, and all 240 original live rankings matched the verified archives.

| Arm | Packed / 120 | Multi-document / 48 | English / MSA / Jordanian / mixed, each out of 30 | Paired gains / losses | Warm p95 |
| --- | ---: | ---: | --- | ---: | ---: |
| Committed baseline | 93 | 26 | 24 / 23 / 22 / 24 | — | 93.74 ms |
| Multilingual expansion | 93 | 26 | 24 / 23 / 22 / 24 | 0 / 0 | 94.61 ms |
| Query decomposition | 94 | 27 | 25 / 23 / 22 / 24 | 1 / 0 | 257.06 ms |
| Native-cost packing | 93 | 26 | 24 / 23 / 21 / 25 | 1 / 1 | 93.82 ms cached, 555.56 ms with native audit |

Expansion triggered on 21 formulations, including 16 MSA and five Jordanian Arabic. It changed 21 rankings and 19 packed contexts without moving any answerable formulation across the complete-evidence boundary. The glossary is deliberately narrow. It provides no demonstrated Arabic quality improvement on this development set.

Decomposition triggered on 100 formulations and ran 200 additional hybrid searches. Candidate misses fell from 17 to 15, fusion-cutoff misses rose from two to four, and packing misses fell from eight to seven. The recovered English formulation needed evidence about request entry and processing hops. Additional searches found relevant material on other cases that still failed to reach the fused top 20 or packed context.

Native-cost packing kept the original fused lists. Its gain and loss were different language formulations of the same ETag revalidation scenario. Jordanian Arabic fell by one, failing the language gate. All 480 full prompt audits fit with the output reserve. The maximum was 2,914 native prompt tokens in either packing arm. Median prompt size rose from 2,526 to 2,545 tokens. Choosing cheaper chunks locally can admit more total text within the estimated budget. There was no difference between the packed success totals and the totals after runtime evidence filtering in this run.

Every arm stayed below the one-second warm p95 limit, including packing with native validation. The shared FP16 encoder process peaked at 1,301 MiB sampled board VRAM and 3.07 GiB process RAM. The separate tokenizer-only process sampled 3,959 MiB board VRAM and used about 103 MiB process RAM on the Python side. Cache setup for 911 candidate chunks took 53.14 seconds, including the initial render and model load. This run does not establish combined encoder and tokenizer residency costs. There were no additional search failures or timeouts and no generator inference calls. [Machine-readable results and paired changes](../reports/retrieval/cloudflare-stage33/summary.json)

The fresh CPU suite passed 677 tests with five optional Qdrant skips. Pure branch coverage was 88.0930% aggregate, 96.6346% enrolled, and 100% for schemas. All 20 branch destinations in the new deterministic module were covered. Ruff, the offline lockfile check, and whitespace checks passed. The evidence budget, baseline configuration, and generator selection remain unchanged.

## Closeout

The owner accepted the results and retained the committed BM25 + Qwen3 baseline. It packs all required evidence for 93/120 answerable and 26/48 multi-document formulations, below both provisional targets. Of its 27 misses, 17 lack required evidence in the candidate union, two lose it at the fusion cutoff, and eight lose it during packing. The glossary covers a limited set of Arabic terms, and decomposition handles explicit clause boundaries. The tokenizer audit used the measured no-history prompts with separate encoder and tokenizer phases. These results describe the paired development set. Independent validation and held-out evaluation remain pending.

The retained retrieval configuration is the handoff for the planned evidence-first MVP. Generator selection stays paused, and grounded answering remains a separate quality-gated objective. The frozen experiment configuration, aggregate report, and reproduction commands remain available.

## Reproduce

Run from the repository root using the existing locked CPU and dense environments, verified release, ranking archives, CUDA index, and pinned local Ollama install. Each command writes a separate artifact. Archive the existing output before repeating a run.

```powershell
& 'data/processed/retrieval/.venv-dense/Scripts/python.exe' -B scripts/evaluate_retrieval_variants.py search
& '.venv/Scripts/python.exe' -B scripts/evaluate_retrieval_variants.py packing
& '.venv/Scripts/python.exe' -B scripts/evaluate_retrieval_variants.py report
```

The report step scores saved artifacts offline. Raw search and packing traces, the tokenizer server log, and coverage files stay under the ignored retrieval output directory.
