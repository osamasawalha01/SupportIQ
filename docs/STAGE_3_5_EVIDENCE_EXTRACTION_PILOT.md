# Evidence extraction and controlled synthesis feasibility

The first bounded component run failed both gates. Keep the evidence-first MVP and committed BM25 + Qwen3 retriever as the default. The pilot uses the installed Qwen3.5 4B through pinned offline Ollama. It loads no dense encoder, verifier, or new model.

## Design and evaluation boundary

The selector receives the original question and exact blocks from verified, eligible chunks. The server issues block IDs with prepared offsets and pinned source ranges. Whole tables, steps, and code blocks keep their structure. The selector returns a role and one or more IDs per atom. Linked spans stay together, and the server rejects duplicates, unknown IDs, and inconsistent outcomes. Valid span IDs establish provenance. Semantic completeness and complementary support still require evaluation. The selector receives no reference labels or benchmark facts.

The separate synthesis arm supplies the frozen benchmark's owner-accepted facts as an evaluation-only complete input. English uses deterministic rendering. Arabic and mixed-language cases use one structured localization call with a fixed atom inventory. The renderer preserves ID order and source links, checks protected technical literals, and rejects injected links or missing atoms. It has no benchmark-specific phrasing. The localizer receives the text of the facts and requested language, without the question or gold grading criteria.

The frozen selection includes 32 previously unmeasured development formulations from 32 families and eight per language. The run used the 16 answerable component cases. Gold evidence was used only to select sufficient verified chunks for that diagnostic arm and to supply reviewed facts to the separate rendering arm. The remaining clarification, unsupported, and out-of-domain cases were reserved for an integrated run, conditional on the component gates. [Frozen protocol](../reports/generation/evidence-extraction/frozen-plan.json)

## Results

| Component measure | Result |
| --- | --- |
| Extraction precision over accepted atoms | Undefined. No atoms passed validation. |
| Required fact recall | 0/26 |
| Fully complete extracted fact sets | 0/16 |
| Complete atom inventories rendered from reviewed facts | 11/16 |
| Technically correct synthesis from reviewed facts | 9/16, below the 90% gate |
| Technically correct synthesis by language | English 4/4, MSA 0/4, Jordanian Arabic 2/4, mixed 3/4 |
| Warm extraction p95 / localization p95 | 10.52 s / 2.47 s |
| Sampled peak board VRAM / CPU offload | 3,971 MiB / 0 |
| Lowest available system RAM sampled | 4.34 GiB |

Fifteen extraction calls failed the evidence contract and one failed structured response validation. The run saved error classes, so it cannot distinguish duplicate, unknown, and inconsistent selections within the evidence-contract failures. There was no accepted extraction to score for semantic precision. Five localizations were rejected by the integrity guards. Two more rendered with material wording changes involving application hosts or separate upload requests. Accepted localized texts generally matched the primary language, with inconsistent Jordanian register and technical terminology. Stable citation ownership and exact technical literals did not establish semantic equivalence. The four English successes were identity renders of the reviewed facts. [Aggregate results](../reports/generation/evidence-extraction/summary.json)

The run stopped before any integrated replay or further tuning. It did not measure routing, clarification, unsupported-answer behavior, or end-to-end correctness. Existing objectives and guards remain in force, including 80% fully correct coverage over all answerable requests. Held-out evaluation and independent review remain deferred or pending. These development results provide no evidence that the approach generalizes beyond the tested families.

## Reproduction and next decision

Use the existing CPU development environment, pinned release, and installed Qwen3.5 4B. Leave Ollama and the evidence API stopped before launching the diagnostic. The checked-in plan is used directly. The freeze subcommand writes a new plan exclusively and is intended for reconstructing the record in a fresh copy. Raw response and server logs stay under ignored `data/processed/evidence-extraction/`.

```powershell
& '.venv/Scripts/python.exe' -B scripts/evidence_extraction_pilot.py components
& '.venv/Scripts/python.exe' -m pytest -q tests/test_evidence_atoms.py tests/test_ollama_diagnostic.py tests/test_rag_workflow.py
```

Deterministic extraction from stable documentation structures was considered for a future trial. The closeout audit found insufficient evidence to pursue another generator experiment at this stage. Keep the pilot available for reproduction and the evidence-first workflow enabled. [Stage 3.5 closeout](STAGE_3_5_CLOSEOUT.md)
