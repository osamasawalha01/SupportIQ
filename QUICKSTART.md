# SupportIQ Windows quickstart

SupportIQ searches a pinned snapshot of Cloudflare documentation and displays verified source excerpts in English and Arabic. Search runs locally after setup, with one active search at a time. Generated answers, live diagnostics, and PostgreSQL feedback are disabled in the default profile. Reviewers can start with the [no-install walkthrough](docs/PORTFOLIO_WALKTHROUGH.md).

## Prepare the inputs

- Use Windows x64, normal user PowerShell, Python 3.12.12, and uv 0.12.7. The prebuilt React application requires no Node.js installation. Allow disk space for the approximately 1.2 GB model snapshot, a staged model copy, the Python environment and install cache. Keep loopback port 8000 free. CPU and CUDA modes were evaluated on a 16 GiB RAM Windows laptop with an RTX 3060 Laptop GPU and 6 GiB VRAM. Resource-guarded acceptance requires at least 4.7 GiB available before startup and 2 GiB throughout operation. Other hardware configurations require their own validation.
- Obtain the application ZIP and its two expected SHA-256 values independently from the owner-approved release receipt. Use a trusted copy of the supplied setup script. The ZIP checksum is verified before extraction. The manifest checksum and member hashes are verified before staging. Review candidates identify the base commit and fingerprint the actual packaged working-tree source.
- Obtain the separate corpus/index ZIP and its expected SHA-256 from the independently trusted, owner-approved receipt. Setup checks the ZIP and authenticates every persisted member against the manifest SHA-256 pinned in the verified application. The model is separate. Place the four pinned Qwen inference files in the model snapshot path under `-AssetsDirectory`, or use a checkout where you ran the Qwen download below.

```powershell
.\setup-supportiq.ps1 -Archive .\supportiq-windows.zip `
  -ArchiveSha256 $trustedZipHash -ManifestSha256 $trustedManifestHash `
  -AssetArchive .\supportiq-cloudflare-corpus-index.zip -AssetArchiveSha256 $trustedAssetZipHash `
  -AssetsDirectory .\model-root -Destination .\SupportIQ-local -ComputeDevice cpu
.\SupportIQ-local\start.ps1
```

Open `http://127.0.0.1:8000/en` or `http://127.0.0.1:8000/ar` once readiness succeeds. Stop the service with Ctrl+C and wait for shutdown before selecting a different device or switching installations. Leave the previous verified Stage 5.5 package and its workspace intact for rollback.

If the workstation permits interactive PowerShell commands but has script-file execution disabled, verify the setup script SHA-256 against the same trusted receipt, then invoke the verified contents in the current shell. Use the installed Python command below to start the application. Follow any organization policy governing script execution.

```powershell
$setupPath = (Resolve-Path .\setup-supportiq.ps1).Path
if ((Get-FileHash -LiteralPath $setupPath -Algorithm SHA256).Hash -ne $trustedInstallerHash) {
    throw 'Setup script SHA-256 differs from the trusted receipt.'
}
$setup = [scriptblock]::Create((Get-Content -LiteralPath $setupPath -Raw))
& $setup -Archive .\supportiq-windows.zip `
  -ArchiveSha256 $trustedZipHash -ManifestSha256 $trustedManifestHash `
  -AssetArchive .\supportiq-cloudflare-corpus-index.zip -AssetArchiveSha256 $trustedAssetZipHash `
  -AssetsDirectory .\model-root -Destination .\SupportIQ-local -ComputeDevice cpu

$installRoot = (Resolve-Path .\SupportIQ-local).Path
Push-Location (Join-Path $installRoot 'workspace')
try {
    & (Join-Path $installRoot 'environment\Scripts\python.exe') -I -B -m supportiq.evidence_api --frontend frontend/dist --compute-device cpu
} finally { Pop-Location }
```

| Setup mode | Installation and startup behavior |
| --- | --- |
| `cpu` | Install the official CPU-only PyTorch wheel and use CPU. `start.ps1 -ComputeDevice auto` also works in that environment and selects CPU. |
| `auto` | Set up the CPU-only build if the NVIDIA tooling reports no GPU. Otherwise install the CUDA-capable build. At startup NVIDIA CUDA requires a successful FP16 CUDA probe. Auto uses CPU when this fails. |
| `cuda` | Install the CUDA-capable runtime and require NVIDIA CUDA. An incompatible driver, build or device gives an actionable startup error. |

Changing `start.ps1 -ComputeDevice` requires a restart. To move from the CPU-only installation to CUDA, use a second installation directory with `-ComputeDevice cuda` at setup. The API reports the effective device at `/health/ready`. The browser displays the effective device in either language. CPU encodes queries in FP32 against the original pinned FP16-built index. Small ranking differences are possible. The setup never changes the weights, corpus, index, evidence restrictions or 3,000 estimated-token profile.

## Obtain only the model for the separate asset ZIP

Run the asset downloader from a trusted checkout at the documented source revision. Use the checkout as `-AssetsDirectory`. Alternatively, obtain the four files from the [pinned Qwen revision](https://huggingface.co/Qwen/Qwen3-Embedding-0.6B/tree/97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3) and put them under `data/processed/retrieval/models/qwen3-0.6b/97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3` within `model-root`. The exact file allowlist and hashes are in the application’s `config/retrieval/dense-models.json`.

```powershell
uv sync --locked --python 3.12.12 --extra dense-cpu
$env:HF_HUB_DISABLE_IMPLICIT_TOKEN = '1'
$env:HF_HUB_DISABLE_TELEMETRY = '1'
uv run --locked --no-sync python -B -m supportiq.data.dense_assets qwen3-0.6b
```

Use a private local workspace with no untrusted writers. At startup the application authenticates the persisted index, binds the model specification to that index, and verifies the exact Qwen inference files before the tokenizer or model loads. Model loading uses local files with remote code disabled. Arbitrary model IDs, custom configurations, checkpoints, adapters, and generation code are outside the supported workflow. Retained library versions carry documented residual vulnerabilities. If verification fails, obtain a fresh verified copy. The runtime creates its own local lock.

## Reproduce the asset directory

Use a fresh checkout of the public source at the package's documented revision for acquisition and preparation. For a working-tree review build, use its stated base for the asset commands. The pinned acquisition, processing, and dense-index inputs are unchanged. Use the existing locked CUDA `dense` environment for index construction, including when provisioning a separate CPU reviewer installation. Initial downloads are from public upstream sources. Do not copy a live operational directory or a model cache from another account.

```powershell
uv sync --locked --python 3.12.12 --extra dense
$env:HF_HUB_DISABLE_IMPLICIT_TOKEN = '1'
$env:HF_HUB_DISABLE_TELEMETRY = '1'
uv run --locked --no-sync python -B -m supportiq.data.acquire --selection data/manifests/cloudflare-expanded.selection.json
uv run --locked --no-sync python -B -m supportiq.data.dense_assets qwen3-0.6b
uv run --locked --offline --no-sync python -B -m supportiq.data.release --config config/release/cloudflare-expanded.json build
```

Use the reported release ID with `verify` and `activate` as described in the pinned source's [corpus release procedure](https://github.com/osamasawalha01/SupportIQ/blob/c6f2770e45af799dfc99099b982ca359052da2e6/docs/STAGE_1_7_4_RELEASES.md). It must be `cf-1c3060114ded4dc19eb6b2240709aaaabf5e3796b3094a4b8064d084284b9249`. Then build and verify the CUDA index from the source directory:

```powershell
uv run --locked --offline --no-sync python -B -m supportiq.data.dense_baseline build qwen3-0.6b --device cuda --output data/processed/qwen3-index-build.json
```

For a matching fresh checkout, omit `-AssetArchive` and `-AssetArchiveSha256` and use the checkout as `-AssetsDirectory`. Setup verifies the exact pinned storage bytes, and runtime verifies the index fingerprint and vector checksum. Different builds can produce different FP16 vector bytes or SQLite bytes. If the rebuilt index differs, obtain the compatible verified assets from the release owner. A CPU-only reviewer can use the walkthrough while compatible assets are unavailable.

The source README lives at the [pinned repository revision](https://github.com/osamasawalha01/SupportIQ/tree/c6f2770e45af799dfc99099b982ca359052da2e6). SupportIQ's code is MIT. See the packaged [third-party notices](THIRD_PARTY_NOTICES.md) and [frontend licenses](FRONTEND_LICENSES.txt) for upstream terms. Cloudflare and its contributors retain attribution and the applicable CC BY 4.0 or MIT terms. SupportIQ selects, normalizes, expands and chunks source text.
