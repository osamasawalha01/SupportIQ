# Stage 5.1 · React frontend foundation

The React shell provides an English and Arabic route structure for Evidence Search, Overview, Retrieval Quality, Knowledge Review, and Corpus & Experiments. Language switching preserves the current page and updates the document language and direction. The shell uses system fonts, logical layout, isolated Latin brand text, keyboard navigation, and a skip link. Evidence search and authenticated dashboard access continue through the existing Streamlit applications. The React shell issues no support or owner API requests during this phase.

## Toolchain and dependency decisions

| Role | Pinned versions | License and compatibility |
| --- | --- | --- |
| Build runtime | Node.js **26.14.0 LTS**, bundled npm **11.21.3** | Permissive Node.js license with bundled component notices. The node and npm versions are enforced by the package engines. [Node.js release](https://nodejs.org/en/blog/release/v26.14.0) |
| Browser runtime | React and React DOM **19.3.1**, React Router **8.5.3** | MIT. Router requires React 19.2.7 or newer and Node 22.22 or newer. Declarative routing and local component state keep the runtime dependency set small. [React](https://github.com/react/react/releases/tag/v19.3.1) · [Router compatibility](https://reactrouter.com/upgrading/v7) |
| Build and styling | Vite **8.4.2**, Vite React plugin **6.3.1**, Tailwind and its Vite plugin **4.3.5** | MIT. Both plugins declare a Vite 8 peer range. The build produces local static assets. [Vite maintenance policy](https://vite.dev/releases) · [React plugin](https://github.com/vitejs/vite-plugin-react/releases/tag/plugin-react@6.3.1) · [Tailwind release](https://github.com/tailwindlabs/tailwindcss/releases/tag/v4.3.5) |
| Types and lint | TypeScript **6.0.3**, ESLint **10.16.0**, typescript-eslint **8.75.0** | Apache-2.0 for TypeScript and MIT for the lint tooling. The published lint support range ends below TypeScript 6.1, so the toolchain stays on 6.0.3. React, React DOM, and Node type packages are also pinned. [TypeScript](https://github.com/microsoft/TypeScript/releases/tag/v6.0.3) · [Lint compatibility](https://typescript-eslint.io/users/dependency-versions/) |
| Contract generation | Hey API **0.99.0** | MIT, build-only. It accepts TypeScript 6 and generates types from the local snapshots. The project keeps same-major overrides for `cross-spawn` **7.1.1** and `js-yaml` **4.3.2** because the generator's transitive pins crossed advisory ranges. Revisit the overrides when upstream adopts patched pins. [Hey API release](https://github.com/hey-api/hey-api/releases/tag/@hey-api%2Fopenapi-ts@0.99.0) · [cross-spawn advisory](https://github.com/advisories/GHSA-w3gc-668g-rf8f) · [js-yaml advisory](https://github.com/advisories/GHSA-2883-xcg3-v3hh) |
| Testing | Vitest **5.1.2**, Playwright **1.65.2** | MIT and Apache-2.0, respectively. Vitest checks routes and contracts. Playwright checks real browser behavior against the built shell. [Vitest metadata](https://github.com/vitest-dev/vitest/blob/v5.1.2/packages/vitest/package.json) · [Playwright](https://github.com/microsoft/playwright/releases/tag/v1.65.2) |

These are stable releases checked against upstream documentation and official registry metadata on December 8, 2026. The npm lock records integrity hashes. The Python lockfile and all Python runtime dependencies are unchanged.

## Install and verify on Windows

Use Python 3.12.12, uv 0.12.7, and the Node version in [`frontend/.node-version`](../frontend/.node-version) on `PATH`. The portable Windows x64 ZIP used for verification was `node-v26.14.0-win-x64.zip`, **41,097,160 bytes**, with SHA-256 `3a86e25cddbf8d669289f91130c59ba6b0d4a0f4726a5a1d85f26ea50806920c`. Compare the archive against the upstream release checksums before using it. [Node.js release](https://nodejs.org/en/blog/release/v26.14.0)

From the repository root:

```powershell
uv sync --locked --python 3.12.12 --group dev --extra api
Set-Location frontend
node --version
npm.cmd --version
npm.cmd ci --ignore-scripts --no-audit --no-fund
npm.cmd run contracts
npm.cmd run lint
npm.cmd run typecheck
npm.cmd test
npm.cmd run build
$env:SUPPORTIQ_PLAYWRIGHT_CHANNEL = 'msedge'
npm.cmd run test:browser
```

`npm ci` uses the committed lock and skips package lifecycle scripts. Dependency and browser provisioning can require internet access. The Windows browser check can reuse installed Edge. The Ubuntu CI job provisions Chromium for the smoke checks. `npm.cmd run preview` serves the static build at the loopback address `http://127.0.0.1:4173` for local inspection. No evidence service, database, encoder, or generator is needed for this preview.

The [exporter](../scripts/export_browser_contracts.py) takes an explicit path allowlist from the existing FastAPI route definitions without entering either application lifespan. The existing `dev` group supplies PyYAML for the dashboard's import chain. The dashboard snapshot contains read contracts only. Local OpenAPI JSON is generated into ignored `.contracts/`, and the generated TypeScript under `src/api/generated/` is checked in for review. CI regenerates it and fails on drift. Schema generation exposes no HTTP endpoint and uses neither owner credentials nor private data. [Frontend CI](../.github/workflows/ci.yml)

## Verification and resource measurements

| Check | Result |
| --- | --- |
| Windows locked frontend install | 197 packages installed in 19 seconds. The final registry audit reported zero vulnerabilities. The lock includes native build bindings for Windows and Linux x64. |
| OpenAPI and TypeScript reproduction | Both snapshots and both generated modules reproduced byte for byte on repeated runs. A fresh CPU Python environment with the same locked extras as the frontend CI job reproduced both snapshots. |
| Frontend tests | ESLint, strict TypeScript, 4 Vitest tests and 2 Playwright tests passed. Edge exercised keyboard access, direct routing, language switching, Arabic reflow at 320 px, and absence of API or external asset traffic. The browser fixture starts and closes its own Vite preview on an ephemeral loopback port. |
| Windows production build | 2.355 s wall time including the npm wrapper. Sampled peak aggregate working set for the portable Node processes was 202.11 MiB. `node_modules` used 134.83 MiB of file contents and the static output totaled 270,613 bytes. These are tooling measurements from one build. |
| Python CPU regression | 865 passed and 14 optional cases skipped in 171.17 s. Skips covered five Qdrant and nine native PostgreSQL cases. Pure branch coverage passed at 2,175/2,548 aggregate (85.3611%), 491/514 enrolled (95.5253%), and 127/128 schemas (99.2188%). |
| Retrieval receipt | The existing 240-formulation receipt matches the promoted profile and release. It records 99/120 complete-evidence and 30/48 multi-document outcomes. The profile and receipt were checked offline. [Evaluation record](../reports/evaluation/stage-4-2/retrieval-receipt.json) |

Hosted Ubuntu execution awaits the first Stage 5.1 CI run. Live evidence and feedback, browser owner sessions, operational dashboard views, and manual bilingual screen-reader verification belong to later phases. The existing Stage 4 performance receipts remain the runtime reference. Generated answers remain disabled.
