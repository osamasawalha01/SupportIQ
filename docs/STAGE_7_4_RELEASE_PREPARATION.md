# Phase 7.4 — Portfolio release preparation

The owner accepted **`v0.1.0`**, titled **SupportIQ v0.1.0 — Evidence-first portfolio preview**, as a GitHub pre-release with the four assets below. The fixed tag target is `cd06d67aa3ed36be5e1a9be86920cb08ee70c3e1`. The owner reported independent verification that hosted CI #27 passed for that commit. The tag matches `pyproject.toml`, and the preview label reflects the supported local workflow and remaining quality and deployment limits. Tagging, asset upload, and publication await final verification and explicit owner authorization. [Semantic Versioning](https://semver.org/) · [Paste-ready release notes](RELEASE_NOTES_V0_1_0.md)

## Exact asset inventory

All sources below are relative to the repository root. Use the original ZIP names so their identities remain traceable. Upload only these four files.

| Upload name | Local source | Bytes | SHA-256 |
| --- | --- | ---: | --- |
| `supportiq-phase72-windows-rc-final.zip` | `data/processed/phase72/final-rc/supportiq-phase72-windows-rc-final.zip` | 2,638,550 | `0b70822c2b0f70c0fac1a891ffe8309016b01a154b5e69f0e68acb5b7a5bce68` |
| `supportiq-cloudflare-corpus-index.zip` | `data/processed/phase72/distribution-review/supportiq-cloudflare-corpus-index.zip` | 21,617,214 | `979c9176f101e127b4ddcefb4cb382a8d971376db77fc66419654652f9e2fe0e` |
| `setup-supportiq.ps1` | `data/processed/phase74/setup-supportiq.ps1` | 4,950 | `3404b34038a62e035cd00a587b0a5cb089ccd88399335f903433ab01f3dd8396` |
| `supportiq-v0.1.0-checksums.json` | [`reports/release/supportiq-v0.1.0-checksums.json`](../reports/release/supportiq-v0.1.0-checksums.json) | 1,979 | `79b7bd2de6c2c6a8f1c2893697516efc97d18246d3f3de5e051d490b0f0a2e3a` |

The standalone installer is an exact copy of the manifest-authenticated member `scripts/setup-supportiq.ps1`. The Windows ZIP includes the application, prebuilt React, lockfile and notices. The separate asset ZIP includes the immutable corpus, persisted index, provenance, licenses and transformation notices. GitHub supplies its own source archives from the tag. The upload inventory excludes weights, Python and package caches, the installed workspace, raw logs, database files other than the verified index, private holdout materials, coverage outputs, and the historical rollback ZIP.

The receipt binds the ZIPs, application and asset manifest hashes, installer, model revision, accepted source, and tag target. For independent trust, send the exact receipt SHA-256 through an authenticated owner channel separate from the download. Reviewers can also compare its archive, installer and manifest values with the independently trusted, commit-pinned Phase 7.3 provenance. A receipt beside the binaries is a convenience copy and does not establish integrity by itself. The hashes identify bytes and do not establish code signing. [Commit-pinned provenance](https://github.com/osamasawalha01/SupportIQ/blob/cd06d67aa3ed36be5e1a9be86920cb08ee70c3e1/docs/PORTFOLIO_RELEASE_PROVENANCE.md#archive-identities)

## Provenance and licensing review

- Rehashed the original ZIPs, both embedded manifests, and all **140 application** and **20 corpus/index** payload members. The saved second application build remains byte-identical. The asset manifest is byte-identical to the app-embedded manifest, and its hash matches the committed verifier pin.
- At `2a895fa10689189323d3e9edc9c048ce295e4f9f`, **136** packaged files match Git blobs exactly. The other files comprise one generated package README and three prebuilt frontend outputs authenticated by the manifest and the earlier reproducible build. At `cd06d67aa3ed36be5e1a9be86920cb08ee70c3e1`, **135** match exactly because the archive retains the earlier walkthrough. The archive's build base remains `c6f2770e45af799dfc99099b982ca359052da2e6`. Use the tagged walkthrough for the current portfolio presentation. [Source comparison and original package evidence](PORTFOLIO_RELEASE_PROVENANCE.md)
- The application ZIP contains the SupportIQ MIT license, third-party notices and frontend license notices. The asset ZIP contains Cloudflare's upstream notices and the transformation and attribution notice. The upstream documentation and other content use CC BY 4.0 and upstream code uses MIT where no exception applies. The notice identifies selection, normalization, partial expansion, enrichment, chunking, and indexing. Local runtime safety restrictions are separate from upstream content licensing. [Pinned Cloudflare notices](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/README.md#license-and-legal-notices) · [CC BY 4.0 terms](https://creativecommons.org/licenses/by/4.0/legalcode) · [Bundled attribution](PORTFOLIO_ASSET_ATTRIBUTION.md)
- Neither ZIP distributes weights. Obtain Qwen3-Embedding-0.6B from the pinned Apache-2.0 source. Generation-only models and experimental reranker artifacts are outside the release inventory. The restricted local evaluation profile and existing dependency pins remain unchanged. [Pinned model snapshot](https://huggingface.co/Qwen/Qwen3-Embedding-0.6B/tree/97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3) · [Eight advisory dispositions](STAGE_7_2_ACCEPTANCE_GATES.md#advisory-dispositions)

The Phase 7.2 offline installation was verified in a fresh private destination using a prewarmed uv cache and the pinned local model. The release notes document the separate path for a reviewer to provision a fresh Python installation and locked packages from public sources without relying on the owner's cache. That uncached public provisioning path remains independently unverified. Phase 7.4 inspected instructions and artifacts without running a new installation. [Astral Python provisioning](https://docs.astral.sh/uv/guides/install-python/#installing-a-specific-version) · [Standalone smoke](STAGE_7_2_PORTFOLIO_PACKAGE.md#final-phase-72-candidate)

## Manual documentation commit

From the repository root, confirm that the working tree has exactly these nine intended paths and that there are no unrelated staged changes. The documentation commit leaves the approved tag target at `cd06d67`.

```powershell
git status --short --untracked-files=all
git diff --cached --stat
git add -- docs/ENGINEERING_LOG.md docs/HANDOVER.md docs/PORTFOLIO_RELEASE_PROVENANCE.md docs/PROJECT_STATE.md docs/RELEASE_NOTES_V0_1_0.md docs/ROADMAP.md docs/STAGE_7_4_RELEASE_PREPARATION.md docs/VERIFICATION_INDEX.md reports/release/supportiq-v0.1.0-checksums.json
git diff --cached --name-only
git diff --cached --check
if ($LASTEXITCODE -ne 0) { throw 'Staged whitespace check failed.' }
git commit -m "docs: prepare SupportIQ v0.1.0 portfolio release"
git status --short --untracked-files=all
```

## Manual publication steps after owner approval

1. From the repository root, verify that `origin` is the SupportIQ GitHub repository. Refresh `origin/main` and check that the proposed commit is reachable and its hosted verification is acceptable to the owner. Check that `v0.1.0` is absent locally and on the remote. Verify the four local upload hashes against the inventory above.

   ```powershell
   git remote get-url origin
   git fetch origin main
   if ($LASTEXITCODE -ne 0) { throw 'Could not refresh remote main.' }
   git merge-base --is-ancestor cd06d67aa3ed36be5e1a9be86920cb08ee70c3e1 FETCH_HEAD
   if ($LASTEXITCODE -ne 0) { throw 'The intended release commit is not on remote main.' }
   git tag --list v0.1.0
   git ls-remote --tags origin refs/tags/v0.1.0
   if ($LASTEXITCODE -ne 0) { throw 'Could not verify the remote tag inventory.' }
   ```

   Both tag lookups should print nothing. If a tag exists, stop and resolve the conflict before proceeding.

   ```powershell
   $receiptPath = 'reports/release/supportiq-v0.1.0-checksums.json'
   $receiptPin = '79b7bd2de6c2c6a8f1c2893697516efc97d18246d3f3de5e051d490b0f0a2e3a'
   if ((Get-FileHash -LiteralPath $receiptPath -Algorithm SHA256).Hash -ne $receiptPin) {
       throw 'Release receipt verification failed.'
   }
   $receipt = Get-Content -LiteralPath $receiptPath -Raw | ConvertFrom-Json
   $files = @{
       'data/processed/phase72/final-rc/supportiq-phase72-windows-rc-final.zip' = $receipt.application.sha256
       'data/processed/phase72/distribution-review/supportiq-cloudflare-corpus-index.zip' = $receipt.corpus_index.sha256
       'data/processed/phase74/setup-supportiq.ps1' = $receipt.installer.sha256
   }
   foreach ($path in $files.Keys) {
       $hash = Get-FileHash -LiteralPath $path -Algorithm SHA256 -ErrorAction Stop
       if ($hash.Hash -ne $files[$path]) { throw "Asset verification failed: $path" }
   }
   ```

2. Create an annotated tag at the exact commit. Push only that tag and compare the remote peeled commit with the expected SHA. Complete this step only after tag and push approval.

   ```powershell
   git tag -a v0.1.0 cd06d67aa3ed36be5e1a9be86920cb08ee70c3e1 -m "SupportIQ v0.1.0 portfolio preview"
   if ($LASTEXITCODE -ne 0) { throw 'Tag creation failed.' }
   git push origin refs/tags/v0.1.0
   if ($LASTEXITCODE -ne 0) { throw 'Tag push failed.' }
   git ls-remote --tags origin 'refs/tags/v0.1.0^{}'
   ```

3. On GitHub, open [SupportIQ Releases](https://github.com/osamasawalha01/SupportIQ/releases), select **Draft a new release**, then **Choose a tag** and select the existing `v0.1.0`. Set **Release title** to **SupportIQ v0.1.0 — Evidence-first portfolio preview**. Paste the body from the [release notes](RELEASE_NOTES_V0_1_0.md), starting below its title, and use **Preview** to verify the links and tables.
4. In the asset area, attach exactly the four files from the table. Mark **This is a pre-release** and save the draft. Review the four names, readiness scope, checksums and licensing disclosures, then supply the checksum receipt through the independent trust channel.
5. After approval to publish, select **Publish release**. Open the published page as a reviewer, confirm the existing tag and four named asset downloads, and rehash the downloaded bytes against the independently trusted values. Confirm that GitHub's source archives remain clearly distinguishable from the verified Windows ZIP. Record the release URL, tag and final hashes in continuity documentation. [GitHub release management](https://docs.github.com/en/repositories/releasing-projects-on-github/managing-releases-in-a-repository)

Phase 7.4 stops before these publication actions. The previous verified archives and the Stage 5.5 rollback baseline remain intact.
