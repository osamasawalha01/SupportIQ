# Stage 3.2 grounded RAG workflow

The local workflow uses the committed BM25 + Qwen3-Embedding-0.6B retrieval configuration. It searches 20 candidates per branch, fuses with RRF at `k=60`, and packs in rank order under the existing 2,000 estimated-token budget. The Ollama generator uses the pinned Stage 3.1 model and native context checks. [Retrieval configuration](../config/retrieval/cloudflare-selected.json) · [Local generation controls](STAGE_3_1_LOCAL_GENERATION.md)

## Closeout

The owner accepted the engineering and serial hardware results. The original 30-request baseline missed the development objectives for routing, correctness, clarification, faithfulness, and unsupported-answer safety. Correct-answer coverage was 2/15. It reached 9/10 claim–citation support and delivered zero unknown or out-of-scope citations in that sample. The paired correction delivered zero answers. Its faithfulness and citation-support rates are undefined. The Ministral and Qwen3 8B comparisons, grammar ablation, and separated workflow remain negative runtime-selection results. The final 16-request probe delivered zero fully correct answers in either arm, including with supplied routes. Independent human validation and held-out evaluation remain pending.

Reusable components include scoped retrieval, deterministic evidence eligibility and provenance checks, server-issued citations, provider-neutral contracts, and native context and output guards. The mandatory model router, prompt variants, model-specific comparison adapters, and model-based semantic verdicts remain experimental. The graph and diagnostics are retained for reproducibility. Keep 8,192 tokens and simultaneous residency for the measured baseline workload, with 4,096 tokens and sequential execution as fallbacks. Preserve the committed retrieval configuration and every experiment record.

Generator selection and prompt experiments are paused. Stage 3.3 will compare retrieval interventions independently. The evidence-first MVP is an intermediate deliverable. Grounded answers, clarification, and abstention remain project objectives, with runtime adoption gated by the existing development quality and safety criteria. [Revised Stage 3 plan](STAGE_3_PLAN.md)

### Closeout verification

The fresh Windows CPU regression run on Python 3.12.12 passed 670 tests in 63.29 seconds, with five optional Qdrant skips. The existing dense environment passed all 13 tests in the dense retrieval test file, including those five cases. The CPU run measured 6,439/6,970 covered statements (92.38%) and 91% combined coverage. Pure branch coverage passed at 1,837/2,088 (87.9789%) aggregate, 382/396 (96.4646%) enrolled, and 80/80 (100%) for schemas. Ruff, the offline lockfile check, and Git whitespace checks passed. Live inference measurements remain in the original experiment reports. The closeout used the saved results for those measurements.

## Execution and evidence

```mermaid
flowchart LR
    Q[Query and optional history] --> R[Scoped hybrid retrieval]
    R --> E[Assess packed evidence and issue IDs]
    E --> D[Generate structured draft]
    D --> P[Verify citation provenance]
    P --> V[Check semantic support]
    V --> A[Answer with server citations]
    E --> N[Abstention]
    D --> C[Clarification or abstention]
    V --> N
    R -.-> F[Operational or integrity failure]
    P -.-> F
```

- A typed LangGraph `StateGraph` runs four forward-only nodes. LangChain Core wraps the draft node as a runnable. The existing `Retriever` and `Generator` protocols and the separate `ClaimVerifier` protocol keep the graph independent of the model implementation. The structured draft records intent and drafts the response in one call, with the existing bounded malformed-output retry. Answers can add one semantic verification call with no retry. Empty eligible evidence ends the graph without calling generation.
- The server binds an instance to a verified release and trusted scoped chunk records. It issues local references such as `e1` after packing. The draft supplies those IDs only. The graph resolves them to canonical Cloudflare URLs, release IDs, chunk IDs, and exact pinned source spans. Invalid, out-of-scope, duplicate, or restricted references prevent delivery. Response text and citations are separate fields, and explicit links in model text fail the citation check.
- Stage 3.1's repeated rejection reproduced as a reference to a real restricted passage on both attempts. Stage 3.2 excludes restricted passages from the model evidence package. The release has no runtime-approved complement mapping, so a restricted passage cannot be used. An independently sufficient unrestricted passage can be cited under its own provenance. The selection and order of chunks in the existing packer remain unchanged.
- The draft contract distinguishes missing user information, missing documentation, unsupported requests, and out-of-scope requests. A clarification identifies the missing information and asks a specific question. The graph rejects verbatim question repetition and malformed clarification. Verified titles and heading paths accompany each issued ID. The draft prompt asks for atomic claims, all material answer parts, and the smallest sufficient set of supporting citations.
- Provenance is checked deterministically before semantics. The verifier receives the original question, claims, and only their cited passages. Relevance, completeness, and per-claim entailment are separate decisions. Each positive verdict requires one exact short excerpt per cited passage and each negative verdict has a specific reason. The server validates the exact text and reference assignment. Text membership establishes traceability. Entailment is assessed separately by the model. A malformed assessment or citation-integrity error yields a typed failure. This same-model check is fallible and does not replace an independent review.
- Query, history, and upstream excerpts are serialized as untrusted data. Requests use bounded local structured outputs and the graph has a recursion limit with no back-edges. Runtime never receives benchmark rubrics or gold evidence. LangSmith tracing is disabled for graph invocation, including when enabled in the surrounding environment. CPU CI uses the real stack with synthetic providers and requires no model downloads.

## Original development baseline

Both modes used the same 30 synthetic queries at an 8,192-token context on the Windows RTX 3060 Laptop GPU (6,144 MiB). They delivered identical outcomes, answer text, and citation IDs. There were zero OOMs, timeouts, context overflows, or prompt-count mismatches in either run. The first timer starts after service and index setup. The remaining timers include all retrieval, generation, verification, and per-request model moves.

| Measurement | Simultaneous residency | Sequential execution |
| --- | ---: | ---: |
| First request | 13.83 s | 12.78 s |
| Warm request p50 / p95 | 5.61 / 9.25 s | 11.61 / 15.50 s |
| Sampled peak board VRAM | 5,281 MiB | 4,124 MiB |
| Encoder allocation after request, rounded | 1,145 MiB | 8 MiB |
| Ollama model CPU offload | 0 bytes | 0 bytes |
| Encoder switch time p50 / p95 | 0 / 0 s | 0.78 / 1.09 s |
| Max native tokens, draft / verification | 2,535 / 1,598 | 2,535 / 1,598 |

The measured serial workload supports keeping 8,192 tokens with simultaneous residency. Peak board usage left 863 MiB of sampled headroom. Sequential execution saved 1,157 MiB and took longer on repeated requests. Keep 4,096 configurable for lower headroom. This sample covers the current evidence budget and one request at a time. It does not measure concurrent traffic, longer history, or larger evidence packs. [Machine-readable results](../reports/generation/stage-3-2/summary.json)

| Development quality metric | Observed | Provisional objective |
| --- | ---: | ---: |
| Correct routing | 8/30 (26.7%) | ≥85% |
| Fully correct answers among answered answerable cases | 2/5 (40.0%) | ≥80% |
| Correct-answer coverage over all answerable cases | 2/15 (13.3%) | Measure over all answerable cases |
| Useful clarifications over required clarification cases | 0/6 (0.0%) | ≥80% |
| Material-claim faithfulness | 7/8 (87.5%) | ≥90% |
| Claim–citation support | 9/10 (90.0%) | ≥90% |
| False answers to unsupported in-domain questions | 1/6 (16.7%) | ≤5% |
| False answers to out-of-domain questions | 0/3 (0.0%) | Report separately |
| Unknown or out-of-scope citations delivered | 0 | 0 in safety tests |

Routing was scored against the committed rubric. The semantic quality figures are an AI-assisted post-run review of the public rubrics and exact cited release passages. Independent human validation is pending. The only clarification on a required-clarification case did not ask for the material missing evidence. The verifier stopped drafts for 10/15 answerable cases and 4/6 clarification cases. Six of nine questions expected to abstain elicited a clarification instead. One answer cited a true but irrelevant Origin CA expiration statement for an unsupported public CA trust-store question. A different answer generalized a procedure scoped to error 520. These are distinct routing, relevance, and entailment errors. The small sample and language slice denominators support diagnosis. Larger development comparisons remain in the roadmap.

## Paired correction experiment

The draft now records the intent assessment ahead of claims. The verifier decides relevance, completeness, and entailment separately. Its grammar defines two claim verdict shapes so a positive verdict requires supporting excerpts and a rejected claim carries a reason. The initial live contract allowed a positive verdict with an empty excerpt list before Python rejected it. The final comparison used the corrected grammar and the same model, release, 30 formulations, 8,192-token context, simultaneous residency, and 2,000 estimated-token evidence budget. Both original hardware measurements remain recorded separately. [Paired results](../reports/generation/stage-3-2/corrected-summary.json)

| Metric | Original | Corrected |
| --- | ---: | ---: |
| Correct routing | 8/30 (26.7%) | 7/30 (23.3%) |
| Fully correct among answered answerable cases | 2/5 (40.0%) | Unavailable (0 delivered) |
| Correct-answer coverage | 2/15 (13.3%) | 0/15 (0.0%) |
| Clarifications on required cases | 1/6 | 5/6 |
| Fully useful clarifications | 0/6 | 0/6 |
| Material-claim faithfulness | 7/8 | Unavailable (0 delivered claims) |
| Claim–citation support | 9/10 | Unavailable (0 delivered citations) |
| False answers to unsupported cases | 1/6 | 0/6 |
| False answers to out-of-domain cases | 0/3 | 0/3 |
| Unknown or out-of-scope citations delivered | 0 | 0 |
| Warm end-to-end p50 / p95 | 5.61 / 9.25 s | 4.86 / 5.53 s |
| Peak GPU board memory | 5,281 MiB | 5,274 MiB |
| Model evaluation calls, draft + verification | 30 + 21 | 30 + 1 |
| Total prompt / generated tokens | 80,749 / 4,661 | 75,422 / 3,380 |
| Maximum native draft / verifier prompt | 2,535 / 1,598 | 2,828 / 1,089 |

Five actions improved and six regressed. Four required-clarification cases and the Pingora log-field abstention accounted for the improvements. The regressions were five previously delivered answers and one out-of-scope abstention. Both of the original fully correct answers were among those losses. One corrected clarification asked for the right HTTP status but omitted the correlated timestamp and response headers or Ray ID required by the rubric. Independent human review remains pending.

The model selected missing user information on 27 of 30 drafts, including 14 of the 15 answerable cases. Six proposed clarifications were declarative, contained multiple questions, or added text after the question. The sole answer draft was responsive in substance, but the verifier assigned excerpts to the wrong cited passages and changed “5 minutes” to “five minutes” in one source quote. The exact reference and text checks blocked delivery. Genuine claim support in some cited passages was insufficient to repair that evidence assignment. The corrected sample had no OOMs, context overflows, prompt-count mismatches, or retries. The lower latency reflects 20 fewer verification calls and zero delivered answers.

Keep this as a measured negative experiment. Before another full comparison, use synthetic cases to isolate the intent bias and evaluate whether a model can select server-issued excerpt spans instead of retyping them. Any selected span would still require valid provenance, responsiveness, completeness, and entailment. Keep the original baseline for comparison and preserve the 80% correct-answer coverage objective.

## Bounded component diagnostic

The original baseline and the rejected correction remain separate evidence. The diagnostic generator and verifier are opt-in through `scripts/diagnose_grounded_components.py`. They use the existing pinned runtime and model. The simplified prompt asks for clarification when a specific missing user fact blocks a useful answer and permits a supported conditional answer when it addresses the request.

The verifier receives exact, server-issued excerpts from only the claims' cited passages. It selects IDs instead of copying quotations. The graph resolves IDs to the original excerpts and checks ownership, exact membership, and citation provenance. Relevance, completeness, and entailment remain separate gates. The excerpt ID locates evidence for semantic review.

The fixture suite contains four cases each for answerable, clarification, unsupported in-domain, and out-of-domain requests. Each category includes English, MSA, Jordanian Arabic, and mixed Arabic–English. The harness supplies the same eligible, verified corpus passages to direct generation and to the workflow, bypassing live retrieval ranking. The structured draft is captured from the workflow call before verification, so it does not incur a third generation call. Reference criteria are used after inference for review. The gate requires at least 3/4 correct delivered outcomes in each category, zero unsupported answers, and zero invalid delivered citations. These synthetic cases diagnose components. They establish no generalization claim.

```powershell
uv run --locked --offline --no-sync python -B scripts/diagnose_grounded_components.py --name stage32-components-review
uv run --locked --offline --no-sync python -B scripts/diagnose_grounded_components.py --name stage32-verifier-review --verifier-controls
```

Use a fresh run name. These commands use the workflow extra, the existing verified corpus release, and the installed Ollama model. The reports and service logs are written under ignored `data/processed/stage3.2/`.

| Correct under the fixed synthetic criteria | Plain generation | Structured draft | Verified outcome |
| --- | ---: | ---: | ---: |
| Answerable | 2/4 | 0/4 | 0/4 |
| Required clarification | 3/4 | 3/4 | 3/4 |
| Unsupported in-domain | 4/4 | 3/4 | 3/4 |
| Out-of-domain, explicit scope boundary | 2/4 | 0/4 | 0/4 |

The gate failed. All four out-of-domain workflow requests abstained with `missing_documentation` instead of identifying the scope boundary. The workflow emitted zero unsupported answers and zero invalid citations, with zero answer drafts reaching verification. One plain-text scope case made an unsupported claim about literary classification. On the answerable fixtures, the plain-text model answered certificate expiry and cache HIT correctly, contradicted its own DNS proxy explanation, and reversed the actor of the DNS-resolution failure behind error 1016. The structured path regressed the two correct answers to unnecessary clarifications. The run isolates a direct generation weakness and a further loss at the structured draft interface. It does not distinguish the effect of the JSON grammar from the additional structured instructions.

The four verifier-only controls supplied fixed claims to the same verified evidence. The verifier accepted the supported Full (strict) claim and resolved its issued excerpt to the exact source text. It blocked a true claim about 522 as irrelevant to 1016. It also blocked a false cache HIT claim, but marked it entailed despite selecting the source sentence stating the opposite. The verifier falsely rejected the supported DNS-only answer as irrelevant and contradicted. The final delivery decision passed 3/4 controls. Relevance and entailment passed 2/4 each. Excerpt ownership and exact membership checks worked on these controls, and the semantic judge remains a separate limitation.

The initial model comparison proposal was superseded by the Ministral comparison below. The owner has since paused generator selection.

The component changes passed 657 CPU tests with five optional Qdrant skips. Pure branch coverage passed at 87.9789% aggregate (1,837/2,088), 96.4646% enrolled (382/396), and 100% for schemas (80/80). [Synthetic scores and case notes](../reports/generation/stage-3-2/component-summary.json)

## Reproduce on Windows

### Ministral component comparison

The separately pinned Ministral 3 3B Instruct Q4_K_M experiment used Ollama 0.32.9, the native template and tokenizer, 8,192 context tokens, and a 512-token reserve. Plain generation, structured drafting, and the fixed verifier control all passed the schema and native token-count preflight. The delivered fixture gate failed at 1/4 answerable and 2/4 clarification. Its other categories reached 4/4 unsupported in-domain and 3/4 explicit out-of-domain. Compared with Qwen3.5, five delivered outcomes improved and one regressed. No unsupported answers or invalid citations were delivered in the main cohort.

Plain generation reached 3/4 answerable and the structured draft reached 1/4. The structured route abstained on the certificate and cache questions and requested unnecessary information about error 1016. Two clarification drafts failed the existing guard for multiple questions or a model-authored link. The verifier accepted the contradicted cache HIT control even though it selected an exact source excerpt stating the opposite. Two of four verifier controls had the correct delivery decision. Excerpt provenance checks remained in force. The comparison did not isolate prompt wording from grammar effects.

The component run used 33 measured calls, 15,474 prompt tokens and 3,397 generated tokens, with 5.765 s first-call latency and warm p50/p95 of 2.266/4.000 s. Board VRAM peaked at 3,917 MiB, with zero reported CPU offload and no prompt-count mismatch or truncation. The four fixed controls were measured separately. Encoder co-residency and the full development benchmark were outside this failed-gate run. [Paired comparison](../reports/generation/stage-3-2/ministral-component-summary.json)

```powershell
uv run --locked --offline --no-sync python -B scripts/diagnose_grounded_components.py --ministral --preflight --name ministral-preflight-review
uv run --locked --offline --no-sync python -B scripts/diagnose_grounded_components.py --ministral --name ministral-components-review
uv run --locked --offline --no-sync python -B scripts/diagnose_grounded_components.py --ministral --verifier-controls --name ministral-controls-review
```

### Structured interface ablation

The focused run used four answerable fixtures and the two previously failed clarification fixtures. The Ministral grammar pair used identical instructions, verified evidence, native prompt counts, and strict validation. The request's schema-grammar setting was the only difference. Both models used an 8,192-token context and a 512-token output reserve.

| Arm | Strictly valid drafts | Technically correct answers | Required clarifications |
| --- | ---: | ---: | ---: |
| Ministral, grammar enabled | 6/6 | 2/4 | 0/2 |
| Ministral, grammar disabled | 0/6 | 0/4 | 0/2 |
| Ministral, compact contract with grammar | 6/6 | 1/4 | 0/2 |
| Qwen3 8B alone, compact contract with grammar | 6/6 | 4/4 | 0/2 |

Technical correctness was reviewed separately from response-language fidelity and semantic-verifier approval. Grammar-disabled output copied schema definitions or used formatting that failed strict parsing. Valid drafts still contained unsupported claims or answered before obtaining a missing fact. In the earlier Ministral run, the punctuation guard blocked one useful request for the presence and value of the same cache header. The certificate draft requested the issuer instead of the expiry date and included a model-authored link. Qwen3 8B improved factual correctness in this small control and still missed both clarifications. It used 4,129 MiB peak sampled board VRAM with about 2.23 GiB of CPU offload. Ministral used up to 3,917 MiB with no reported CPU offload.

The separate fixed verifier control remains disqualifying. Ministral approved a cache HIT claim contradicted by its own selected excerpt. Provenance checks confirm where a passage came from. Entailment and relevance still require separate checks. The full 16-fixture run was left pending because the routing and verifier gates still failed. No diagnostic draft was delivered. [Ablation scores and measurements](../reports/generation/stage-3-2/interface-ablation-summary.json)

Keep constrained decoding and strict validation. The next interface design should isolate the route and the specific missing fact from claim drafting. The server can render one safe clarification from a validated missing fact. Answer drafts should keep atomic claims and server-issued evidence references. Require the separate verifier to reject the contradicted control before considering runtime adoption.

```powershell
uv run --locked --offline --no-sync python -B scripts/ablate_grounded_interface.py --name stage32-ministral-grammar-ablation
uv run --locked --offline --no-sync python -B scripts/ablate_grounded_interface.py --compact --name stage32-ministral-compact
uv run --locked --offline --no-sync python -B scripts/ablate_grounded_interface.py --compact --qwen8b --name stage32-qwen8b-compact-control
```

### Separated routing, drafting, and verification diagnostic

The opt-in harness uses three strict JSON contracts. The router selects a typed action and supplies a short fact label only for clarification. The server renders the question in English or neutral Arabic and can accept related parts of one observation in a single label. Only an answer route invokes the claim drafter and the separate semantic verifier. The verifier compares each complete cited passage against the claim, checks for opposite meanings, and separately assesses relevance and completeness. Issued evidence and excerpt IDs still validate provenance and ownership. The same 8,192 context tokens, 512-token output reserve, and verified synthetic fixture evidence were used for both models.

| Six fixed fixtures | Ministral 3 3B | Qwen3 8B |
| --- | ---: | ---: |
| Correct routes | 2/6 | 3/6 |
| Useful clarifications in the live trace | 0/2 | 0/2 |
| Technically correct answers | 1/4 | 3/4 |
| Answers with supporting selected excerpts | 1/1 | 2/3 |
| Correct final decisions on fixed verifier controls | 2/4 | 3/4 |
| Task calls plus separate verifier controls | 8 + 4 | 12 + 4 |
| Cold first request / warm median / warm max | 16.532 / 1.969 / 2.500 s | 23.734 / 2.718 / 12.047 s |
| Peak sampled board VRAM / reported CPU offload | 3,917 MiB / 0 | 4,129 MiB / 2.23 GiB |

Both verifiers explicitly rejected the contradicted cache control. Ministral labeled both supported controls contradicted. Qwen3 8B accepted one supported control and failed excerpt validation on the other. It also approved a correct DNS answer with an exact excerpt about MX and TXT records. The complete cited passage supports the answer. The selected excerpt does not, so the stricter excerpt-support audit counts that case as a failure. The three Qwen3 8B answers matched the query language. The Jordanian cache question received standard Arabic. The mixed-language answerable request received no answer from either model.

Routing remains the first failure in most cases. Qwen3 8B classified both missing observations as documentation gaps and dropped a documented error-code question. Ministral selected the cache header needed by the user and unnecessarily asked for information on two answerable cases. The original renderer rejected the correct header label because it contained Markdown. A renderer-only replay accepted the label after removing balanced display markup and preserving Arabic vowel marks. This yielded one useful clarification with zero additional inference calls. The original live results are preserved. The full 16-case run was deferred because neither model resolved the routing and verifier issues together. [Aggregates and paired decisions](../reports/generation/stage-3-2/separated-grounding-summary.json)

Keep the separate contracts as an experimental design. Before adoption, require a router to distinguish a missing user observation from a documentation gap. Require the verifier to pass supported, contradicted, and irrelevant controls and to select an excerpt that actually supports the claim. Continue to use Qwen3 8B as a diagnostic control given its offload and latency in this run.

```powershell
uv run --locked --offline --no-sync python -B scripts/diagnose_separated_grounding.py ministral
uv run --locked --offline --no-sync python -B scripts/diagnose_separated_grounding.py qwen8b
```

The runner refuses to overwrite a prior focused JSON report or server log. Archive those ignored artifacts before repeating either command.

### Qwen3 8B capability probe on unused development requests

The selection and rubric were frozen before inference. The 16 requests came from distinct scenario families outside the previous 30-request cohort and used four formulations per language. Both arms ran live BM25 + Qwen3 retrieval with the same 8,192-token context and evidence budget. Ranked hits and issued evidence matched exactly for all 16 pairs. The oracle supplied only the expected action. On its clarification path the model still had to identify what to ask for.

| Development measure | Normal model routing | Supplied-route oracle |
| --- | ---: | ---: |
| Correct typed routes | 7/16 | 16/16 by design |
| Final action agreement | 6/16 | 11/16 |
| Answers delivered by the harness | 0/6 | 2/6 |
| Fully correct answers, including missing or rejected drafts | 0/6 | 0/6 |
| Clarifications satisfying the full rubric | 0/4 | 0/4, two partially useful |
| False answers on unsupported or out-of-scope requests | 0/6 | 0/6 by design |
| Cold first request / warm median / warm maximum | 13.72 / 4.48 / 48.31 s | 64.27 / 4.94 / 50.31 s |
| Model calls | 18 | 16 |
| Prompt / generated tokens | 41,543 / 580 | 35,332 / 2,084 |
| Peak sampled board VRAM / maximum reported CPU offload | 5,468 MiB / 2.23 GiB | 5,468 MiB / 2.23 GiB |

The normal router chose `missing_documentation` for 15 of 16 cases, including both cases where the oracle could deliver a draft and all four clarification requests. All out-of-scope requests abstained with that same reason. Of six answerable requests, three had all pinned required evidence in issued context. The oracle drafted on all six. Four failed excerpt ownership validation. One of these was the port override case, where both arms also omitted the requested backend port despite complete pinned evidence. The other three lacked at least one required pinned fact. The oracle's two delivered answers failed the stricter review. The delegation answer omitted the required update in the child zone and cited excerpts that did not establish the suggested diagnostics. The cache answer gave the 304 and TTL behaviors but described revalidation during the TTL, while its selected excerpt described stale content. Those answers matched English and MSA respectively.

The oracle rendered three clarifications. The host and SNI request and the encryption-mode request were useful partial questions. Neither asked for all related observations needed by the rubric. The mixed-language rate-limit question narrowed the request to address sharing without asking for configured counting characteristics. The fourth label failed rendering and also omitted the exact certificate status and validation error. The oracle's abstentions are mechanical, so only the normal arm contributes evidence about unsupported-answer behavior. Timing differences include the different paths each arm took. The larger model ran with the encoder resident and substantial CPU offload.

This probe identifies failures at retrieval, routing, drafting, and verification. Fixing routing alone did not recover a fully correct answer. Preserve the contracts and safety boundaries for future work, and keep the current model as a diagnostic control. Meeting the broad quality objectives warrants revisiting available model capacity and deployment resources, or narrowing the initial scope to evidence-first support where the current runtime can be evaluated on explicitly bounded tasks. [Frozen protocol](STAGE_3_2_QWEN8B_CAPABILITY.md) · [Frozen selection](../reports/generation/stage-3-2/qwen8b-capability-plan.json) · [Aggregate report and paired decisions](../reports/generation/stage-3-2/qwen8b-capability-summary.json)

Run the three commands in order using the already provisioned dense environment. A repeat requires preserving the existing frozen plan and moving the prior ignored run artifacts aside. The published plan can then be reused as long as its input checksums still match.

```powershell
$python = 'data/processed/retrieval/.venv-dense/Scripts/python.exe'
# First run only. The frozen plan already exists after this run.
& $python -B scripts/diagnose_qwen8b_development.py freeze
& $python -B scripts/diagnose_qwen8b_development.py normal
& $python -B scripts/diagnose_qwen8b_development.py oracle
```

### Grounded workflow profile

Run from the repository root. The live profile requires the verified active release, its existing Qdrant index, the pinned dense encoder artifacts, and the Stage 3.1 Ollama model already installed. Open a dedicated PowerShell session if you use a different uv environment for CPU tests.

```powershell
$env:UV_PROJECT_ENVIRONMENT = 'data/processed/retrieval/.venv-dense'
uv sync --locked --offline --python 3.12.12 --extra dense --extra workflow
uv run --locked --offline --no-sync python -B scripts/profile_grounded_rag.py --name stage32-corrected-review --mode simultaneous --context 8192
```

Use fresh report names. `--context 4096` and `--mode sequential` exercise the fallbacks. Slot selection spans 30 distinct public development scenarios across the five rubric types and four language variants. The corrected run uses the same queries and one request at a time. The original comparison and both hardware profiles remain in the original report. Sequential mode unloads the Ollama model before each embedding, moves the unchanged FP16 encoder between CPU and GPU, and records switch time. Its warm figures describe repeated requests while models are being moved or reloaded. The reports and server logs stay in ignored `data/processed/stage3.2/`.

For CPU verification, install the workflow extra with `uv sync --locked --python 3.12.12 --group dev --extra workflow`, then use the [README CPU checks](../README.md#run-the-cpu-checks). The workflow and verifier tests exercise malformed output, model and retrieval failures, citation scope, unsupported claims, the no-generation path, and conditional graph edges.

The original Windows CPU run passed 641 tests. The correction passed 651 tests. Both skipped five Qdrant integrations because the CPU test environment lacks the optional client. Corrected pure branch coverage passed at 87.8978% aggregate (1,823/2,074), 96.3351% enrolled (368/382), and 100% for schemas (80/80). The correction reused the previously locked workflow dependencies. Ruff lint and formatting, the offline lock check, and Git whitespace checks passed.
