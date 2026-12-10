# Phase 6.4 deferred live DNS and TLS acceptance

The owner deferred live acceptance on 2026-12-10 because an independently verified, isolated default-deny network is unavailable. The previously approved scope and frozen procedure are preserved for a future owner decision. Keep diagnostics disabled by default and the trial catalog inactive. [Disconnected evidence](STAGE_6_4_NATIVE_ACCEPTANCE.md) · [Security obligations](SECURITY.md#stage-6-integration-obligations)

## Previously approved scope

| Item | Scope for this trial |
| --- | --- |
| Owner catalog | One target ID `cloudflare-resolver-test` for the absolute public name `one.one.one.one.`. Enable only `dns_lookup` and `tls_check`. Configure an empty alias list. |
| Resolver | `1.1.1.1:53`, initially UDP. Permit TCP to that same numeric address and port only for the existing matching truncated-reply path. The trial permits no second or IPv6 resolver. |
| DNS answer envelope | Require the exact expected A set `{1.0.0.1, 1.1.1.1}` and AAAA set `{2606:4700:4700::1001, 2606:4700:4700::1111}` before proceeding to TLS. The service documents these addresses. The trial still needs to verify the hostname's live record sets. |
| TLS peer | `1.0.0.1:443` over TCP. This is the deterministic numeric winner when both expected sets pass. Use `one.one.one.one` as SNI and as the DNS SAN verification name. Perform one handshake and record the negotiated TLS version and certificate expiry. |
| Volume | At most three serial owner requests in order, starting with DNS A and DNS AAAA and finishing with TLS. The TLS request performs fresh A and AAAA lookups. Permit at most four UDP DNS exchanges and one TCP fallback exchange per matching truncated reply, for a maximum of eight DNS exchanges and one TLS connection attempt. Each attempted owner request counts toward the cap, including a failure. |

Cloudflare publishes the unfiltered resolver addresses and serves HTTPS on the selected name. The trial exercises only DNS resolution and a TLS handshake. Plain DNS requests disclose that single public test name to the selected resolver and network path. [Cloudflare public resolver addresses](https://developers.cloudflare.com/1.1.1.1/ip-addresses/) · [Cloudflare public endpoint](https://one.one.one.one/dns/) · [Cloudflare port 443 documentation](https://developers.cloudflare.com/1.1.1.1/encryption/dns-over-https/)

The catalog authorizes the hostname. The current application validates public IPs and selects a numeric address, and the TLS operation resolves again. Before enabling the trial catalog, require an owner-controlled test route with an independent default-deny egress policy that permits only the resolver and TLS peer tuples above, including denial of routes to private networks. Use one approved interface and exclude other routes, proxies, and VPNs. The route restriction must cover fresh DNS answers between the initial checks and TLS. If the operator cannot provide and confirm this boundary, keep live acceptance pending. Obtain separate approval for any firewall or route change. [DNS and TLS adapter contracts](STAGE_6_2_DIAGNOSTIC_ADAPTERS.md)

## Preparation and route status

The preparation check found two active non-loopback interfaces, Ethernet and Wi-Fi. Windows denied the read-only active firewall profile and route queries in the preparation session. There is no verified restricted test route. The ignored trial catalog passed strict schema and disabled-authorization checks for all three planned requests. Deterministic selection with synthetic copies of the expected address sets returned `1.0.0.1`. The live run stopped before launching any process, collector, or diagnostic request. [Preparation receipt and identities](VERIFICATION_INDEX.md#phase-64-live-preparation)

An operator can repeat the following read-only checks from the repository root. The interface and firewall profile summaries are starting points. Before doing the synchronized resource preflight, record the effective allowlist, default-deny policy, interface, and how other routes, proxies, VPNs and private destinations are excluded. An upstream restriction can be verified in the operator-controlled network policy. Keep private interface addresses and unrelated rules local. If the restriction cannot be demonstrated, stop here.

```powershell
.\.venv\Scripts\python.exe -I -B data\processed\phase64-fixture\live-preparation\check_catalog.py
Get-NetAdapter | Where-Object { $_.Status -eq 'Up' } | Select-Object Name, InterfaceIndex
Get-NetRoute -PolicyStore ActiveStore | Where-Object { $_.DestinationPrefix -in '0.0.0.0/0', '::/0' } | Select-Object AddressFamily, InterfaceIndex, RouteMetric
Get-NetFirewallProfile -PolicyStore ActiveStore | Select-Object Name, Enabled, DefaultOutboundAction
```

The owner reported that all three `PersistentStore` profiles had `NotConfigured` for `DefaultOutboundAction`, `DefaultInboundAction`, and `AllowInboundRules`. The temporary host firewall procedure would have required full policy snapshot restoration. The owner declined that path. The ignored firewall runbook and simulated verification remain historical preparation evidence. No Windows firewall changes were applied. [Preparation record](VERIFICATION_INDEX.md#phase-64-live-preparation)

An existing owner-controlled router with an isolated Wi-Fi network could supply the required forwarding boundary. It would need to block all forwarding except the three specified transport tuples, deny private-network and peer access, and prevent alternate or IPv6 egress. Router filtering can prove a forwarding restriction. Windows ETW and Packet Monitor would still need to attribute diagnostic traffic and verify the interface evidence. No eligible network was established. Reopen only after owner approval and independent verification of the exact route. Keep Wi-Fi as the only active non-loopback interface under the preserved scope. [Security boundaries](SECURITY.md#stage-6-integration-obligations)

After that approval and route verification, run the synchronized resource check immediately before the trial. Include a `--volume` argument for each volume that holds the checkout or trace outputs. A pass is time-limited. The launch sequence also requires runtime guard sampling and fresh observer controls in the live capture.

```powershell
.\.venv\Scripts\python.exe -I -B scripts\stage43_memory_guard.py --volume C:
```

## Preserved sequence and acceptance gates

1. **Preflight.** Bind the run to the approved source commit, locked environment, catalog digest, authorized interface, and collector versions. Establish the diagnostics-disabled gateway working-set baseline using matched settings. Run the existing synchronized safeguards. Require five startup samples with at least **4.7 GiB** available RAM, a **2 GiB** runtime RAM floor, at least **2 GiB** commit headroom, commit below **90%**, and passing paging and telemetry freshness checks. Keep the gateway loopback-bound, leave generation disabled, and keep the normal evidence runtime outside the trial. Only the approved collectors may be elevated.
2. **Observers.** Start the targeted ETW session with explicit bounded sequential mode and the kernel network and process providers. Use the same **20-second, 16 MiB** ETW bounds and confirm the four IPv4 and IPv6 TCP and UDP loopback controls under this capture. Use Packet Monitor on the approved interface as an independent wire check, with a bounded **20-second, 16 MiB** window and enough captured bytes to validate DNS query and truncation fields and TLS SNI. Keep raw material local. Require a finalized trace, zero reported losses, no truncation or rollover, all four loopback controls, and complete worker lifetimes. Align ETW payload PID plus lifetime with packet flow tuples and UTC timestamps. An unexpected or ambiguous flow stops the trial. [Targeted observer validation](STAGE_6_4_NATIVE_ACCEPTANCE.md#targeted-loopback-observer-validation)
3. **DNS.** Submit one A and one AAAA request through the authenticated owner gateway. Expect `observed` with the exact sets above, canonical records and valid TTLs. On the wire require the absolute query name, numeric resolver, port, and matching replies. The DNS-only calls may initiate no TLS connections. An incomplete, inconsistent, different, or unexpected response blocks the TLS step. Do not add a resolver or retry an owner request.
4. **TLS.** If both DNS calls pass, submit one TLS request under the same catalog. Verify both fresh family outcomes and the single TCP peer `1.0.0.1:443`. Require the authorized SNI and a successful platform-trusted DNS SAN verification, TLS 1.2 or 1.3, and a typed observation with expiry. Confirm the application reports the verified observation. Use the packet trace for peer and handshake evidence. Certificate interpretation remains with the verifier, without key logging or an insecure retry. Do not send HTTP or test port 853.
5. **Measure and stop.** For every request require the original **five-second** bound to a validated response ready for publication, a complete serialized result within **32 KiB**, and incremental peak gateway-plus-diagnostic working set within **192 MiB** above the baseline. Record collector memory separately, individual request times, counts, and all failures. Stop on the first gate failure, request-cap breach, unexpected egress, ambiguous attribution, or unconfirmed cleanup. Treat missing required evidence as inconclusive. The sample is for this Windows profile and route. It does not establish live IPv6 resolver or TLS transport, other targets, or general production behavior.

## Cleanup and evidence

Stop admitting diagnostics and revoke the temporary catalog and owner session. Wait for each bounded worker and bridge cleanup to empty its Windows job and close pipes before freeing capacity. Stop both owned collectors, confirm their sessions are absent, and confirm the old gateway and all child processes and temporary IPC are gone. Keep diagnostics disabled if teardown is unconfirmed. Once teardown is verified, remove the trial configuration, restore only the separately authorized trial networking changes, and return to the default diagnostics-disabled profile.

Retain a sanitized receipt with source, catalog and ETL hashes, UTC process correlation, per-request outcomes, result byte counts, timing and resource samples, stop statuses, and the exact configured egress scope. Keep the trace and local instance data in ignored storage. Live activation outside this trial and any expanded scope require separate owner approval.
