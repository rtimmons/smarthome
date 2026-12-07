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
Live connectivity and the complete root release check remained open at that
checkpoint. The MacBook follow-up below records which checks closed.

## MacBook follow-up — December 6, 2026

| Check | Result |
| --- | --- |
| Checkout preparation | `just checkout-prepare` succeeded and preserved the existing external credentials. |
| Site isolation | `just sites-test` passed all 24 Python and 4 Node tests. |
| Root release checks | `just test` exited successfully, including the container build checks. Its Sonos discovery preflight reported unreachable multicast and broadcast from the cabin Mac. |
| Lehigh client network | The Mac used `en0` at `192.168.8.177/24`. The default route, DHCP lease and system resolver each identified `192.168.8.1`. |
| DNS from Lehigh | Public DNS resolved through the gateway over UDP and TCP. `hass.home.arpa` and `wiki.home.arpa` returned `NXDOMAIN` over both transports. The Newark HA preflight stopped at DNS, before authentication. |
| Lehigh UniFi | The connected MCP registration lists Newark only. Read-only client inspection succeeded through Safari in UniFi Site Manager on the Lehigh console. |
| Lenovo and booted OS | Ryan matched the physical Lenovo to Lehigh gateway LAN port 2, where UniFi reports the wired client for `homeassistant.cabindomain` at `192.168.8.137`. The Mac matched its Ethernet address. Home Assistant advertised and answered on port 80. The Observer reported a connected, healthy, supported Supervisor, consistent with Home Assistant OS. The registry records the verified endpoint. |
| Lehigh SSH | Ryan enrolled the dedicated public key and approved enabling TCP port 22 in the official Terminal & SSH app. The Mac authenticated to the registered hostname with the dedicated key and read Home Assistant OS 18.4 on `generic-x86-64`. |
| Outdoor plug and migration | The private Lehigh inventory succeeded with the Newark token excluded. It contained no match for the pilot plug, and read-only UniFi inspection did not identify it by model or brand. Pairing status, two-outlet LAN and WAN-isolation tests, and Apple Home and Siri acceptance remain pending. Write the existing-device migration plan after the pilot. |

Later on December 6, Ryan paired the pilot plug in Geeni. A Tuya client first
seen at pairing time appeared in the Lehigh controller, and both the Mac and
the Lenovo reached its Tuya LAN port. After re-pairing in Smart Life, the
pilot account linked one device to Home Assistant through a separate Tuya
entry. Both outlet entities independently reported on and then returned to
off through the cloud integration. The second outlet needed a longer
acknowledgement window. Both sockets were empty during testing, so the
physical socket mapping remains open.

Ryan approved installing Tuya Local 2026.11.1 on Lehigh. The Mac verified
the staged component archive, the Lenovo passed `ha core check`, and Core
returned with the Tuya Local setup flow available. The Smart Life login for
that flow is pending. The local outlet tests, WAN-isolation test, Apple Home
pairing and Siri checks remain open.
