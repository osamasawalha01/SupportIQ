# Opt-in Groq generator feasibility study

This archived development-only comparison of `openai/gpt-oss-120b` and `qwen/qwen3.8-27b` closed without selecting a generator. The owner ended live inference with seven Qwen drafts unsent. The CLI is the only entry point for cloud calls. The normal SupportIQ application still serves verified local evidence, with generated answers disabled. Embeddings, Qdrant, retrieval, FastAPI, and Streamlit stay local. Held-out evaluation remains deferred. [Stage 3.5 closeout](STAGE_3_5_CLOSEOUT.md)

## Frozen comparison

- Use the same 16 sufficient-evidence drafts, eligible passages, server-issued IDs, and compact draft contract from [Stage 3.5.1](STAGE_3_5_1_GENERATOR_FEASIBILITY.md). This measures drafting given sufficient evidence. Broader end-to-end quality objectives, including 80% correct-answer coverage, require separate evaluation.
- Both models use low reasoning effort, temperature 0.1, and a 2,048-token completion cap that includes reasoning. The CLI hashes the settings and schema before inference. It sends strict, nonstreaming JSON Schema requests at the on-demand tier with tool choice disabled and no search configuration. A synthetic canary checks compatibility before sending frozen benchmark inputs to each candidate. [Groq structured outputs](https://console.groq.com/docs/structured-outputs) · [API reference](https://console.groq.com/docs/api-reference)
- Strict Pydantic and the citation resolver reject malformed output, unissued or duplicate references, and restricted evidence. Truncation, refusals, wire failures, and timeouts have separate statuses. Reviewers assess correctness, completeness, language fidelity, faithfulness, and citation support. Preserve the 13/16 overall and 7/8 multi-document gates, the 90% faithfulness and citation-support objectives, and zero invalid citations. Report language fidelity independently and require fidelity for all scorable drafts.
- After review, a passing candidate may receive four of the frozen clarification questions, one per language. Grade whether each reply asks for a genuinely blocking observation in the user's language.

## Archived experiment procedures

Run the offline commands from the repository root in PowerShell. The live commands record the original procedure and require separate owner approval for any future use.

This offline command checks the pinned public inputs and reports only counts and token reservations.

```powershell
& '.venv/Scripts/python.exe' -B scripts/run_groq_feasibility.py prepare
```

In the Groq console, confirm that the selected organization is on the **Free** plan, the project key is for that organization, and both models are enabled. Use the lower confirmed minute limits and the lower remaining daily allowances for both models, accounting for other organization traffic. Avoid concurrent usage during the study. The runner checks available provider rate-limit headers. Plan status and the daily token allowance require confirmation in the console. [Groq rate limits](https://console.groq.com/docs/rate-limits) · [Groq billing](https://console.groq.com/docs/billing-faqs)

If the key is already configured in this terminal, skip the hidden prompt.

```powershell
$env:GROQ_API_KEY = ([System.Net.NetworkCredential]::new(
    '', (Read-Host 'Groq API key' -AsSecureString)
)).Password

$groqLimits = @(
    '--rpm', (Read-Host 'Confirmed requests per minute')
    '--tpm', (Read-Host 'Confirmed combined tokens per minute')
    '--rpd', (Read-Host 'Confirmed remaining requests today')
    '--tpd', (Read-Host 'Confirmed remaining combined tokens today')
)
& '.venv/Scripts/python.exe' -B scripts/run_groq_feasibility.py drafts --confirm-free-public @groqLimits
```

The largest single reservation is 7,918 tokens. The 34 initial attempts reserve 152,586 tokens. All eight conditional clarifications bring the reservation to 174,018. Four worst-case retries would bring it to 205,690, so the runner may stop earlier under a 200,000-token allowance. Reservations use literal message bytes, framing headroom, and the completion cap. This conservative estimate is checked against actual provider usage. The runner charges failed attempts against the budget. An explicit HTTP 429 can use one retry per case and four across the study. Ambiguous requests require reconciliation before resubmission.

## Review and report

The ignored `data/processed/groq-feasibility/` directory holds frozen settings, structured drafts from approved synthetic cases, and sanitized attempt telemetry. Request data consists of approved synthetic questions and eligible public documentation. Credentials, reasoning text, and raw HTTP responses are excluded from artifacts. Keep the directory local. The report identifies partial results and limits paired comparisons to observed cases. [Groq data controls](https://console.groq.com/docs/your-data)

Review each valid draft against the [frozen plan](../reports/generation/stage-3-5-1/frozen-plan.json), [development worksheet](../reports/benchmark/development-v2/review-worksheet.md), and exact cited passages. Save `review.json` in the output directory. Use exact model IDs at the top level. For each model, map every valid case ID to an object containing five reviewed booleans, `technical`, `complete`, `language`, `faithful`, and `citation_support`. Use an empty map for a model with zero valid drafts. Record review authorship separately. Operational and structural failures are unsuccessful and need no semantic grade.

```powershell
& '.venv/Scripts/python.exe' -B scripts/run_groq_feasibility.py report
# After semantic review, this runs only for candidates that passed.
& '.venv/Scripts/python.exe' -B scripts/run_groq_feasibility.py clarifications --confirm-free-public @groqLimits
Remove-Item Env:GROQ_API_KEY
```

To score clarifications, save `clarification-review.json` with a map from model IDs to valid clarification IDs and their reviewed booleans, then rerun `report` offline. The report includes paired gains and losses against the local controls and the other candidate, per-language scores, draft-attempt p95, actual prompt and completion tokens, separately reported reasoning tokens where available, and sanitized failure counts. Throttle waits are recorded separately. Hosted aliases do not guarantee immutable model weights.

## Observed development result

The owner-run session returned both canaries, all 16 GPT-OSS drafts, and nine Qwen drafts. The second Qwen 429 interrupted the run before Qwen's tenth draft. The original logs lack the headers needed to attribute that 429 to a specific quota. AI-assisted offline review assessed every saved draft against the frozen required facts and exact cited passages. Independent human validation is pending.

| Draft-level metric | GPT-OSS 120B | Qwen3.8 27B |
| --- | ---: | ---: |
| Technically accurate claims | 14/16 | 8/9 |
| All required facts covered | 11/16 | 6/9 |
| Requested language and register | 9/16 | 9/9 |
| Faithfulness and citation support, each | 13/16 | 8/9 |
| Fully correct by the frozen technical rubric | 8/16 | 5/9 |
| Fully correct multi-document drafts | 4/8 | 4/8 |

All eight multi-document requests were reviewed for both models. The seven remaining Qwen cases are straightforward, so the best possible eventual Qwen outcome is 12/16 overall and 4/8 multi-document. Both candidates missed the 13/16 and 7/8 targets. GPT-OSS used formal Arabic or English for all four Jordanian cases. Both models missed important qualifiers, including the Origin Analytics timing boundaries and the inability to infer the cause of a TLS handshake failure from 525 alone. GPT-OSS conflated DNS wildcard resolution with certificate coverage in one case. Qwen answered that case correctly but invented a rule-structure requirement in the WAF case.

On the nine matched drafts, each model answered five correctly. GPT-OSS spent 10,060 total reported tokens (2,012 per correct draft) and Qwen spent 11,215 (2,243 per correct draft). Qwen used 3,264 reported reasoning tokens versus 495 for GPT-OSS on those nine requests. Reasoning is already included in completion totals. No clarification phase was run because neither model passed.

## Resume preview and quota controls

The offline preview remains available as a reproduction check. The owner declined the seven remaining requests. They cannot change the adoption decision under the current rubric. Continue using the local evidence view.

```powershell
& '.venv/Scripts/python.exe' -B scripts/run_groq_feasibility.py resume-preview
& '.venv/Scripts/python.exe' -B scripts/run_groq_feasibility.py report
```

The preview uses no credentials or inference. It checks the frozen schedule, output rows, and attempt receipts. It skips both canaries, 16 GPT-OSS drafts, and nine Qwen drafts. New attempt rows carry model, phase, and case ID. An exclusive local lock prevents concurrent writers. A saved 429 may use its one remaining retry. Unknown outcomes require reconciliation. Keep the original logs in place.

The seven pending attempts reserve 26,786 tokens. At most two further retry attempts are possible after charging the previously rejected case as a retry and retaining the earlier successful retry. The pending worst case is 35,453 tokens, or 168,007 including prior reservations. Use a minimum of 65 seconds between request starts, extend it for Groq's reset intervals and `Retry-After`, and verify the Free plan and quota headroom in the console before any approved resume. The highest pending estimate is 2,679 input plus 2,048 completion tokens. If the console shows split minute limits, supply both `--itpm` and `--otpm`. The combined limit alone cannot confirm that a request fits each bucket. The original study reservations are charged against the supplied daily allowance on resume. [Groq rate limits](https://console.groq.com/docs/rate-limits)
