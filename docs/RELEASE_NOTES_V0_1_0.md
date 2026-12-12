# SupportIQ v0.1.0 — Evidence-first portfolio preview

SupportIQ is a bilingual, local-first workspace for finding technical support evidence in official Cloudflare documentation. This first portfolio preview targets a trusted Windows workstation. Start with the [no-install walkthrough](https://github.com/osamasawalha01/SupportIQ/blob/cd06d67aa3ed36be5e1a9be86920cb08ee70c3e1/docs/PORTFOLIO_WALKTHROUGH.md) or read the [engineering case study](https://github.com/osamasawalha01/SupportIQ/blob/cd06d67aa3ed36be5e1a9be86920cb08ee70c3e1/docs/ENGINEERING_CASE_STUDY.md).

## Verified capabilities

- Search in English or Arabic and inspect ranked excerpts with attribution, canonical links, and pinned source ranges. The React interface supports Arabic RTL. Streamlit is a source-run fallback.
- Select CPU, compatible NVIDIA CUDA, or Auto at startup. Changing devices requires a restart. The interface reports the effective device.
- Use an optional local PostgreSQL workflow for structured feedback, deterministic review buckets, and human knowledge-gap review. The owner dashboard separates historical metrics from privacy-guarded operational aggregates. The default Windows setup launches evidence search. Optional owner and persistence workflows have separate runbooks.
- Search 152 articles and 1,243 chunks using BM25 and Qwen3-Embedding-0.6B with a depth-20 reciprocal rank fusion and a 3,000-estimated-token whole-chunk pack. No experimental retrieval variant was promoted.

## What was measured

| Measurement | Result |
| --- | --- |
| Fixed-ranking development replay | **99/120 (82.5%)** overall, **69/72 (95.8%)** straightforward, and **30/48 (62.5%)** multi-document complete evidence coverage |
| Native Windows retrieval | **200.299 ms CPU** and **126.768 ms CUDA** serial p95 on the accepted laptop, with 12 requests per device and identical packed rankings for all 12 pairs |
| Accepted capacity | **One active search**, with explicit busy responses during overlap |

The replay covered 240 paired formulations across four language variants. The coverage figures score eligible required evidence on the 120 answerable formulations. Independent benchmark validation is pending and sealed held-out evaluation is deferred. [Development receipt](https://github.com/osamasawalha01/SupportIQ/blob/cd06d67aa3ed36be5e1a9be86920cb08ee70c3e1/reports/evaluation/stage-4-2/retrieval-receipt.json) · [Device acceptance](https://github.com/osamasawalha01/SupportIQ/blob/cd06d67aa3ed36be5e1a9be86920cb08ee70c3e1/docs/STAGE_7_2_ACCEPTANCE_GATES.md)

## Install on Windows x64

Use a normal user PowerShell session, uv **0.12.7**, and Python **3.12.12**. The prebuilt React frontend requires no Node.js installation. The trial laptop had **16 GiB RAM** and an **RTX 3060 Laptop GPU with 6 GiB VRAM**. CPU setup requires no NVIDIA tooling. Guarded acceptance used at least **4.7 GiB** available RAM before startup and **2 GiB** throughout operation. Allow space for the roughly **1.2 GB** model, its staged copy, the locked environment and dependency cache. Keep loopback port **8000** free.

**Installation evidence.** The standalone Windows CPU installation was verified offline in a fresh destination using a prewarmed uv cache and the pinned local model files. English and Arabic retrieval and clean shutdown passed. The connected steps below explain how to provision Python and dependencies from public sources on a fresh workstation. That uncached public provisioning path remains independently unverified. [Standalone verification](https://github.com/osamasawalha01/SupportIQ/blob/cd06d67aa3ed36be5e1a9be86920cb08ee70c3e1/docs/STAGE_7_2_PORTFOLIO_PACKAGE.md#final-phase-72-candidate)

1. Download the four named release assets: the Windows application ZIP, the corpus/index ZIP, `setup-supportiq.ps1`, and the checksum receipt. Obtain the expected receipt digest or the expected archive, manifest, and installer digests independently from the owner or through the independently authenticated source provenance. Verify the downloaded hashes before running the installer.
2. Install pinned uv from [Astral's uv release](https://github.com/astral-sh/uv/releases/tag/0.12.7). While connected, let uv provision Python 3.12.12 and the locked packages from public sources. The ZIPs contain neither Python nor dependency wheels. A fresh connected setup builds its own local environment and cache.
3. Obtain only `config.json`, `model.safetensors`, `tokenizer.json`, and `tokenizer_config.json` from the [pinned official Qwen snapshot](https://huggingface.co/Qwen/Qwen3-Embedding-0.6B/tree/97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3). Put them in `model-root/data/processed/retrieval/models/qwen3-0.6b/97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3/` under your own download folder. No private cache, development checkout, or inference API key is required.
4. Run the verified setup with the exact ZIP names shown below. After setup, search runs locally and can run disconnected. A completely disconnected **first install** requires the matching Python and locked package cache to be provisioned in advance. [Windows quickstart and execution-policy alternatives](https://github.com/osamasawalha01/SupportIQ/blob/cd06d67aa3ed36be5e1a9be86920cb08ee70c3e1/QUICKSTART.md#prepare-the-inputs)

From the download folder, set `$trustedReceiptSha256` to the independently authenticated receipt SHA-256 before using this block.

```powershell
$receiptPath = '.\supportiq-v0.1.0-checksums.json'
if ((Get-FileHash -LiteralPath $receiptPath -Algorithm SHA256).Hash -ne $trustedReceiptSha256) {
    throw 'Checksum receipt verification failed.'
}
$release = Get-Content -LiteralPath $receiptPath -Raw | ConvertFrom-Json
$setupPath = '.\setup-supportiq.ps1'
if ((Get-FileHash -LiteralPath $setupPath -Algorithm SHA256).Hash -ne $release.installer.sha256) {
    throw 'Installer verification failed.'
}
& $setupPath -Archive .\supportiq-phase72-windows-rc-final.zip `
  -ArchiveSha256 $release.application.sha256 -ManifestSha256 $release.application.manifest_sha256 `
  -AssetArchive .\supportiq-cloudflare-corpus-index.zip -AssetArchiveSha256 $release.corpus_index.sha256 `
  -AssetsDirectory .\model-root -Destination .\SupportIQ-local -ComputeDevice cpu
.\SupportIQ-local\start.ps1
```

After readiness, open [English](http://127.0.0.1:8000/en) or [Arabic](http://127.0.0.1:8000/ar). Stop with Ctrl+C. GitHub's automatically generated source downloads are useful for code review. Use the named Windows application ZIP for this installation.

## Limits and security

Generated answers and answer streaming are disabled. Controlled live diagnostic acceptance is deferred and diagnostics remain off by default. Production scalability, multi-user capacity, and arbitrary native-library egress are unverified.

Torch **2.10.0** and Transformers **4.57.6** are retained under scoped residual-risk acceptance. The reviewed advisories were not remediated by retaining those pins. Use a private trusted local workspace, independently authenticated artifacts, and the fixed offline model and index. Arbitrary models, checkpoints, adapters, and remote code loading are unsupported. [Eight advisory dispositions and mitigation boundaries](https://github.com/osamasawalha01/SupportIQ/blob/cd06d67aa3ed36be5e1a9be86920cb08ee70c3e1/docs/STAGE_7_2_ACCEPTANCE_GATES.md#advisory-dispositions)

The tagged source includes newer portfolio documentation. The verified Windows ZIP retains its original build base and earlier bundled walkthrough. [Verified source and archive provenance](https://github.com/osamasawalha01/SupportIQ/blob/cd06d67aa3ed36be5e1a9be86920cb08ee70c3e1/docs/PORTFOLIO_RELEASE_PROVENANCE.md)

SupportIQ's original code is MIT-licensed. Cloudflare and its contributors retain attribution and applicable upstream CC BY 4.0 or MIT terms. The separate asset ZIP includes pinned upstream notices and a transformation notice covering corpus preparation and indexing. Qwen's pinned snapshot is Apache-2.0 and is obtained upstream. [Third-party notices](https://github.com/osamasawalha01/SupportIQ/blob/cd06d67aa3ed36be5e1a9be86920cb08ee70c3e1/THIRD_PARTY_NOTICES.md) · [Corpus and index attribution](https://github.com/osamasawalha01/SupportIQ/blob/cd06d67aa3ed36be5e1a9be86920cb08ee70c3e1/docs/PORTFOLIO_ASSET_ATTRIBUTION.md)
