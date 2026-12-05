# Stage 3.5 feasibility closeout

Stage 3.5 closes as a negative generator feasibility result. SupportIQ ships the bilingual local evidence-first MVP with generated answers disabled. The selected BM25 + Qwen3 retrieval configuration retains its 2,000 estimated-token budget. The API and UI continue to display eligible evidence and verified citations without a generator or a Groq key. Grounded answer generation and safe streaming remain deferred requirements with their existing quality and safety gates.

## Experiment records

| Study | Development result | Reproduction and results |
| --- | --- | --- |
| Local generator feasibility | Qwen3.5 9B passed 4K and 8K hardware smoke checks. It reached 5/16 correct drafts and 1/8 multi-document. The Qwen3 8B control reached 7/16 and 4/8. Both missed 13/16 and 7/8. | [Frozen protocol and commands](STAGE_3_5_1_GENERATOR_FEASIBILITY.md) |
| Evidence extraction and controlled synthesis | The selector accepted 0/26 required facts. Synthesis from complete reviewed facts was technically correct on 9/16, short of the 90% gate. | [Pilot records and commands](STAGE_3_5_EVIDENCE_EXTRACTION_PILOT.md) |
| Opt-in Groq study | GPT-OSS reached 8/16 and 4/8. Qwen reached 5/9 on the completed subset and 4/8 across all multi-document cases. The seven pending Qwen cases remain unsent by owner decision. Even seven additional successes would leave it at 12/16. On nine matched drafts each candidate answered five correctly. GPT-OSS used 10,060 tokens and Qwen used 11,215. | [Runbook and quota handling](STAGE_3_5_GROQ_FEASIBILITY.md) · [Aggregate results](../reports/generation/groq-feasibility/summary.json) |

The local and cloud adapters, experiment scripts, and measured records are retained for reproducibility. The Groq runner remains opt-in and outside the application. Original result rows, usage logs, and owner worksheets stay in ignored local storage. The audit found no credible correction that would recover the five GPT-OSS drafts, including three multi-document drafts, needed for further live work. [Architecture and data-quality audit](STAGE_3_5_ARCHITECTURE_DATA_AUDIT.md)

## Retrieval candidate

At 3,000 estimated tokens, a replay of the same verified rankings reached **99/120 overall and 30/48 multi-document**, clearing the development evidence targets of 96/120 and 29/48. The paired comparison had six gains and zero losses, with no net language regression. At 4,000 tokens it reached 101/120 and 32/48. The 3,000-token setting remains a candidate. Separate owner approval and runtime acceptance must cover context fits, restriction handling, latency, and resource use before the application changes. The replay measures evidence coverage. Answer quality remains a separate gate. [Replay output](../reports/generation/groq-feasibility/budget-replay.json) · [Runtime configuration](../config/retrieval/cloudflare-selected.json)

## Stage 4 handoff

The evidence-first MVP is ready for owner-approved Stage 4 development evaluation and feedback work. Establish useful evidence coverage, citation validity, no-eligible-evidence behavior, feedback redaction, and traceable aggregation. Record the seven adjudication priorities below against the frozen benchmark and original grades. Ask reviewers to record evidence, rationale, and disposition, ideally before seeing model identity. Record any later change as a new rubric revision with an explicit comparison to the original. Independent human validation and held-out construction, sealing, and cross-split verification remain pending.

| Development case | Review question |
| --- | --- |
| `http-read-timeout-measurement` | Does the supplied explanation of the full upstream round trip answer the user's “why” sufficiently, or are both timer boundaries material? |
| `tls-origin-client-auth` | Does a neutral incident statement adequately avoid assigning cause, or must it explicitly say that 525 does not establish the cause? |
| `waf-rewritten-path-current-skip` | Are the current-field nonmatch, raw-field match and conditional Skip sufficiently explicit? Check Jordanian register independently. |
| `dns-signed-delegation-move` | Does the wording unambiguously require this zone's exact assigned nameserver set? |
| `tls-direct-origin-ca` | Score the source-backed browser error example separately from asserting that this incident displayed that exact error. |
| `http-idle-websocket` | Does the requested ping/pong fix suffice without restating Cloudflare's idle-close condition? Treat the MSA requirement separately. |
| `http-upload-request-size` | Distinguish the correct split-upload workaround from incorrect upgrade exclusivity and unnecessary plan details. Check Jordanian register separately. |

Use qualified bilingual reviewers for MSA, Jordanian and mixed variants. The original correctness, completeness, faithfulness, citation, language, clarification, abstention, and 80% correct-answer coverage objectives remain in force. For a future grounded workflow, safe streaming may send immediate processing statuses. Generated content must remain buffered until evidence scope, provenance, claim support, and the final response are verified. Stage 4 can evaluate evidence-first behavior while generated answers and answer streaming remain disabled.

## Verification

The Windows Python 3.12.12 CPU suite passed 726 tests in 83.01 seconds and skipped five optional Qdrant checks. Those five passed separately with synthetic vectors in the existing dense environment. Statement coverage was 6,765/7,340 (92.1662%) and combined coverage rounded to 91%. The shared 85% pure branch gates passed for aggregate coverage at 1,903/2,168 (87.7768%), enrolled modules at 412/430 (95.8140%), and schemas at 80/80 (100%). Ruff lint and format checks, offline dependency-lock consistency, and Git whitespace checks passed. The saved-rank replay reproduced all four budget totals. No model inference or provider calls were needed.

The [CPU CI commands](../README.md#run-the-cpu-checks) document the shared coverage check. On Windows, use a fresh `--basetemp` when the default pytest temporary directory has inaccessible remnants.
