# Stage 3.5.1 generator feasibility closeout

The owner accepted the Qwen3.5 9B comparison as a negative model-selection experiment. The exact official Ollama `qwen3.5:9b-q4_K_M` artifact passed manifest, size, and SHA-256 verification for all six associated blobs. The installed Qwen3 8B served as the matched diagnostic control. Both used Ollama 0.32.9, schema-constrained drafts, native token preflight, and one model resident at a time. The retrieval encoder remained unloaded. [Official manifest](../reports/generation/stage-3-5-1/official-manifest.json) · [Recorded model pins](../reports/generation/stage-3-5-1/model-pins.json)

## Frozen development comparison

The selection froze 32 previously unmeasured formulations from 32 distinct scenario families, with eight requests per language. The 16 answerable cases supplied verified eligible whole chunks from the pinned release, within the existing 2,000 estimated-token budget. Both models received identical diagnostic evidence. This isolates drafting when sufficient evidence is available. The other 16 requests were reserved for a later evaluation. Required facts and reviewer notes stayed out of the generation calls. Technical checks used the same rubric and reported primary language separately from dialect fidelity. Independent review remains pending. [Frozen protocol and selection](../reports/generation/stage-3-5-1/frozen-plan.json) · [Paired scores and review notes](../reports/generation/stage-3-5-1/summary.json)

| 8K draft comparison | Qwen3.5 9B | Qwen3 8B control |
| --- | ---: | ---: |
| Technically correct drafts | 5/16 | 7/16 |
| Correct multi-document drafts | 1/8 | 4/8 |
| Valid structured drafts with issued evidence IDs | 16/16 | 16/16 |
| Primary response language matched | 16/16 | 12/16 |
| First draft / warm draft p95 | 29.02 / 20.05 s | 20.45 / 18.08 s |
| Sampled peak board VRAM | 4,329 MiB | 4,169 MiB |
| Reported CPU offload | 2.70 GiB | 2.23 GiB |
| Lowest available RAM | 2.26 GiB | 4.04 GiB |

The 9B gained two cases and regressed on four. It cleared neither the 13/16 overall nor the 7/8 multi-document gate. Typical omissions involved the effective origin port, MTR measurements, or the effect of the selected WAF Skip option. The scoped 4 GiB preflight passed and both 4K and 8K smoke tests produced valid drafts. The RAM floor and paging guards did not trip, and no OOM or silent truncation was observed. These measurements describe generator-only runs. The 30-request profile and integrated 30-second p95 gate were left unmeasured because the draft quality gate failed.

## Reproduce from existing verified assets

Use the existing Windows Python 3.12.12 environment from the repository root. The exact models must already be in the local cache. The scripts verify the recorded identities and leave the committed retrieval and generation settings untouched. Shut down Ollama and the evidence API first, and confirm at least 4 GiB available RAM for this isolated trial. The launcher starts its own offline loopback daemon, checks the pinned runtime, samples RAM, VRAM, paging, and offload, and stops at the recorded safety limits. Outputs go to the ignored `data/processed/stage3.5.1/reproduction/` directory. Preserve or archive previous reproduction outputs before repeating.

```powershell
& '.venv/Scripts/python.exe' -B scripts/freeze_stage351.py
Get-FileHash reports/generation/stage-3-5-1/frozen-plan.json
Get-FileHash data/processed/stage3.5.1/reproduction/frozen-plan.json
& '.venv/Scripts/python.exe' -B scripts/run_stage351.py smoke --context 4096
# Continue only if 4K passes and resource usage permits.
& '.venv/Scripts/python.exe' -B scripts/run_stage351.py smoke --context 8192
# Continue only after hardware feasibility is established.
& '.venv/Scripts/python.exe' -B scripts/run_stage351.py challenger --context 8192
& '.venv/Scripts/python.exe' -B scripts/run_stage351.py control --context 8192
```

The two selection hashes should match. Case-level correctness in the recorded summary is an AI-assisted assessment of the drafts against the frozen rubric and exact cited passages. Reproducing it requires semantic review. No weights, raw drafts, monitoring traces, or server logs are included in these records.

## Proposed next design

Preserve the evidence-first MVP and the bilingual RAG objective. For a future approved pilot, extract source-linked, typed facts from eligible retrieved passages before synthesizing an answer. Start with support tasks where the facts have clear fields, such as an error code, its meaning, and the documented check. Keep qualifiers, conditions, and required companion passages attached to each fact. Use constrained bilingual templates to express complete fact sets, preserving commands, identifiers, and citations. Use the existing evidence view whenever the extracted facts leave a material gap. Complex cross-document conclusions and broad language coverage would still require measurement.

Evaluate extraction and composition separately against the committed retriever. Measure fact recall, qualifier preservation, citation correctness, bilingual usefulness, and fully correct answers over all answerable requests. The 80% end-to-end correct-answer coverage objective remains in force. Held-out evaluation is deferred. This design is a proposal for owner review.
