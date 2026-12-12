# SupportIQ portfolio release provenance

The owner accepted Phase 7.2 at [`2a895fa10689189323d3e9edc9c048ce295e4f9f`](https://github.com/osamasawalha01/SupportIQ/commit/2a895fa10689189323d3e9edc9c048ce295e4f9f). The Phase 7.3 starting checkpoint [`8f8774c78fb0d5d4ab49aa021d12e4a39ddb5858`](https://github.com/osamasawalha01/SupportIQ/commit/8f8774c78fb0d5d4ab49aa021d12e4a39ddb5858) adds the retrieval closeout documentation and aggregate receipt. The accepted ZIPs are unchanged and remain local. This page records their identities for owner review. Distribution, a release tag, and publication require separate approval.

## Archive identities

| Item | Bytes | SHA-256 |
| --- | ---: | --- |
| `supportiq-phase72-windows-rc-final.zip` | 2,638,550 | `0b70822c2b0f70c0fac1a891ffe8309016b01a154b5e69f0e68acb5b7a5bce68` |
| `application-manifest.json` | — | `083e63e072a8d6a56ee65024bb4ccdf400c605f7337c1d9708c7f416ec18f81e` |
| `scripts/setup-supportiq.ps1` | — | `3404b34038a62e035cd00a587b0a5cb089ccd88399335f903433ab01f3dd8396` |
| `supportiq-cloudflare-corpus-index.zip` | 21,617,214 | `979c9176f101e127b4ddcefb4cb382a8d971376db77fc66419654652f9e2fe0e` |
| `assets-manifest.json` | — | `04291e6983ee75c7cded4b9597eaa85d78525f45245167ae0371f315b6d6876c` |

The Phase 7.2 locally recorded `candidate-checksums.json` has SHA-256 `bf5a12655badff51c1086825d3f4ea68b2c7fcc226dfb1128c53a77afc9a418c`. The application archive and receipt are under `data/processed/phase72/final-rc`. The corpus/index archive is under `data/processed/phase72/distribution-review`. The [Stage 5.5 rollback archive](VERIFICATION_INDEX.md#stage-55-final-release) retains its original identity.

## Bind the archive to committed source

The application manifest's `commit` is the **build base** `c6f2770e45af799dfc99099b982ca359052da2e6`, because the archive was built for pre-commit review. Its source fingerprint is `fd83ae91ae3ceabc02fa34c915c28fee3fa1c4e2731bb45832c750ba6dd38455`. The fingerprint hashes the compact, sorted JSON mapping of non-`frontend/dist/` paths to their SHA-256 values, including the generated package README. [Fingerprint and reviewer builder](../src/supportiq/deployment.py)

Phase 7.3 rehashed the original ZIPs, both manifests, all 140 application payloads, all 20 corpus/index payloads, and the installer. Each ZIP's central directory exactly matched its manifest plus the manifest file. The saved second application build was byte-identical. Direct archived-byte comparisons against Git blobs gave the same split at both commits above:

- **136 files** were byte-identical to the committed blobs, with no line-ending normalization.
- **1 file**, the generated package `README.md`, differs by design. It contains package-local entry links and the build base.
- **3 prebuilt frontend files** are distributed outputs. They are authenticated by the application manifest and the prior reproducible frontend build. They have no corresponding tracked blobs.

This verifies the shipped source bytes at the owner-accepted commit and Phase 7.3 checkpoint. It preserves the original build-base label and the previous reproducibility evidence. Phase 7.3 did not rebuild or retag the archive.

## Bind corpus, index, and model

The `assets-manifest.json` bytes match the application payload `config/retrieval/cloudflare-portfolio-assets.json`. The accepted asset verifier also pins that SHA-256. The manifest identifies corpus `cf-1c3060114ded4dc19eb6b2240709aaaabf5e3796b3094a4b8064d084284b9249`, index `eb2ce293aefb1dbcae3fa49938a2556660940983ec27da706efc001f00161011`, and Cloudflare revision `be75601da344ef0b015d0c3b6d31b97b26f684cd`. The separate corpus/index distribution includes applicable licenses, attribution, and transformation notices. [Committed asset manifest](../config/retrieval/cloudflare-portfolio-assets.json) · [Cloudflare notices](PORTFOLIO_ASSET_ATTRIBUTION.md)

The Qwen3-Embedding-0.6B model is provisioned separately from official upstream revision `97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3`. Setup and runtime use its four pinned artifacts and the model specification bound to the index. Neither ZIP contains weights. Startup verifies the persisted bytes before Qdrant opens and checks the pinned model before initialization. [Asset acceptance](STAGE_7_2_ACCEPTANCE_GATES.md#distribution-candidate-verification) · [Model pins](../config/retrieval/dense-models.json)

## Verify distribution before running

1. Obtain the release receipt and expected ZIP, application manifest, and installer hashes independently from the owner through a trusted channel. A checksum supplied only inside an archive cannot authenticate that archive. The checksums identify bytes and do not provide code signing.
2. In PowerShell, use `Get-FileHash -Algorithm SHA256 -LiteralPath <file>` for each ZIP and the installer. Compare against the expected digest before running setup.
3. Follow the [Windows quickstart](../QUICKSTART.md). The verified setup checks the separate application manifest and every payload, then validates the asset ZIP and the application-pinned asset manifest. Use a fresh private installation directory with no untrusted writers.
4. For source review, compare archived payloads with Git blob bytes using `git cat-file blob <commit>:<path>`, retaining the generated README and frontend exceptions above. The owner should distribute the independent receipt with the original archive names and document the base and accepted source commit separately.

The accepted offline setup, guarded bilingual search, citation checks, device indication, and shutdown evidence are recorded separately from these byte checks. [Standalone verification](STAGE_7_2_PORTFOLIO_PACKAGE.md#final-phase-72-candidate)

## Walkthrough image provenance

The four reviewed PNGs are unchanged copies of existing browser captures. The source files live in the ignored local evidence tree. The [walkthrough](PORTFOLIO_WALKTHROUGH.md) labels the fixture responses and the synthetic native cohort. No screenshots were produced during Phase 7.3.

| Portfolio image | Local source relative to `data/processed/` | SHA-256 |
| --- | --- | --- |
| `evidence-en.png` | `phase52-browser/en.png` | `5d4753e75309ccd228f6d429d0bbfe6d1aee67f325f3328d8f4492c03258ebde` |
| `evidence-ar.png` | `phase52-browser/ar.png` | `5f67c470deb2f3d589a5a77e7cd170c6fa2bd3d263c4840885a62164ec1563bb` |
| `dashboard-en.png` | `phase53-verify/owner-4d23a7ab/owner-en.png` | `b0fb11369014adb569c6da68ddafc7a5b604345c1b8e33f047c2c189157d28ff` |
| `dashboard-ar.png` | `phase53-verify/fixtures/owner-fixture-ar.png` | `d38e25834355879c31a34878cb66c08d291c338381d1b0d0b3f2c355250c3d1c` |

## Owner-approved portfolio tag

The owner approved GitHub pre-release tag `v0.1.0` at accepted portfolio commit `cd06d67aa3ed36be5e1a9be86920cb08ee70c3e1`. Comparison of the unchanged archive against that commit matched 135 Git blobs. The archive retains the earlier `docs/PORTFOLIO_WALKTHROUGH.md` in addition to the generated README and three authenticated frontend outputs. The accepted application source `2a895fa` retains the original 136-blob match. The owner reported independent verification of hosted CI #27 at that exact target. Tag creation and distribution await final verification and explicit authorization. [Release preparation and verification](STAGE_7_4_RELEASE_PREPARATION.md)
