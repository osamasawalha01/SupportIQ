# Stage 1.7.4 corpus release management

## Build and verify offline

Run from the repository root with the account that can read the verified raw snapshot. The release builder uses the pinned acquisition and the existing preprocessing, enrichment, and chunking transforms. It writes only its own registry. Raw files and Stage 1.7.3 working exports stay read-only.

```powershell
$config = 'config/release/cloudflare-expanded.json'
$cleanOutput = uv run --locked --offline python -m supportiq.data.release --config $config build
if ($LASTEXITCODE -ne 0) { throw 'Clean candidate build failed.' }
$clean = $cleanOutput | ConvertFrom-Json
uv run --locked --offline python -m supportiq.data.release --config $config verify $clean.release_id
if ($LASTEXITCODE -ne 0) { throw 'Candidate verification failed.' }
$incrementalOutput = uv run --locked --offline python -m supportiq.data.release --config $config build --base $clean.release_id
if ($LASTEXITCODE -ne 0) { throw 'Incremental candidate build failed.' }
$incremental = $incrementalOutput | ConvertFrom-Json
if ($clean.release_id -ne $incremental.release_id) { throw 'Candidate identities differ.' }
$incremental.counts
$incremental.actions
```

`build` without a base runs the three transforms for every primary article. `build --base` verifies the named baseline and reuses prepared, enriched, and chunk rows together only when the article fingerprint matches. A source change rebuilds every article whose dependency tree includes the changed file. Changes to a pinned revision, parser or schema code, taxonomy, or semantic settings conservatively invalidate the corresponding reuse; changed evidence decisions invalidate affected dependency trees. Deleted primaries are retired from all three exports. Full raw snapshot verification still runs before and after assembly. If any article needs rebuilding, the existing parser loads the verified source files once.

`verify` checks the candidate identifier, the exact artifact inventory, sizes and hashes, the pinned selection and licensing notices, JSONL contracts, complete chunk cores, and article-to-chunk consistency. Staging also runs the existing chunk planner validation with the recorded sizing. The release includes the input manifests, versioned configuration, reviewed evidence inputs, and exact upstream notice files. Prepared records identify transformations and carry pinned line mappings and Cloudflare and contributors attribution under CC BY 4.0. The MIT code notice is included for upstream attribution. Media and generated examples remain subject to the exclusions reviewed in Stage 1.7.3. [Processing and rights notes](STAGE_1_7_3_EXPANDED_PROCESSING.md)

Each candidate lives under `data/processed/releases/cloudflare/<release-id>/`. The ID is the SHA-256 of the canonical manifest fields excluding the ID itself. The manifest inventories all other files. Build mode, baseline, and change counts are emitted separately so the same inputs produce the same candidate bytes. The code fingerprints include local module bytes and Python and parser versions. Rebuilding an identical candidate therefore requires matching input bytes and the recorded runtime versions. Generated datasets and local registry state are ignored by Git. [Release configuration](../config/release/cloudflare-expanded.json)

## Expanded candidate for review

The candidate contains 152 prepared and enriched documents, 1,243 chunks, and 886,554 characters covered by contiguous chunk cores. The nine restricted articles and their 116 chunks retain the reviewed evidence requirement. All three datasets match the Stage 1.7.3 records. Seven pilot artifacts retained their checksums. No active pointer was written. [Candidate manifest](../data/manifests/cloudflare-expanded.release.json)

| Build | Added | Modified | Deleted | Unchanged | Action |
| --- | ---: | ---: | ---: | ---: | --- |
| Clean expanded | 152 | 0 | 0 | 0 | Ran all three transforms for 152 articles |
| Incremental expanded | 0 | 0 | 0 | 152 | Reused all 152 articles |
| Changed-snapshot test fixture | 1 | 3 | 1 | 1 | Rebuilt 4, retired 1, reused 1 |

All 16 staged files, including the manifest, matched byte for byte between the two expanded builds. A separate fixture exercises the changed-snapshot case. An edit to a nested shared partial forces both dependent articles to rebuild, a direct edit rebuilds its article, and a removed primary leaves no exported records. The resulting incremental bundle matches an independently built clean bundle. The full expanded per-article reports are in the ignored `data/processed/releases/verification/` directory. [Regression tests](../tests/test_release.py)

The release uses one conservative processing fingerprint for the three transforms. A relevant global configuration or implementation change can rebuild all articles. Partial or evidence changes scoped to individual dependency trees preserve reuse elsewhere. All builds verify the full raw snapshot and replay chunk validation on staged outputs, so reuse saves transformation work alongside these fixed validation costs.

## Automated verification

The full suite passed 409 tests on Python 3.12.12. Across the enrolled schema and data modules, statement coverage was 97.13% and branch coverage was 91.48% (1,085 of 1,186 destinations). The four release modules reached 97.08% statement coverage and 88.46% branch coverage (138 of 156 destinations). Both branch measurements clear the 85% floor. Release fixtures cover corrupted baseline and rollback artifacts, unsafe paths and hard links, reviewer and source changes, rejection of a rehashed chunk with weakened evidence restrictions, installation interruption, pointer replacement failure, conflicting writers, and successful rollback.

```powershell
$runId = [guid]::NewGuid().ToString('N')
$testTemp = Join-Path ([IO.Path]::GetTempPath()) ('supportiq-release-tests-' + $runId)
$coverage = Join-Path ([IO.Path]::GetTempPath()) ('supportiq-release-coverage-' + $runId + '.json')
uv run --locked --offline pytest --basetemp $testTemp --cov=supportiq.schemas --cov=supportiq.data --cov-branch "--cov-report=json:$coverage"
```

In the coverage JSON, divide `covered_branches` by `num_branches` to check the branch gate independently of statement coverage.

## Activation and rollback after review

Use the exact reviewed release ID and the expected current ID. The literal `none` is valid for the first activation. Rollback verifies the previous release before updating the pointer. It can recover from damage to the active bundle if the previous bundle still verifies.

```powershell
uv run --locked --offline python -m supportiq.data.release --config $config activate $approvedId --expected-active $currentId
uv run --locked --offline python -m supportiq.data.release --config $config rollback --expected-active $activeId
```

A candidate is built in a temporary sibling directory, validated, then moved into the registry in one rename. Activation and rollback hold a registry-wide lock. They flush the new pointer to a temporary sibling file before atomically replacing `active.json`. A stale expected ID or an existing lock causes the operation to fail without changing the pointer. A successful rollback retains the formerly active release as its previous ID.

The registry assumes a trusted local directory and a filesystem that supports atomic same-directory replacement. After a process kill, a stale `.writer.lock` can block writers. Confirm that no writer is running and verify the pointer and its referenced bundles before manually removing the stale lock and abandoned temporary files. A process interruption is covered by the protocol and failure tests. Power-loss durability, hostile local writers, remote filesystems, garbage collection, and signed release distribution are outside the local registry contract.
