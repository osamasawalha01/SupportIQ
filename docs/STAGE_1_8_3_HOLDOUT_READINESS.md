# Stage 1.8.3 portfolio holdout

**Status · Deferred by the project owner on December 2, 2026.** The owner reported this latest generation blocker.

> Slot could not be filled after four attempts; saved checkpoint remains usable (split_validation=4).

Held-out construction, cross-split leakage verification, sealing, and independent human validation remain incomplete. The private checkpoint remains in custody. The committed infrastructure and the runbook below are retained for a future owner-approved resumption. Stage 1 is complete for development purposes using the approved development partition. [Decision D014](DECISIONS.md#stage-18-closeout)

The approved single-owner amendment allows a sealed portfolio holdout based on private AI-assisted validation and owner acceptance. Independent human validation remains pending. The strict path still requires independent human sign-offs and retains its original seal contract. Both paths use the same benchmark schemas, technical quotas, corpus evidence restrictions, and split isolation checks. [Original benchmark protocol](STAGE_1_8_1_BENCHMARK_PROTOCOL.md)

## Custody readiness

| Prerequisite | Result |
| --- | --- |
| Development reference | The 60 owner-accepted development groups use `cloudflare-v2.0.0` and match the active corpus identity. |
| Encrypted local vault | Owner reports the VeraCrypt container is configured. The workflow checks the mounted drive's VeraCrypt device identity before opening a private file. |
| Account isolation | The dedicated account exists and is enabled. The owner reports that access-isolation tests passed. The workflow checks the process account before opening a private file. |
| Offline AI | The owner reports successful offline inference with Qwen3.5-4B. The custody preflight verifies a local cached model and a synthetic structured response. |
| Development input gate | Verified with synthetic fixtures. The loader accepts development records and rejects a held-out declaration before validating any scenario fields. The normal development command supplies one explicit development file. |
| Private construction and sealing | Deferred after the owner-reported generation blocker. The checkpoint contents and progress were not inspected. Cross-split results and a seal commitment remain outstanding. |

## Preflight before authoring

1. Under the dedicated custody account, mount the encrypted volume and place a harmless canary there. From the ordinary, non-elevated development session, verify read access is denied while the vault is mounted and that the volume is unavailable after dismount. Verify the custody account can read the canary. Record results inside custody. Keep the vault and its backups outside Git, synced folders and CI.
2. Run only a harmless synthetic prompt through an already-cached model in custody. Confirm generation works with external networking disconnected, Ollama bound to loopback and cloud features disabled. Keep model output, temporary files, diagnostics and review notes in the encrypted workspace. Do not use Codex, shared chat, or external AI services for holdout work. [Ollama local-only configuration](https://docs.ollama.com/faq#how-do-i-disable-ollamas-cloud-features)
3. Verify that ordinary development uses `load_development_partition()` with a named development file. Confirm a synthetic `held_out` input is rejected without row data in the error. This is an application-level guard. The locked volume and account permissions provide the file-access boundary. [Development validation command](../reports/benchmark/development-v2/quality.md)

## Run from PowerShell in custody

Use a custody checkout containing this infrastructure and a working uv environment. The checkout must be on a different drive from the VeraCrypt vault. Choose a local handoff directory that both accounts can access. Substitute its path for `D:\SupportIQ-Handoff` in both terminals.

From the development checkout, copy the accepted development file, the active pointer, and only the files named by the approved release manifest. Prepare the handoff before starting Ollama or opening any private benchmark files.

```powershell
$ErrorActionPreference = 'Stop'
$handoff = 'D:\SupportIQ-Handoff'
$registry = 'data\processed\releases\cloudflare'
$release = Get-Content -Raw -LiteralPath 'data/manifests/cloudflare-expanded.release.json' | ConvertFrom-Json
$active = Get-Content -Raw -LiteralPath "$registry\active.json" | ConvertFrom-Json
if ($active.active -cne $release.release_id) { throw 'The active release differs from the approved snapshot.' }
if (Test-Path -LiteralPath (Join-Path $handoff 'data')) { throw 'Choose an unused handoff directory.' }
$bundle = Join-Path $registry $release.release_id
$files = @('data\benchmark\cloudflare-development-v2.0.0.json', "$registry\active.json", "$bundle\manifest.json")
$files += @($release.artifacts.PSObject.Properties.Name | ForEach-Object { Join-Path $bundle $_ })
foreach ($file in $files) {
    $target = Join-Path $handoff $file
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $target) | Out-Null
    Copy-Item -LiteralPath $file -Destination $target
}
```

From the root of the custody checkout, import that handoff. The workflow checks the active pin at preflight and verifies the copied release before using its evidence. The handoff contains only approved inputs and can stay outside the vault. Keep private outputs separate from it.

```powershell
$ErrorActionPreference = 'Stop'
$handoff = 'D:\SupportIQ-Handoff'
if (-not (Test-Path -LiteralPath '.\pyproject.toml' -PathType Leaf)) { throw 'Run from the custody checkout root.' }
Copy-Item -LiteralPath (Join-Path $handoff 'data') -Destination (Get-Location).Path -Recurse -Force
```

Sign in as `SupportIQCustody`, disconnect external networking, and mount the VeraCrypt vault. Replace `X:\` below with its root. In a private terminal, start a fresh Ollama server on loopback. Leave this terminal open and use the already-cached `qwen3.5:4b` model. [Ollama local-only configuration](https://docs.ollama.com/faq#how-do-i-disable-ollamas-cloud-features) · [Ollama chat API](https://docs.ollama.com/api/chat)

```powershell
$vault = 'X:\'
if (@([Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners() |
    Where-Object Port -eq 11434).Count) { throw 'Close the existing Ollama server before starting custody.' }
$scratch = Join-Path $vault 'supportiq-tmp'
New-Item -ItemType Directory -Force -Path $scratch | Out-Null
$env:TEMP = $scratch
$env:TMP = $scratch
$env:OLLAMA_NO_CLOUD = '1'
$env:OLLAMA_HOST = '127.0.0.1:11434'
$env:OLLAMA_DEBUG = 'false'
ollama serve *> (Join-Path $vault 'ollama-custody.log')
```

In a second private terminal at the checkout root, run the preflight and generation commands. Generation and validation save each completed group on the encrypted volume. Rerun the interrupted command to resume with the same inputs. Validation can take substantially longer because it compares each held-out case with all 60 development cases and earlier held-out cases in small batches.

```powershell
$vault = 'X:\'
$env:OLLAMA_NO_CLOUD = '1'
$scratch = Join-Path $vault 'supportiq-tmp'
New-Item -ItemType Directory -Force -Path $scratch | Out-Null
$env:TEMP = $scratch
$env:TMP = $scratch
if (-not (Select-String -LiteralPath (Join-Path $vault 'ollama-custody.log') -Pattern 'Ollama cloud disabled:\s*true' -Quiet)) {
    throw 'Confirm Ollama finished starting in local-only mode.'
}
function Invoke-Holdout($Phase) {
    uv run --locked --offline --no-cache --no-sync python -B -m supportiq.data.holdout_custody $Phase --vault $vault --offline-confirmed
}
Invoke-Holdout preflight
if ($LASTEXITCODE -ne 0) { throw 'Custody preflight did not pass.' }
Invoke-Holdout generate
if ($LASTEXITCODE -ne 0) { throw 'Resume generation inside custody.' }
Invoke-Holdout validate
```

All workflow artifacts are under `SupportIQHoldout` on the encrypted drive. Review the draft and private validation report there. The AI checks use the same model as generation. For unsupported in-domain judgments, the workflow screens the entire prepared corpus with literal tokens and supplies a shortlist for closer inspection. A shortlist cannot establish absence. The owner reviews the evidence, multilingual equivalence, and semantic flags privately. Generated family IDs are provisional. Confirm each family assignment and revise any genuinely problematic draft before rerunning `validate`.

Copy `acceptance-template.json` to `owner-acceptance.json` and `owner-review-template.json` to `owner-review.json` inside the vault. Fill the date and attestations only after review, leave independent validation pending, and write a rationale for each lexical candidate and AI flag that you confirm is a false positive. Revise real conflicts and validate again before accepting. Record preflight and substantive evidence decisions in the owner review notes. The seal rejects stale validation, missing dispositions, and incomplete evidence. Use a local editor and UTF-8 without BOM.

```powershell
$private = Join-Path $vault 'SupportIQHoldout'
Copy-Item -LiteralPath (Join-Path $private 'acceptance-template.json') -Destination (Join-Path $private 'owner-acceptance.json')
Copy-Item -LiteralPath (Join-Path $private 'owner-review-template.json') -Destination (Join-Path $private 'owner-review.json')
```

After completing those two private JSON files, seal and verify.

```powershell
Invoke-Holdout seal
if ($LASTEXITCODE -ne 0) { throw 'The private package was not sealed.' }
Invoke-Holdout verify
```

The key is generated inside custody and kept beside the sealed archive on the same encrypted volume. Share only the opaque commitment and approved aggregate results. Close private tools and dismount the volume before development.

## Closeout privacy review

The workflow checks the Windows account and VeraCrypt device before it opens private files. It rejects reparse points along private paths and uses regular-file checks for private reads. Checkpoints, atomic write siblings, the archive staging directory, and the key all use the vault. The run commands send temporary files from both terminals and Ollama logs to that volume. Keep the drive mounted at the same letter until both processes have exited.

The Python client uses a fixed loopback address, rejects redirects, and accepts only the cached local model. The server startup check and physical network disconnection are separate controls. The CLI reports counts, generic failures, and the opaque commitment. The owner-reported access test remains the evidence of mounted-volume permissions. The code's identity and device checks do not establish ACLs, prevent privileged access, or encrypt system paging and crash dumps.

## Validation and sealing design

The generator fills 40 slots with four formulations each. It follows the approved topic allocation and the outcome counts of 12 straightforward, 8 multi-document, 8 clarification, 8 unsupported in-domain, and 4 out-of-domain. The validator checks exact duplicates, technical literals and scenario families across partitions, then checks pinned evidence mappings and shared-source restrictions. Local model judgments about evidence sufficiency, dialect, and intent overlap guide the owner's review.

The separate version 1 portfolio seal binds the SHA-256 hashes of both canonical partitions, the evidence mapping, the owner acceptance and the exact validation record with a portfolio-specific HMAC domain. For a future held-out cycle, follow the protocol's before-tuning seal requirement. Freeze the retrieval configuration, scorer and thresholds before opening the holdout for final evaluation. Development-only iterations under D014 remain development evidence. [Evaluation protocol](STAGE_1_8_1_BENCHMARK_PROTOCOL.md)

Encryption and account permissions reduce accidental exposure. They cannot stop the owner or a privileged process from reading data while the volume is unlocked. The HMAC detects changes relative to the recorded commitment. It cannot prove when the commitment was made or that the owner avoided inspecting or remembering cases. AI-assisted review can miss factual gaps, dialect problems, and cross-language duplicates. If exposure influences tuning, treat that run as development evidence and replace and reseal the affected families before reporting held-out performance.

## Relevant checks

```powershell
$testTemp = Join-Path ([IO.Path]::GetTempPath()) ('supportiq-portfolio-' + [guid]::NewGuid().ToString('N'))
uv run --locked --offline pytest tests/test_benchmark_v2.py tests/test_benchmark_schemas.py --basetemp $testTemp
```

All 96 targeted tests passed. Branch coverage was 93.51% across the targeted modules, 91.30% for authoring, and 87.50% for custody. Synthetic tests cover the complete private workflow, allocation, checkpoints, adjudication, loopback transport, tampering, and separation from the strict seal. The development session also confirmed that the dedicated account is enabled and that the custody command rejects the development identity before opening a private file. Mounted-drive and live-model checks run when the owner invokes preflight in custody.

The owner's full run passed 475 tests. The saved coverage database measured 1,330 of 1,448 branch destinations, or 91.85% pure branch coverage. Statement coverage was 97.25% and combined coverage was 95.93%, which rounds to 96%. Closeout read the saved database without rerunning tests.
