# Stage 3.1 local generation

The local adapter produces a strictly validated **draft** with an answer, clarification, or abstention outcome. Stage 3.2 will assess factual support and verify final citations before delivery. The adapter currently rejects unknown or duplicate evidence references and references marked ineligible. The profiling fixture retains the committed retriever and its 2,000 estimated-token evidence budget. [Stage 3 plan](STAGE_3_PLAN.md) · [Selected retriever](../config/retrieval/cloudflare-selected.json)

## Runtime and context controls

- The model pin records the installed tag, manifest digest, weights digest, Ollama version, quantization, template hash, canonicalized model parameters, application prompt hash, and JSON schema hash. The adapter requests temperature 0.1, seed 42, a 512-token output reserve, and one shared 90-second deadline. Model parameters are grouped by name before hashing because Ollama's metadata can reorder parameter keys. Repeated values such as stop strings retain their order. [Model and settings pin](../config/generation/ollama-qwen35.json)
- The adapter asks the pinned Ollama server to render the complete chat payload locally with generation disabled. It verifies the system and user messages survived rendering. The user message contains a JSON-encoded query, bounded history, and evidence data. It then counts the rendered text with the native llama-server tokenizer that Ollama started for the pinned weights. Runner discovery is tied to the dedicated server log and the runner's reported weights path. This uses the installed GGUF tokenizer and complete Ollama template.
- The generation uses the same messages and settings as the render preflight, with prompt truncation and context shifting disabled. The exact native count plus the output reserve must fit before generation. Returned prompt telemetry must match the native count, and generated tokens must stay within reserve. A mismatched count fails closed. The boundary audit checks an oversized prompt and whether the JSON schema alters the rendered text. The system instructions give a short structured-output hint even when the schema is supplied separately as a grammar.
- The model is requested to run with `think=false`. Responses with thinking, tool calls, incomplete generation, or invalid draft content fail validation. A malformed draft can receive one stricter request within the same deadline. Model failures, OOMs, timeouts, context overflow, and invalid responses are surfaced separately from a valid abstention. [Ollama structured outputs](https://docs.ollama.com/capabilities/structured-outputs) · [Pinned runtime source](https://github.com/ollama/ollama/tree/v0.32.9)
- The first grammar constrained field types but left their relationship to the outcome to a Python validator. A local diagnostic reproduced incompatible outcome and field combinations. The emitted grammar now uses the same outcome-specific Pydantic variants as the validator, with requirements for claims, clarification questions, and abstention reasons encoded directly in each shape.
- Requests go to a fixed loopback address using the standard library. The dedicated profiler disables Ollama cloud features, request logging, and proxy-based external HTTP egress for its subprocess. It uses only the already installed model and public development artifacts. The application does not store or emit the input prompts or draft text during profiling.

### Ollama compatibility

The adapter depends on Ollama 0.32.9's internal `_debug_render_only` flag on `/api/chat`, the native runner's `/props` and `/tokenize` routes, and a runner startup log entry. These interfaces can change across Ollama releases. The adapter checks the runtime, model and template pins, runner identity, complete rendered messages, and exact prompt counts. A missing or incompatible interface, a changed pin, incomplete rendering, or a count mismatch surfaces as an error and blocks draft acceptance. The adapter neither substitutes estimated counts nor bypasses evidence validation. Reverify native render and tokenizer parity, including a forced overflow case, before updating the runtime pin. [Pinned runtime source](https://github.com/ollama/ollama/tree/v0.32.9)

## Development profile

Measured on Windows with an NVIDIA GeForce RTX 3060 Laptop GPU (6,144 MiB, driver 610.62), Ollama 0.32.9, and the pinned Q4_K_M model. Each setting used the same serial sample of 8 English, 8 MSA, 7 Jordanian Arabic, and 7 mixed Arabic–English requests.

| Measurement | 4,096 tokens | 8,192 tokens |
| --- | ---: | ---: |
| Valid drafts | 29/30 | 29/30 |
| Cold first request | 12.30 s | 9.73 s |
| Warm p50 / p95, including rejected requests | 4.31 / 7.81 s | 4.30 / 6.83 s |
| Warm native preflight p50, accepted requests | 0.42 s | 0.42 s |
| Prompt tokens, accepted p50 / max | 2,266 / 2,530 | 2,266 / 2,530 |
| Generated tokens, accepted p50 / max | 118 / 372 | 131 / 326 |
| Median generation speed | 55.15 tokens/s | 55.84 tokens/s |
| Sampled GPU board peak | 3,763 MiB | 3,973 MiB |
| Ollama GPU residency, rounded | 2,985 MiB | 3,189 MiB |
| CPU-offloaded model bytes reported by Ollama | 0 | 0 |

Both settings recorded zero OOMs, timeouts, representative-request context overflows, and prompt integrity failures. Native preflight prompt lengths matched Ollama’s generation telemetry for accepted drafts, and accepted responses had no thinking output. The same English request at each setting was rejected after one retry because its references failed the available, eligible, and unique evidence checks. Each setting returned 20 answer drafts, 7 clarification drafts, and 2 abstention drafts. These counts measure contract reliability. Grounding, routing accuracy, and citation correctness require the Stage 3.2 workflow and evaluation.

The oversized 8,574-token control was rejected before generation at both settings. The schema constrained output through a separate grammar and added no tokens to the rendered chat for the checked payloads. **Prefer 8,192 tokens provisionally and retain 4,096 as a configurable fallback.** The larger window doubles capacity for multi-document evidence, system instructions, and history. Sampled peak board VRAM increased by 210 MiB (5.58%). Both sizes had the same draft success rate, with no observed latency or generation-speed penalty at 8,192 in this sample. The two runs do not establish an answer accuracy or speed advantage. File caching after unload and variable output lengths can affect latency. The profiler ran the generator alone with non-streamed responses and one request at a time.

Stage 3.2 will confirm the default by measuring simultaneous encoder and generator residency against sequential execution on the RTX 3060. Keep the 2,000 estimated-token evidence budget fixed for that comparison. The selected context must leave enough GPU headroom and meet latency and reliability requirements. Test larger evidence budgets separately as part of retrieval improvement. [Aggregate profiling results](../reports/generation/stage-3-1/summary.json) · [Stage 3 plan](STAGE_3_PLAN.md)

## Reproduce

Run from the repository root with the pinned `qwen3.5:4b` already installed, Ollama 0.32.9 on the path, an idle RTX 3060, and the verified public release and saved Stage 2 rankings available. The profiler starts and stops its own loopback Ollama server on port 11435. Its log and numeric report go to ignored `data/processed/stage3.1/`. Use a fresh report name for each run.

```powershell
uv run --locked --offline --no-sync python -B scripts/profile_local_generation.py --name stage31-review --contexts 4096 8192
```

To profile only the fallback, pass `--contexts 4096`. To use it in a local adapter configuration, set `context_length` to `4096` in a copy of the model pin. Keep the output reserve and model identity fields as recorded.

The same 30 public development inputs are used at both settings. The sample covers the four languages across short and long evidence packs, with short synthetic histories on alternating inputs in each language. The first request includes a model load. Record the other requests as warm observations and keep failures visible in the denominator. GPU board memory is sampled with `nvidia-smi`. Ollama residency counters distinguish GPU-resident bytes from CPU-offloaded bytes. The saved rankings isolate generator measurements from dense encoder VRAM.

The standard CPU suite exercises model contracts and mocked Ollama behavior. The Windows CPU run passed 624 tests and skipped five Qdrant integrations because the optional client was absent. Pure branch coverage was 87.5619% aggregate (1,767/2,018), 95.7055% enrolled (312/326), and 100% for schemas (80/80). The provider-neutral contract and Ollama adapter are both enrolled. Ruff, the offline lock check, and Git whitespace checks passed. Use the [README CPU checks](../README.md#run-the-cpu-checks) for reproduction.
