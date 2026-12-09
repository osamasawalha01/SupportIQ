# Stage 5.3 React owner dashboard

The CPU-only owner listener serves the React build and a narrow browser gateway. The existing dashboard API on IPv4 loopback verifies owner credentials, receipts, owner binding and PostgreSQL reads. It also makes operational disclosure decisions through the SQLite release guard. The evidence listener can opt into the same gateway when it has a trusted localhost TLS certificate. Streamlit remains available for the owner dashboard and evidence workflow.

## Local operation

Build the frontend using the [frontend runbook](STAGE_5_1_FRONTEND.md). Start the existing dashboard API using the [owner dashboard runbook](STAGE_4_5_PHASE_2.md). Use a locally trusted certificate for `localhost` and keep its private key in owner-only storage outside Git. Start the CPU-only React listener from the repository root:

```powershell
uv run --locked --offline --no-sync python -m supportiq.owner_web --frontend frontend/dist --cert $LocalCertificate --key $LocalPrivateKey
```

Open `https://localhost:8443/en/dashboard` or `https://localhost:8443/ar/dashboard`. For combined evidence and owner access, add `--owner-cert $LocalCertificate --owner-key $LocalPrivateKey` to the [React evidence listener command](STAGE_5_2_EVIDENCE_WEB.md) and use `https://localhost:8000`. The separate owner listener runs without loading the corpus index or encoder. The Streamlit fallback uses the dashboard API and existing feedback transport directly.

## Security and disclosure

- The gateway accepts only its configured HTTPS origin. It uses an opaque `__Host-` session cookie, a bounded in-memory mapping, and server-side idle, absolute and revocation checks. Login uses exact origin and browser request metadata. Logout and operational disclosure also require the session's CSRF token.
- A passive session probe keeps the original idle deadline in both the browser gateway and the upstream owner-session store. Explicit operational refresh is authorized before accessing the release guard. When the gateway is busy, requests fail closed while the current upstream call retains its slot.
- All four pages render trusted dashboard projections. The browser discards delayed responses after replacement or sign-out. Protected data stays out of durable browser storage. The UI hides the protected subtree on navigation or tab concealment and revalidates before restoring it. Cross-tab notices carry only a session-change signal.
- The closed-week cohort, suppression thresholds, revocation of disclosure after membership changes, and recovery procedures come from the existing privacy release guard. Use a disposable cluster for verification and the existing trusted-operator procedure for recovery. [Privacy release guard](STAGE_4_5_PHASE_2.md#release-guard-and-recovery)

## Verification

The owner accepted the functional, security, and performance results on December 9, 2026. The CPU suite passed **874 tests** with **14 optional skips**. Pure branch coverage passed all three 85% gates at **85.4566% aggregate**, **95.3668% enrolled**, and **99.2188% schemas**. Frontend lint, strict TypeScript, build, seven Vitest tests, and contract regeneration passed. The existing support and navigation browser checks passed. Three focused owner browser tests passed on the final build. The shutdown correction affects the listener entry point. The targeted CLI test checks the exact TLS, keep-alive, and shutdown arguments, and the verified-TLS smoke exercised the corrected settings.

Gateway tests covered the secure cookie attributes, origin and CSRF rejection, invalid credentials, idle and absolute expiry, restart invalidation, revocation during an in-flight read, no-store responses, and passive validation upstream. Browser fixtures covered the four pages, Arabic reflow, keyboard focus, disclosure withdrawal, navigation, cross-tab sign-out, and a delayed receipt that arrived after expiry. Set `SUPPORTIQ_PHASE53_FIXTURES` to an ignored output directory before running `npm.cmd exec -- playwright test tests/owner.spec.ts` to save the fixture screenshots. Hosted Phase 5.3 CI and manual bilingual screen-reader verification are pending.

### Native dashboard trial

On Windows Edge, the authenticated browser used the existing CPU dashboard API, a disposable PostgreSQL cluster, and the SQLite release guard over the trusted localhost gateway. The closed synthetic cohort first disclosed **3/7**. After one member was deleted, the guard returned `suppressed` and React removed the fraction. Browser sign-out cleared protected content.

| Measure | Result |
| --- | --- |
| Warm page transitions | 30 serial transitions across four pages and two languages |
| Action-to-render p95 | 149.8 ms |
| Response-to-render p95 | 28.7 ms |
| Warm static-shell baseline | 65.25 MiB sampled process working set |
| Dashboard API and gateway | 174.91 MiB peak, **109.66 MiB incremental** over the shell baseline |
| Edge process tree | 631.02 MiB peak, measured separately |
| System headroom | 5.466 GiB minimum available RAM |

The browser used the approved disposable current-user certificate trust entry and normal TLS verification. The trust entry was removed after the run. The application memory measurement excludes Edge and PostgreSQL. Their memory contributed to the host guard. Earlier backend latency and 10,000-observation load receipts were reused.

The 4.7 GiB preflight blocked two earlier owner launches. The successful native runs used the same preflight and 2 GiB runtime floor. Closeout verified the absence of the temporary trust entry and test private keys, and confirmed the disposable clusters were stopped. Trial logs, screenshots, and coverage data are ignored. Streamlit compatibility is supported by the existing fallback tests and native receipts. The React trial exercised the same upstream dashboard API.

The initial browser trial closed its listener after the harness reached its shutdown timeout. The owner listener now uses a two-second keep-alive and a five-second graceful shutdown deadline. A separate guarded smoke with certificate verification confirmed a protected endpoint rejected an unauthenticated read and the owner process exited with code 0. The performance trial was retained.

### Live React feedback trial

The disposable PostgreSQL trial used live retrieval with the promoted 3,000-token profile. React received **13 excerpts** and a feedback grant on the successful trial's first search. The harness replaced the first successful feedback acknowledgment with an unavailable response after the database write. React retried the identical payload and displayed success after acknowledgment. The database contained exactly **one** feedback row with the selected citation, expected release, and profile digest.

The first trial stopped at the browser's combined evidence-and-grant check. Its API log recorded service lifecycle events, and PostgreSQL recorded startup and shutdown. These receipts leave the cause unresolved. The bounded retry recorded 13 excerpts and a grant on its first search, followed by two acknowledgments for the identical payload. Minimum available RAM on that run was **3.732 GiB**. The evidence API process tree peaked at **2,073.14 MiB** and the separately measured Edge process tree at **575.83 MiB**. The evidence listener and disposable database shut down. This was a functional smoke. The accepted Stage 4 backend performance receipts remain the reference for sustained comparison.
