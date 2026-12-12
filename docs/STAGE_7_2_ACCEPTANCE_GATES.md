# Phase 7.2 final acceptance gates

The Windows candidate remains at base `c6f2770`. The completed native comparison verifies retrieval, ranking parity, latency, board VRAM and device selection. The separate targeted trial verifies interpreter and sampled process-tree memory. The final candidate report records the integrated regression and installation evidence for the later packaging and asset-loading changes. [Final candidate](STAGE_7_2_PORTFOLIO_PACKAGE.md#final-phase-72-candidate)

## Completed native comparison

The saved trial `data/processed/phase72/manual-b1687661f0344d369b4a0dde1936cc85` used the same release, verified index, and promoted 3,000-estimated-token profile in both arms. All 24 retrieval requests completed. Direct comparison of the 12 saved pairs confirmed 12/12 exact packed chunk orders, 12/12 identical top chunks, and Jaccard similarity of 1.0 in every pair. All five compute scenarios passed: explicit CPU and CUDA in the comparison, Auto on each installation, and explicit CUDA rejection on the CPU-only installation with guidance to restart on CPU. The five synchronized preflights passed. Both benchmark arms exited zero with empty guard fault and cleanup error lists.

| Measurement | CPU | CUDA |
| --- | ---: | ---: |
| Evidence service startup | 129.439 s | 98.011 s |
| Serial retrieval p95, 12 requests per arm | 200.299 ms | 126.768 ms |
| Peak board VRAM | 0 MiB | 1,293 MiB |
| Minimum available system RAM, synchronized PDH samples | 6.225 GiB | 7.416 GiB |
| Minimum available system RAM, fast Windows samples | 5.358 GiB | 6.860 GiB |
| Peak interpreter or process-tree RAM in this comparison | Invalid attribution | Invalid attribution |

Latency covers retrieval service calls on this laptop. VRAM is a board-wide sample. The ranking result covers the exercised queries and pinned inputs. The available RAM readings describe system headroom independently of process attribution.

### Peak RAM attribution and recovery

The original benchmark took both current RSS and `peak_wset` from `psutil.Process(Popen.pid)` only. On these two Windows installations, `Scripts/python.exe` redirects execution to a separate interpreter. A child probe of each exact environment executable confirmed that the Python script ran in a child PID under the launcher. Both idle launchers measured 4,358,144 bytes, matching the CPU trial's recorded peak. The saved CPU and CUDA maxima are 4,358,144 and 4,349,952 bytes, or 4.15625 and 4.1484375 MiB using `2**20` bytes per MiB. They belong to the launcher PIDs, so they are invalid as retrieval worker peaks. Windows reports working-set counters in bytes. [Python redirectors](https://docs.python.org/3.12/library/venv.html#venv.EnvBuilder.setup_python) · [Windows process memory counters](https://learn.microsoft.com/en-us/windows/win32/api/psapi/ns-psapi-process_memory_counters_ex)

There were 650 CPU polls and 493 CUDA polls, spanning the worker's progress events, with maximum gaps of 0.328 s and 0.219 s. All RSS samples targeted the launcher, including 293 zero readings for CPU and 300 for CUDA. Neither the progress stream nor the receipts recorded interpreter PID-level memory or descendant samples. No process creation records were available through the checked Windows event channels. Even a recovered historical PID would provide identity only. Subtracting available system RAM from a baseline would include shared pages, file cache and other processes, so it cannot recover worker peak RSS. Preserve the original receipt fields as captured and omit them from accepted memory results.

The resource guard uses the machine-wide `GlobalMemoryStatusEx` physical-memory reading and independent synchronized PDH checks for available RAM, commit, page-outs, and freshness. These guard passes are independent of process attribution. The original runner's cleanup waited on the launch handle. The existing receipts do not independently attest descendant cleanup after an abort. [Fast RAM check](../scripts/stage55_trial.py#L454) · [Synchronized guard](../scripts/stage43_memory_guard.py#L57)

### Smallest useful memory follow-up

The benchmark-only harness launches the existing `Scripts/python.exe` suspended, assigns it to a kill-on-close Windows Job Object and resumes it. The interpreter handshake checks its image and venv, PID, creation time, parent and job membership before model loading. Retained native handles prevent PID reuse from redirecting a memory sample. The job's lifetime process count detects a child that starts and exits between polls. The final count must reconcile with the launcher, its interpreter, and at most one audited `cmd.exe /c "ver"` from the pinned CPython Windows version fallback. Unexpected process creation invalidates the receipt. Bounded cleanup requires zero active job members. [Process attribution](../scripts/phase72_process_tree.py) · [Windows Job Objects](https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects)

The controller samples the active owned processes at approximately 200 ms intervals, with mandatory samples before model loading, after warm-up, and immediately after the representative search while the model is resident. The worker records its OS lifetime peak working set after service teardown. The receipt reports this separately from peak sampled combined working set and private commit. Combined working set can count shared pages twice. The receipt counts samples that included the version helper. Its memory may fall entirely between samples even when its existence is verified. The run uses one cold service start, the normal warm-up and one query per device, `What does Cloudflare Error 522 mean?`. The original 24-request receipts remain the basis for ranking and latency acceptance.

The first targeted CPU attempt, `data/processed/phase72/memory-f71e9d80af3b4f36bac58be951dda465/cpu`, passed resource preflight and stopped after 4.437 seconds at the Torch/tokenizer import stage. The initial two-process assumption rejected the additional Windows version process before model weights loaded. The Job Object reached zero active members, with no cleanup errors or completed requests. The CUDA arm was skipped in that attempt. Model-free import and process probes identified and verified the exact CPython version fallback without changing it. Seventeen focused tests passed, and real Windows probes in both trial environments verified creation-time and ancestry checks, the helper count and cleanup.

## Targeted RAM results

The corrected trial `data/processed/phase72/memory-d6c3afc4c1f34e34bb109e1af81efbc2` completed one cold service start, normal warm-up, and one identical Error 522 query on each device. Both source integrity checks passed against the candidate manifest under Torch `2.10.0+cpu` and `2.10.0+cu128`. Release, index and profile identities matched the accepted comparison. Both queries returned the same ordered chunks as the corresponding original query. Each arm verified the interpreter's ancestry and reconciled three lifetime job members, including one audited version helper. The helper exited between samples in both arms. Both workers exited zero and both Job Objects reached zero active members, with no guard faults or cleanup errors.

| Measurement | CPU | CUDA |
| --- | ---: | ---: |
| Interpreter lifetime peak working set | 3,987.2 MiB | 3,286.9 MiB |
| Peak sampled combined working set | 3,787.6 MiB | 3,231.0 MiB |
| Peak sampled combined private commit | 5,157.2 MiB | 4,884.7 MiB |
| Minimum available system RAM, synchronized PDH | 4.205 GiB | 5.111 GiB |
| Minimum available system RAM, fast samples | 3.295 GiB | 4.146 GiB |
| Minimum available system RAM during synchronized preflight | 7.147 GiB | 7.072 GiB |
| Peak board VRAM | 0 MiB | 1,293 MiB |
| Full tree samples / maximum sample gap | 115 / 0.266 s | 214 / 0.437 s |
| Evidence-service startup | 21.736 s | 41.785 s |
| Representative query | 203.632 ms | 234.794 ms |

Windows tracks the interpreter's own lifetime maximum through workload teardown. The tree maximum is the largest same-poll sum, so it can be below the interpreter's lifetime maximum. Shared pages can contribute to more than one working set. Private commit measures committed private memory and does not measure physical residency. A cold service start uses a new process and does not clear the operating-system cache. These two requests supply memory evidence only. The 24-request comparison above remains the latency and ranking receipt.

## Failed CPU arm and follow-up

The preserved `data/processed/phase72/manual-577a2ad22b3044acbfc8d5dc4b08aff4/cpu` receipt contains 139 accepted PDH samples. Available system RAM fell from **6.050 to 2.371 GiB** over approximately **139 seconds**. The board stayed at **10 MiB** over 542 samples. Both runtime source checks passed, the PDH fault list was empty, and both worker output files were empty. Nine counter issues were recorded separately. No matching Application crash or system resource-exhaustion event was found in the interval checked. Empty worker output gives no evidence of how far the child progressed because the old runner printed results only after all 12 requests.

The exact stop trigger is unresolved. The old runner omitted the fast RAM sample, the worker's exit status and peak memory, and any record of startup or per-request progress. A transient fast RAM reading below 2 GiB, a parent-side telemetry check, and an independent worker exit remain distinguishable only in a future instrumented run. The approximately 139-second file window is shorter than the 170-second watchdog. It does not measure exact worker lifetime.

The diagnostic follow-up introduced `worker-progress.jsonl`, `guard.json`, and `termination.json` for startup stages, resource samples, the primary stop reason, and separate cleanup errors. The current memory trial also records process-tree checkpoints and samples. Monotonic timestamps allow local correlation. Keep receipts under the ignored trial directory. The five-second request limit is checked on return from the synchronous search and the separate watchdog bounds the whole worker.

The initial seven synthetic tests covered guard boundaries and diagnostic output. The memory follow-up extends them to PID identity, early-exited descendants, same-sample accounting and zero-member cleanup. [Benchmark runner](../scripts/profile_phase72.py) · [Synthetic tests](../tests/test_profile_phase72.py)

### CPU loading assessment

- The pinned safetensors header declares 310 BF16 tensors with 1,191,553,024 bytes of weights (1.110 GiB). Storing all those values at the existing FP32 precision would take 2,383,106,048 bytes (2.219 GiB) before libraries, buffers, inference scratch space, and index memory. These are calculated weight sizes, independent of the failed run's unmeasured peak worker memory. [Encoder load](../src/supportiq/dense_encoder.py#L77)
- Transformers 4.57.6 initializes this class of model on the meta device, then reads a safetensors slice and casts each parameter as it loads. The read-only mapped pages and the growing FP32 weights can coexist. Inspection found one model load. The final CPU-to-CPU `.to()` traverses the model without copying already-matching tensors. The `low_cpu_mem_usage` argument is consumed without effect in this pinned version. [Loader implementation](https://github.com/huggingface/transformers/blob/v4.57.6/src/transformers/modeling_utils.py#L671-L783) · [PyTorch tensor conversion](https://docs.pytorch.org/docs/2.10/generated/torch.Tensor.to.html)
- First obtain a stage-level trace in a quiet session with more headroom than the failed run. The existing CPU-only wheel, safetensors, metadata-first model initialization, and serial inference already limit extra copies. If the measurements show a temporary overlap, evaluate deferring unrelated allocations until after weight loading, keeping integrity checks before readiness. If the trace isolates the first forward pass, profile CPU thread and allocator workspace separately. Any proposed runtime change would preserve FP32 and the pinned assets and require a targeted ranking parity check. [Startup order](../src/supportiq/data/hybrid_baseline.py#L122)

## Run the targeted RAM trial

Run the block in an ordinary Windows PowerShell session from the SupportIQ repository root. Use the already provisioned CPU-only installation and CUDA environment. Stop the evidence service so it releases the index lock. Leave generation and diagnostics disabled. Run the two arms serially on the same host. If either arm fails, preserve its receipt and stop. The trial uses the 4.7 GiB startup floor, 2 GiB runtime floor, paging, commit and telemetry freshness checks, 170-second worker watchdog, and five-second request limit.

```powershell
$ErrorActionPreference = 'Stop'
$phase = (Resolve-Path 'data/processed/phase72').Path
$cpu = (Resolve-Path "$phase/install-smoke/environment/Scripts/python.exe").Path
$cuda = (Resolve-Path 'data/processed/retrieval/.venv-dense/Scripts/python.exe').Path
$workspace = (Resolve-Path "$phase/install-smoke/workspace").Path
$pack = (Resolve-Path "$phase/review-final/extracted").Path
$manifestDigest = 'a136e4ab77b0d268cce7f4959a5b85bde4bd08e8b13118480e663c020219eee8'
$releaseId = 'cf-1c3060114ded4dc19eb6b2240709aaaabf5e3796b3094a4b8064d084284b9249'
$indexId = 'eb2ce293aefb1dbcae3fa49938a2556660940983ec27da706efc001f00161011'
$profileDigest = '89a02f07e53ee56acbb34ea62feb072b8498bc77b4f48acd0fa6430beb259908'
$index = Join-Path $workspace "data/processed/retrieval/dense-indexes/$indexId"
$run = Join-Path $phase ('memory-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $run | Out-Null
Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
$env:HF_HUB_DISABLE_TELEMETRY = '1'

function Assert-Phase72Hash([string]$Path, [string]$Expected) {
    if ((Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash -ne $Expected) {
        throw "SHA-256 mismatch for $Path"
    }
}

Assert-Phase72Hash "$pack/application-manifest.json" $manifestDigest
Assert-Phase72Hash "$workspace/config/retrieval/cloudflare-stage41-budget3000.json" $profileDigest
Assert-Phase72Hash "$workspace/data/processed/releases/cloudflare/$releaseId/manifest.json" '9a69a13cf1553bb7784476f8b442ba764c389aa202a8330698c2b3f44048606c'
# Verify container bytes before Qdrant can deserialize the trusted local index.
Assert-Phase72Hash "$index/manifest.json" 'cb80d7c0f525694026307ced6d4dc0a9b608b3b27ca767f9fe154edf71aa004f'
Assert-Phase72Hash "$index/qdrant/meta.json" 'b1c32b90495334e894f40bf39aa338af191e89a8dac1018dd8f1e64ab6491ddd'
Assert-Phase72Hash "$index/qdrant/collection/chunks/storage.sqlite" 'a86d164a037f9b6b12d7e17d2f68aa43ecdf3fe82a026888cbf6a40b7dde3b16'

$checkSource = @'
from hashlib import sha256
from pathlib import Path
from importlib.metadata import version
import json
import sys
import supportiq

manifest = json.loads(Path(sys.argv[1]).read_bytes())
module = Path(supportiq.__file__).resolve().parent
for name, item in manifest['files'].items():
    if name.startswith('src/supportiq/'):
        actual = sha256((module / name.removeprefix('src/supportiq/')).read_bytes()).hexdigest()
        if actual != item['sha256']:
            raise SystemExit(f'Runtime source mismatch: {name}')
wheel = version('torch')
if wheel != sys.argv[2]:
    raise SystemExit(f'Unexpected Torch wheel: {wheel}')
print(f'Candidate runtime source verified for {wheel}')
'@
$checkSource | & $cpu -I -B - "$pack/application-manifest.json" '2.10.0+cpu'
if ($LASTEXITCODE -ne 0) { throw 'CPU runtime verification failed' }
$checkSource | & $cuda -I -B - "$pack/application-manifest.json" '2.10.0+cu128'
if ($LASTEXITCODE -ne 0) { throw 'CUDA runtime verification failed' }

foreach ($arm in @(@{device='cpu'; python=$cpu}, @{device='cuda'; python=$cuda})) {
    $device = $arm.device
    & $cpu -B scripts/profile_phase72.py $workspace "$run/$device" $arm.python $device --memory-only
    if ($LASTEXITCODE -ne 0) { throw "Memory trial stopped. Inspect $run/$device/termination.json and worker-progress.jsonl" }
    $record = Get-Content "$run/$device/receipt.json" -Raw | ConvertFrom-Json
    if ($record.device -ne $device -or $record.trial -ne 'memory_only' -or
        $record.release_id -ne $releaseId -or $record.index_id -ne $indexId -or
        $record.profile_sha256 -ne $profileDigest -or @($record.requests).Count -ne 1 -or
        $record.total_owned_processes -ne (2 + $record.audited_platform_helpers) -or
        -not $record.worker_tree_cleanup_confirmed) {
        throw "Invalid memory receipt for $device. Keep $run for review."
    }
}
Write-Host "Memory receipts: $run"
```

Even in memory-only mode the runner checks the admitted release, embedding pin and complete vector digest during startup. Review `receipt.json`, `termination.json`, and `guard.json` for each arm. Report interpreter peak, sampled tree peaks, sample count and gaps with the resource gate and cleanup results. Keep these separate from the accepted retrieval comparison.

## Historical selector verification

The three standalone selector probes below are retained for reproducibility. Their saved results are already accepted. They are outside the targeted memory procedure.

```powershell
$probe = @'
import json
import sys
from supportiq.compute_device import CudaUnavailableError, resolve_device

mode, expected = sys.argv[1:]
try:
    actual = resolve_device(mode)
except CudaUnavailableError as exc:
    if expected != 'cuda_unavailable' or '--compute-device cpu' not in str(exc):
        raise
    print(json.dumps({'mode': mode, 'outcome': expected, 'message': str(exc)}))
else:
    if actual != expected:
        raise SystemExit(f'Expected {expected}, got {actual}')
    print(json.dumps({'mode': mode, 'effective_device': actual}))
'@
function Invoke-Phase72Probe($Python, $Mode, $Expected, $Name) {
    & $cpu -B scripts/stage43_memory_guard.py --volume ([IO.Path]::GetPathRoot($workspace).TrimEnd('\')) |
        Set-Content "$run/$Name-preflight.json" -Encoding UTF8
    if ($LASTEXITCODE -ne 0) { throw "$Name preflight failed" }
    $probe | & $Python -I -B - $Mode $Expected | Tee-Object -FilePath "$run/$Name.json"
    if ($LASTEXITCODE -ne 0) { throw "$Name failed" }
}
Invoke-Phase72Probe $cpu auto cpu 'auto-on-cpu'
Invoke-Phase72Probe $cuda auto cuda 'auto-on-cuda'
Invoke-Phase72Probe $cpu cuda cuda_unavailable 'explicit-cuda-without-cuda'
```

Keep all receipts under the ignored run directory. Review rank changes case by case before making a parity claim. CPU FP32 and CUDA FP16 can differ without an input identity change. Twelve calls across four distinct queries do not establish wider relevance or load performance.

## Advisory dispositions

The OSV output has eight distinct advisory families for Torch `2.10.0` (`+cpu` and `+cu128` where applicable) and Transformers `4.57.6`. Scores below are from the named sources. Package-range matches establish inventory exposure. Applicability here is a static review of the supported reviewer search path, not exploitation testing or a disposition for every bundled development script.

| Advisory | Affected and fixed versions | Severity | SupportIQ applicability and mitigation |
| --- | --- | --- | --- |
| Torch JIT memory corruption, CVE-2025-3000 | GitHub lists `<=2.12.1`. Fixed in `2.13.0` | GitHub Low 1.9. Its older description uses a different severity label. | Requires the affected local `torch.jit.script` path. The reviewer pipeline uses eager inference with the pinned model and does not run JIT scripts. Keep scripted user code outside the workflow. Use the patched Torch line for broader use after device and index revalidation. [GHSA-rrmf-rvhw-rf47](https://github.com/advisories/GHSA-rrmf-rvhw-rf47) |
| Torch `.pt2` deserialization, CVE-2026-4538 | PyPA lists an unknown lower bound through `2.10.0`. No upstream fixed release confirmed. Debian still lists newer builds as affected. The referenced PyTorch PR closed without merging. | PyPA/OSV High 7.8. GitHub's unreviewed entry says Moderate. | A locally supplied untrusted `.pt2` archive must be opened through the export loader. The reviewer path loads only verified Qwen safetensors and never uses `torch.export.load`. Reject `.pt2` inputs. An unrelated Torch upgrade does not establish a fix. [PyPA/OSV](https://osv.dev/vulnerability/PYSEC-2026-139) · [Debian](https://security-tracker.debian.org/tracker/CVE-2026-4538) · [Upstream status](https://github.com/pytorch/pytorch/pull/176791) · [GHSA](https://github.com/advisories/GHSA-33x2-ppm4-v46v) |
| Transformers model-config code execution, CVE-2026-4372 | `<5.3.0`. Fixed in `5.3.0` | GitHub High 7.8 | Requires loading an attacker-controlled model configuration. This is the closest finding to SupportIQ's model loader because the defect bypasses `trust_remote_code=False`. The supported path hashes all four Qwen files before loading and supplies a pinned local model. Retain the hash allowlist, offline operation and a trusted, non-shared workspace. Prioritize a validated patch for any broader model input policy. [GHSA-29pf-2h5f-8g72](https://github.com/advisories/GHSA-29pf-2h5f-8g72) |
| Transformers Trainer checkpoint state, CVE-2026-1839 | Transformers `<5.0.0rc3`. GitHub first fix `5.0.0rc3`, PyPA lists `5.0.0` stable. Published exploitability requires Torch `>=2.2,<2.6`. | GitHub Moderate 6.5 | The reviewer runtime neither resumes a `Trainer` checkpoint nor uses that Torch range. Keep training-state loading and arbitrary checkpoints out of the supported workflow. [GHSA-69w3-r845-3855](https://github.com/advisories/GHSA-69w3-r845-3855) · [PyPA/OSV](https://osv.dev/vulnerability/PYSEC-2026-2288) |
| Transformers LightGlue initialization, CVE-2026-5241 | GitHub lists `<5.5.0`. Fixed in `5.5.0` | GitHub High 8.0 | Requires loading LightGlue with hostile model configuration. No LightGlue or vision model initializes in pinned Qwen retrieval. Keep the model allowlist, and require a patched version before enabling LightGlue inputs. [GHSA-fgcw-684q-jj6r](https://github.com/advisories/GHSA-fgcw-684q-jj6r) |
| Transformers custom generation cache write, CVE-2026-80047 | GHSA/CERT note says `4.49.0–5.8.1`. The updated CVE entry says `4.57.0–5.16.1`. Both include `4.57.6`. The GHSA has no patched-version field. Upstream `5.17.0` release notes confirm the fix PR. | GitHub High 7.8 | Custom generation from an attacker-controlled repo can cause an unauthorized cache write before consent. Execution still requires a later trusted load. The reviewer uses encoder inference with generation disabled. Keep arbitrary generation and shared prior model caches outside the workflow. [GHSA-x9r9-c232-4q39](https://github.com/advisories/GHSA-x9r9-c232-4q39) · [CVE record](https://www.cve.org/CVERecord?id=CVE-2026-80047) · [Upstream 5.17.0](https://github.com/huggingface/transformers/releases/tag/v5.17.0) |
| Transformers tokenizer/processor export path traversal, CVE-2026-9856 | `<5.10.0`. Fixed in `5.10.0` | GitHub High 7.1 | Requires exporting a tokenizer or processor with an attacker-controlled template. The reviewer only reads the verified tokenizer. It does not call `save_pretrained` or accept templates. Keep export and user-supplied templates outside this workflow. [GHSA-xrqw-3rrv-vx5w](https://github.com/advisories/GHSA-xrqw-3rrv-vx5w) |
| Transformers X-CLIP checkpoint conversion, CVE-2025-14929 | PyPA lists an unknown lower bound through `5.0.0rc0`. The advisory confirms the last affected entry and leaves the fixed version unspecified. | PyPA/OSV and GitHub High 7.8 | Requires processing an untrusted X-CLIP conversion checkpoint. The reviewer uses Qwen text embeddings from verified safetensors and does not invoke conversion. Keep X-CLIP conversion and arbitrary checkpoints out of the workflow. [PyPA/OSV](https://osv.dev/vulnerability/PYSEC-2025-217) · [GHSA-8jfx-5878-hv4v](https://github.com/advisories/GHSA-8jfx-5878-hv4v) |

### Patched dependency evaluation

- The checksum-pinned Windows CPython 3.12 wheels for Torch `2.13.0+cpu` and `2.13.0+cu126` each resolved with Transformers `5.17.0` and Qdrant client `1.16.2` in an isolated environment. Torch removed its CUDA 12.8 build at `2.13.0`. The CUDA 12.6 candidate has an official Windows wheel and still needs a driver/runtime smoke. Using a direct official Torch wheel kept unrelated dependencies on PyPI. The first attempt with the whole Torch index failed because it shadowed PyPI's compatible `urllib3`. [PyTorch 2.13 release](https://pytorch.org/blog/pytorch-2-13-release-blog/) · [Official CUDA 12.6 wheel index](https://download.pytorch.org/whl/cu126/torch/) · [Transformers wheel provenance](https://pypi.org/project/transformers/5.17.0/#files)
- The isolated CPU installation passed `uv pip check` for all 48 packages, a primitive CPU tensor smoke, Qwen class import, and offline loading of the pinned Qwen config and tokenizer. Four synthetic English, Arabic and mixed probes matched the accepted token IDs, and both reported 32,768 model positions. The tokenizer class changed from `Qwen2TokenizerFast` to `Qwen2Tokenizer`, and resolution moved `huggingface-hub` from `0.36.2` to `1.33.0` and `tokenizers` from `0.22.2` to `0.23.3`. This was a scoped inference-dependency smoke. Model weights were verified as input files and were not loaded for inference. The CUDA candidate was resolved only, and full optional extras, driver behavior, embeddings and ranking were outside this smoke.
- The actual runtime identity check accepted the current CPU environment and rejected the patched pair against the same index. Both package versions contribute to the index backend fingerprint. Treat either change as a migration decision. Before adopting it, re-resolve the exact supported lock and check optional/local dependencies, CPU FP32 and CUDA FP16 encoder compatibility, model/tokenizer invariants, embedding dimensions and normalization, index and vector integrity, exact ranking/evidence comparisons against accepted inputs, and targeted offline startup and resources. The existing index stays pinned until the owner separately approves an index identity migration or a justified query-backend compatibility policy.
- Prioritize CVE-2026-4372 because it is closest to the supported model-loading path. The current supported path hashes the four allowlisted model files, requires a local Qwen model, disables remote code and excludes arbitrary model inputs. Keep those controls even on a patched version. Torch `2.13.0` addresses the JIT family. Transformers `5.17.0` covers the four explicitly patched Transformers families in the table and the custom-generation fix; its installed source checks trust before caching custom generation code. A fixed upstream release remains unconfirmed for the `.pt2` loader and X-CLIP conversion families. Neither operation is part of the supported search profile. The reviewed eight families establish a scoped disposition. A fresh full-lock advisory check is required if dependency changes are adopted. [Model config advisory](https://github.com/advisories/GHSA-29pf-2h5f-8g72) · [Transformers 5.17.0](https://github.com/huggingface/transformers/releases/tag/v5.17.0)

On 2026-12-12 the owner conditionally accepted the residual risk of retaining the pinned versions for the restricted local portfolio profile. This decision leaves all eight advisory dispositions in force. It relies on the independently trusted artifacts, verified local loading and exclusion of arbitrary model inputs. Modernization requires separate encoder and index compatibility validation and owner approval.

## Corpus and index redistribution

**License eligibility is established for the reviewed text corpus and its derived index, subject to the conditions below.** Cloudflare's notice at `be75601da344ef0b015d0c3b6d31b97b26f684cd` applies CC BY 4.0 to documentation and other content and MIT to code, subject to stated exceptions. The expansion review inventoried all 223 article and partial inputs and left external media and material with unresolved rights out of the prepared corpus. The runtime release retains the three pinned license and notice files. The index validation confirmed that the 1,243 points use vectors plus the expected release and chunk identifiers as payloads. The proposed assets are the pinned release and its derived index. Model weights remain at the upstream Apache-2.0 source. [Pinned Cloudflare terms](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/README.md#license-and-legal-notices) · [Corpus rights review](STAGE_1_7_3_EXPANDED_PROCESSING.md#licensing-and-quarantine) · [Pinned Qwen terms](https://huggingface.co/Qwen/Qwen3-Embedding-0.6B/tree/97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3)

- Carry `LICENSE`, `LICENSE-CODE` and the upstream notice with both assets. Credit Cloudflare and contributors, preserve applicable supplied copyright and warranty notices and source links, and include the pinned revision, document/source-range mapping, and CC BY 4.0 link. Mark SupportIQ's selection, normalization, partial expansion, enrichment, chunking, embedding and indexing as modifications as applicable. Preserve the MIT notice for upstream code. Keep trademarks, branding and any implication of endorsement outside the distribution. Do not impose downstream restrictions on the CC-licensed material. [CC BY 4.0 §§2–4](https://creativecommons.org/licenses/by/4.0/legalcode.en) · [MIT code notice](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/LICENSE-CODE)
- Preserve source provenance and SupportIQ evidence restrictions in the release. The restrictions govern application use of evidence and leave downstream license rights intact. Publish neither quarantined sources nor third-party media, weights, private records, or mutable local state. Carry attribution alongside the index, including the mapping from point IDs to the attributed chunks, without assuming that every jurisdiction treats embeddings as freely distributable without those notices.
- Local Qdrant 1.16.2 deserializes persisted SQLite records with `pickle.loads`. Its semantic vector checksum is checked after the database opens. The new pre-open gate verifies the exact index manifest, `meta.json`, and `storage.sqlite` against a SHA-256 manifest pin carried by the independently verified application. Setup authenticates the separate ZIP and every member, then stages and rechecks the destination. Evidence startup checks again before constructing Qdrant. Missing, modified, linked, and unexpected paths, including SQLite sidecars, fail closed. The archive omits the runtime lock. Startup tolerates only a bounded regular local `.lock`. The gate relies on a trusted local workspace with no untrusted concurrent writers. [Pinned Qdrant persistence implementation](https://github.com/qdrant/qdrant-client/blob/v1.16.2/qdrant_client/local/persistence.py)

### Distribution candidate verification

`data/processed/phase72/distribution-review/supportiq-cloudflare-corpus-index.zip` contains 20 pinned corpus/index/attribution members and one manifest, totaling 21,617,214 bytes. Archive SHA-256 `979c9176f101e127b4ddcefb4cb382a8d971376db77fc66419654652f9e2fe0e`. Independently pinned manifest SHA-256 `04291e6983ee75c7cded4b9597eaa85d78525f45245167ae0371f315b6d6876c`. The ZIP excludes the model, active pointer, locks, journals and operational files. It carries the full licensed corpus release, pinned index, and [attribution and transformation notice](PORTFOLIO_ASSET_ATTRIBUTION.md).

Fresh extraction verified all members. Source staging admitted exactly 23 files, including four model files from the separate verified source. An actual Qdrant reopen from a copied index verified 152 articles, 1,243 chunks and vector SHA-256 `86ef2bad939648374cc4f88d9386bcc954d5a1b21d83badcd5d2f893e52e8886`. Pre-open hashes also matched after close. The final application candidate subsequently completed fresh installation and guarded startup using this asset ZIP. [Quickstart](../QUICKSTART.md) · [Final candidate verification](STAGE_7_2_PORTFOLIO_PACKAGE.md#final-phase-72-candidate)

Reproduce the asset-only archive from the repository root with `python -B -m supportiq.portfolio_assets pack . <verified-asset-root> <new-archive>`. Verify a fresh extraction with `python -B -m supportiq.portfolio_assets unpack <archive> <new-directory>`. Publish the archive and manifest SHA-256 values through the authenticated release receipt when approved.
