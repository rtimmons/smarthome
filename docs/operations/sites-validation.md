# Multi-site validation — December 6, 2026

This change prepares the repository for Newark and Lehigh. It does not
commission the cabin Lenovo, deploy configuration, operate devices, or change
either UniFi controller. `SITE` defaults to `newark` even on the cabin LAN.

## Acceptance plan

1. Check default selection and both environment/Just argument forms, including
   an explicit argument that disagrees with the environment. Check the actual
   target and identity used by raw SSH and rsync recipes.
2. Exercise rejected sites, foreign targets and keys, uncommissioned HA, and
   missing/mixed/wrong DNS at the actual command boundaries. Use an isolated
   checkout with inert transports and dependency sentinels; removing a guard
   must fail the test without contacting a controller.
3. Exercise successful Newark routing with synthetic keys and DNS. Check SSH,
   SCP, curl and rsync arguments. Authentication failure must end the operation
   without a credential, host, API, or diagnostic-SSH fallback.
4. Write synthetic HA inventory to temporary per-site directories. Verify
   disjoint destinations, private file permissions, and unchanged legacy files.
   Check UniFi controller/key/audit selection together and cabin write refusal.
5. Run the separate site, HA, Talos, UniFi, DNS, Plex, checkout and wiki suites.
   Root `just test` does not discover the standalone HA, UniFi, DNS or Plex
   suites. Live `sync-tools/test-sync.sh` is not an offline test.
6. From the Mac on Lehigh, verify local interface, gateway and DNS, then perform
   one read-only Newark HA query through the selected profile. Keep cabin HA
   blocked until the Lenovo identity, booted OS and endpoint are corroborated.
   A login page alone is insufficient. Inspect each UniFi connector read-only
   after its separate credentials and registration exist.
7. Have independent agents review production changes and test evidence before
   merging a signed feature branch. No deployment is part of release validation.

## Offline results

| Check | Result |
| --- | --- |
| `just sites-test` | Passed: 24 Python tests (including 218 isolated command scenarios) and 4 Node verifier tests. |
| Full `new-hass-configs` test recipe with pinned Node | Passed: 9 Node Z-Wave tests, shell regression checks including 8 transport tests, and the generator suite. |
| Generator `npm run build` and `npm test` with pinned Node | Passed: 142 tests in 14 files, including 15 new client/inventory IO tests. |
| Talos fast tests from `talos/` | Passed: 286 tests; one live integration module intentionally skipped. |
| UniFi launcher/policy unittest suite | Passed: 16 tests with synthetic credentials and inert package execution. |
| DNS unittest suite | Passed: 38 tests. |
| Plex secondary Node suite | Passed: 3 tests with intercepted HTTP. |
| Checkout recovery suite | Passed: 12 tests using the supported `SMARTHOME_CRYPTO_CACHE` override to temporary storage. |
| Wiki unittest suite | Passed: 32 tests. |
| Wiki component fingerprints, temporary render and links | Passed: 105 static files, using the installed runtime and a temporary output directory. The normal wrapper remains blocked. |

The Talos live integration module now requires explicit
`SMARTHOME_LIVE_TESTS=1`; collection no longer probes `homeassistant.local`.
The HA IO tests run production client/CLI/verifier code with intercepted
subprocesses and WebSockets, and write real temporary files. These tests prove
routing and refusal behavior, not live controller connectivity.

## Observed cabin environment and remaining gates

| Observation | Result |
| --- | --- |
| Active Mac interface | `en0`, `192.168.8.177/24`, matches Lehigh. |
| Default and explicit site selection | Default remains Newark; explicit Just selection overrides the environment. |
| Default-route inspection | Denied: `route: socket: Operation not permitted`. |
| DNS configuration inspection | Unavailable: `No DNS configuration available`. |
| Newark HA hostname validation | Resolution failed before authentication; no alternate host/IP/credentials tried. |
| Cabin HA / Lenovo identity and booted OS | Unverified; registry remains uncommissioned with no guessed endpoint. |
| Live UniFi connector access | Unverified; no controller mutation or credential provisioning attempted. |
| Normal `just wiki-check` / root `just test` | Blocked by the execution sandbox's read-only external UV cache. |
| Feature branch / commit / merge | Authorized by Ryan, but `.git` writes remain denied by the execution sandbox. |

The independent reviews found and prompted fixes for direct entrypoint guards,
target/key/DNS validation, authentication-failure retries, and Just variable
precedence. The cold code reviewer approved the revised code and independently passed
`just sites-test` (24 Python + 4 Node). The cold test reviewer accepted the
revised offline plan and inspected results; overall release acceptance is
withheld pending the remaining live and full-root checks.
Live connectivity and the complete root release check remain required; the
offline results must not be presented as satisfying those gates.
