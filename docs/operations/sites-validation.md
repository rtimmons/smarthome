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

Follow [Lehigh device setup](lehigh-device-setup.md) for current pairing steps.
The following records describe the December 6 and 7 pilot and migration.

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
returned with the Tuya Local setup flow available. Smart Life authorization
and the local, Apple Home and Siri checks were pending at the end of December 6.

### FlowDec6 local control and first package deployment

December 7, 2026. Smart Life authorization let Tuya Local 2026.11.1 find
FlowDec6 on the cabin LAN using protocol 3.3. The integration selected
`simple_dual_switch_timer_v2`. A lamp test verified that
`switch.flowdec6_switch_1` controls socket 1 and
`switch.flowdec6_switch_2` controls socket 2. The lamp stayed dark
when only the other socket's switch was on. Both switches returned to off.

A protected Home Assistant-only backup excluded the database, apps and
shared folders. The off-host copy matched Lehigh's SHA-256, the age envelope
opened, and an isolated restore verified the live dependency hashes and the
FlowDec6 Tuya Local entry with its credential. A matching Core 2026.10.4
container accepted the candidate.

The approved first deployment added the named package include and the
**Lehigh Cabin Bridge**, which exports only the two Tuya Local switches as
outlets. Supervisor accepted the on-host configuration check and Core
returned after restart. Both local switches reported off, the authenticated
Lehigh control read passed, and Home Assistant displayed the bridge's
pairing notification. The next deployment preview found both managed
files current.

Ryan paired the bridge in the Lehigh Apple Home and confirmed normal Apple Home
and Siri control of both outlets. After the plug was power-cycled, both local
switches responded again. A repeat deployment found both managed files current
and retained the pairing. A second protected backup and isolated restore
verified the Tuya Local credential, HomeKit pairing and accessory identifiers.

The approved plug-only firewall test logged blocked FlowDec6 egress. Both
outlets responded through Home Assistant and to Apple Home taps with a test
lamp. A separate approved test denied Internet to FlowDec6, Lehigh Home
Assistant and the iPhone with cellular data disabled. The Lehigh home had
no separate Home Hub. The cabin Mac retained Internet access. Direct public
HTTPS from the Home Assistant host failed after the rule took effect, and
iPhone Safari could not reach a public page. Home Assistant still controlled
both outlets and Apple Home still worked. Siri failed to resolve the outlet
names during that test. Ryan accepted the pilot with offline Siri unverified.
Both temporary rules were removed, both outlets returned to off, and the
Home Assistant host's Internet access recovered. The reversible migration
sequence is in the private crosswalk under `smarthome-90w`.

## Site access and Lehigh recovery follow-up

December 6, 2026. The Mac was on the Lehigh trusted LAN. The checkout matched
the commissioned-site baseline at `e3d6ae7c`.

| Path | Read-only result |
| --- | --- |
| Lehigh LAN → Lehigh DNS and HA | The local resolver returned only `192.168.8.137` for `homeassistant.cabindomain` over UDP and TCP. With the Newark token excluded and dotenv disabled, `SITE=lehigh` read `sun.sun` over the authenticated HA API on port 80. Dedicated SSH separately reported Core 2026.10.4 and Supervisor 2026.12.0. |
| Lehigh LAN → Newark names | Lehigh's resolver returned `NXDOMAIN` for `hass.home.arpa` and `wiki.home.arpa` over both transports. The Newark profile stopped at DNS on the original query and the one retry outside the sandbox. A query addressed to the Newark gateway from the cabin returned the same answers as the Lehigh resolver. The source of those replies remains unverified. |
| Newark LAN → Newark DNS and HA | A fresh read on `hass.home.arpa:8123` needs a Newark trusted-LAN client. The October 22 checks establish the Newark DNS baseline. [Newark DNS acceptance record](home-dns.md#accepted-gateway-forwarding-hybrid-october-22) |
| Safari → UniFi Site Manager | Opened the read-only Client Devices view for both **2117 Lehigh UDM** and **300 Newark Cloud Gateway Max** using the existing authenticated session. The Lehigh client list showed the registered HA address. |
| Newark UniFi MCP | The connected local controller registration identifies `192.168.1.1`, named `default`, also with site ID `default`. A read-only VLAN list returned HTTP 401. Safari supplies the verified read path for Newark. |
| Lehigh UniFi MCP | The connected registration has no Lehigh controller. The separate read-only Lehigh credential and registration remain an option if API access is needed. |

At this baseline, the migration used site-local HA access and the existing
Site Manager console path. The later Lehigh pilot verified the Newark HA and
wiki by name. [Lehigh DNS pilot](#lehigh-dns-pilot)

### Lehigh-to-Newark network baseline

December 6, 2026. The cabin Mac used `192.168.8.177/24` on `en0` with
`192.168.8.1` as its default gateway and system resolver. An A query to
that resolver returned the registered cabin HA address, `192.168.8.137`,
and resolved the public control `example.com` over UDP and TCP. Both
transports returned `NXDOMAIN` for `hass.home.arpa` and `wiki.home.arpa`.

| Lehigh client probe | Observed result |
| --- | --- |
| Newark static wiki at `192.168.1.66:80`, Host `wiki.home.arpa` | HTTP 200 with curl's one-request address override. |
| Newark authenticated wiki proxy at `192.168.1.163:443`, Host `wiki.home.rytim.com` | TLS certificate verification passed. The proxy returned HTTP 403 with `LAN access only`, consistent with its Newark-only source rule. |
| Newark gateway `192.168.1.1` | TCP handshakes succeeded on 443 and 22. The SSH server presented the [pinned Cloud Gateway Max host key](unifi-ssh-access.md). No gateway login was attempted. |

The HTTP probes used the cabin interface explicitly and preserved the wiki
hostnames for HTTP and TLS. The request-local address overrides avoided
system DNS changes. The static wiki response establishes a working
Lehigh-initiated TCP application path. The proxy response establishes how
its source rule classified that request. The exact destination-observed
client IP, Newark-initiated traffic, current gateway rule order and trusted
client membership still need verification.

Queries for `wiki.home.arpa` addressed directly to the Newark gateway and
both Newark AdGuards also returned `NXDOMAIN` over UDP and TCP, matching
the Lehigh gateway's reply. Verify the responding resolver with a
destination-side capture before using these results to assess forwarding
or resolver access controls. Newark's MCP VLAN read returned HTTP 401 again.
Live console inspection uses Safari Site Manager.

### Cross-site network and controller baseline

December 7, 2026. Safari Site Manager confirmed both consoles at their
registered gateway addresses. Each displayed the opposite Default prefix in
its route table via OSPF and the named Site Magic peer.

| Console | Hardware and software | Read-only configuration observations |
| --- | --- | --- |
| 300 Newark Cloud Gateway Max | UCG Max, `192.168.1.1`, Network 11.1.61, UniFi OS 6.0.19 | The VPN-to-Internal rule list showed built-in Allow All Traffic. Four Forward Domain policies point `home.arpa` and `home.rytim.com` at the two Newark AdGuards. Integrations shows the dedicated Newark MCP key expired November 22. |
| 2117 Lehigh UDM | UDR, `192.168.8.1`, Network 11.1.61, UniFi OS 6.0.19 | Default is the only Internal network. It uses automatic DHCP gateway and DNS settings, search suffix `cabindomain`, and the always-on Ad Block policy. The policy table showed zero DNS records and only built-in policies. Integrations showed zero API keys. |

The verified Lehigh client passed public DNS and HTTPS and reached local HA
over its normal name. A pinned Newark HA check reached HTTP 200, as did the
static wiki. The protected wiki returned HTTP 403 with valid TLS. The Newark
HA and both wiki names returned `NXDOMAIN` through the Lehigh gateway over
UDP and TCP. A direct query addressed to the Newark gateway returned the
same negative for Newark HA. Confirm the resolver and original source at
the destination before accepting DNS forwarding.

A wired Newark NAS probe reached cabin HA with its registered name pinned
to its address and received HTTP 200. Queries directed to the Lehigh gateway
from the NAS still received the Newark DNS view. Fresh TCP and UDP listeners
at each end exchanged unique challenges and observed the original address of
the other endpoint. Both listeners closed after the probe. This establishes
source preservation between the tested Newark NAS and Lehigh DHCP client.
[Site acceptance commands](sites.md#access-paths) ·
[MCP enrollment](../../network-infra/unifi-mcp/README.md#owner-enrollment-and-smoke-check)

### Newark DNS pilot

December 7, 2026. In Safari on **300 Newark Cloud Gateway Max** (Network
11.1.61), the approved change enabled one **Forward Domain** entry for the
whole `cabindomain` suffix to `192.168.8.1` on DNS port 53. The saved rule was
visible alongside the four existing `home.arpa` and `home.rytim.com`
forwarders. The pilot changed DNS forwarding in Newark only. WAN, DHCP and
firewall policies stayed in place.

The wired Newark NAS used its verified source address `192.168.1.66` and
explicitly queried its own gateway, `192.168.1.1`, over UDP and TCP.

| Check | Before | After |
| --- | --- | --- |
| `homeassistant.cabindomain` A | `NXDOMAIN` | Exactly `192.168.8.137` |
| `homeassistant.cabindomain` AAAA | `NXDOMAIN` | `NOERROR` with no AAAA answers |
| Fresh name under `cabindomain` | `NXDOMAIN` | `NXDOMAIN` |
| Newark and public DNS | Expected `wiki.home.arpa` and `auth.home.rytim.com` A answers and a public A answer | Same controls passed |
| Name- and address-pinned cabin HA HTTP | 200 | 200 |
| Lehigh DHCP client | Gateway `192.168.8.1`, public DNS and verified HTTPS 200, local HA HTTP 200 | Same controls passed |

In a separate unpinned IPv4 check using the NAS's configured resolvers, cabin
HA returned HTTP 200 at `192.168.8.137` and Newark HA returned HTTP 200 at
`192.168.1.163:8123`. Public HTTPS passed certificate verification and returned
200. The NAS uses custom resolver settings without an explicit Newark gateway
entry. The explicit gateway queries above verify the pilot's DNS behavior at
Newark's gateway. At that point receiver attribution and a Newark DHCP client
check were still open.
[Newark DHCP follow-up](#newark-dhcp-acceptance) ·
[DNS rollback](home-dns.md#cabin-lehigh-access)

### Lehigh DNS pilot

December 7, 2026. At 21:53:21 ET, Safari on **2117 Lehigh UDM** saved one
approved **Forward Domain** policy for `home.arpa` → `192.168.1.66:53`.
The client used the Lehigh trusted LAN and its DHCP-advertised gateway
`192.168.8.1` for explicit UDP and TCP DNS checks.

The public DNS monitor passed through 21:53:35 ET and missed one sample
on both transports at 21:53:36. Subsequent public DNS, certificate-verified
HTTPS, and cabin HA checks passed. A separate 30-second watch passed all
29 public DNS samples and every scheduled public HTTPS check.

Initial Newark `NXDOMAIN` answers from the gateway cleared within about
30 seconds. The client continued to see older negative answers briefly
through its system resolver. A fresh lookup for `git.home.arpa` resolved
normally, followed by the original HA and wiki names. By about 21:55 ET,
all 23 client checks passed without flushing caches.

| Check | Before the save | After settling |
| --- | --- | --- |
| `hass.home.arpa` and `wiki.home.arpa`, UDP and TCP | `NXDOMAIN` for A and AAAA | Exact A answers of `192.168.1.163` and `192.168.1.66`, respectively. Both returned `NOERROR` with empty AAAA answers. |
| AD SRV, UDP and TCP | `NXDOMAIN` | `_ldap._tcp.ad.home.arpa` returned `0 100 389 dc1.ad.home.arpa.` and `_kerberos._tcp.ad.home.arpa` returned `0 100 88 dc1.ad.home.arpa.`. |
| Fresh unknown name under `home.arpa`, UDP and TCP | `NXDOMAIN` | `NXDOMAIN` |
| Lehigh HA | Exact A and empty AAAA on both transports. HTTP 200 by name. | Same checks passed. |
| Newark HA and static wiki | HTTP 200 with pinned addresses. System DNS could not resolve either name. | HTTP 200 by name and with pinned addresses. |
| Public DNS and HTTPS | UDP and TCP DNS passed. Verified HTTPS returned 200. | Same checks passed after settling. |

The `home.arpa` rule remains active. The second pilot below added
`home.rytim.com` through the same backend. No packet capture was taken,
so receiving-resolver attribution and the source seen at the NAS remain
unverified. [Pause-only rollback](home-dns.md#cabin-lehigh-access)

### Lehigh protected-name DNS pilot

December 7, 2026. At 22:02:03 ET, Safari on **2117 Lehigh UDM** saved the
separately approved **Forward Domain** policy for `home.rytim.com` →
`192.168.1.66:53`. Both private rules remained visible and pointed to the
same Newark NAS resolver.

The monitor missed one public DNS sample on both UDP and TCP at 22:02:20
ET. The following controls passed. A separate follow-up watch passed all
29 public DNS samples and every scheduled HTTPS check.

| Check on the Lehigh DHCP client | Before the save | After settling |
| --- | --- | --- |
| Dashboard, auth, and Jellyfin canonical names | System DNS could not resolve the names. Both gateway transports returned `NXDOMAIN` for A and AAAA. | System DNS returned `192.168.1.163`. Both gateway transports returned exactly that A address and `NOERROR` with empty AAAA answers. |
| Newark HA and wiki under `home.arpa` and local cabin HA | Exact A and empty AAAA over UDP and TCP. System DNS returned the registered addresses. | Same checks passed. |
| Public DNS | System, UDP, and TCP checks passed. | Same checks passed after settling. |

By-name application smoke checks passed with normal TLS verification. The
public baseline yielded no stable positive DNS-01 delegation record for
comparison. The second backend, receiver observations, and renewal followed on
December 8. The containment and failover drills that day exercised
`home.arpa` and the IPv4 tunnel.
[Protected DNS follow-up](#lehigh-protected-dns-and-newark-listener-batch) ·
[Failure drills](#lehigh-dns-and-tunnel-failure-drills) ·
[Certificate renewal](household-identity.md#names-and-certificate-trust) ·
[Pause-only rollback](home-dns.md#cabin-lehigh-access)

### Lehigh second-resolver pilot

December 8, 2026. **2117 Lehigh UDM** forwarded only the synthetic suffix
`lehigh-dns-pilot.home.arpa` to Newark Home Assistant AdGuard
`192.168.1.163:53`. Fresh queries over client UDP and TCP returned
`NXDOMAIN`. The receiving AdGuard log matched both names and showed local
answers with no upstream. A later capture identified the recorded source as
the Lehigh gateway's Site Magic interface. Earlier queries addressed directly to
that resolver from Lehigh also returned `NXDOMAIN`. The receiving log had
no matches for those earlier names.

Saving and pausing the rule each missed three consecutive public DNS samples
on both UDP and TCP. Local and shared DNS missed samples during both events,
and the cabin Home Assistant HTTP check also missed samples. The public
HTTPS check succeeded throughout. After the pause, fresh synthetic names
still returned `NXDOMAIN`, with zero matches on the Home Assistant AdGuard.
Both production forwarding rules remained active on the Newark NAS resolver,
and all 32 shared acceptance checks passed again from the Lehigh DHCP client.
This verifies a second receiving path for the pilot suffix. The production
test is recorded below.

### Lehigh `home.arpa` second forwarder

December 8, 2026. At 13:13 EST, **2117 Lehigh UDM** added a second production
**Forward Domain** rule for `home.arpa` to Newark HA AdGuard `192.168.1.163:53`.
The original `home.arpa` rule and the `home.rytim.com` rule continued to point
to Newark NAS AdGuard. The synthetic pilot stayed paused.

Continuous Lehigh DHCP client checks passed during provisioning and for more
than a minute afterward. All 32 shared acceptance checks passed after the save.
Both client transports returned the expected AD LDAP and Kerberos SRV records.

All 44 fresh synthetic production-zone queries returned `NXDOMAIN`. The HA
resolver logged all 12 UDP client questions and answered them locally. It logged
none of the 32 client TCP questions. A later gateway capture confirmed that
the sampled TCP queries used the NAS and the UDP control reached both
receivers. The Lehigh gateway's Site Magic interface supplied the forwarded
source address.

### Lehigh DNS and tunnel failure drills

December 8, 2026. Three approved tests used temporary Lehigh gateway rules
with a 45-second kernel deadline. Both `home.arpa` forwarders stayed configured.
The Lehigh DHCP client monitored public UDP and TCP DNS, verified HTTPS,
and cabin Home Assistant DNS and HTTP. Every safety sample passed. The test
rules were removed and verified absent. All 32 shared checks passed after
each rollback.

| Fault | Lehigh observation | Recovery |
| --- | --- | --- |
| NAS DNS path blocked for 26 seconds | HA AdGuard returned the expected negative over TCP in 2.09 seconds and UDP in 42 milliseconds. The tunnel capture and HA logs matched both questions. | All 12 protected-name checks passed after rollback. |
| Both Newark DNS paths blocked for 20 seconds | A fresh `home.arpa` UDP question returned `REFUSED` and TCP timed out. The plaintext IPv4 WAN capture saw public controls and zero private test questions. Per-rule counters were unavailable. | The NAS resumed answering TCP, and both resolvers replied to the UDP control. |
| Current IPv4 Site Magic transport blocked for 30 seconds | Direct cross-site probes failed in both directions. A wired Newark-to-cabin HTTP probe timed out while the Lehigh LAN's cabin HA stayed reachable. | The tunnel peer responded immediately after rollback. Newark-to-cabin HTTP first returned 200 after 14 seconds. Fresh private DNS and shared services passed. |

The two-path capture covered plaintext IPv4 DNS. The tunnel test covered the
active IPv4 Site Magic path. `home.rytim.com` used the NAS as its sole Lehigh
forwarder throughout these tests.

### Lehigh protected DNS and Newark listener batch

December 8, 2026. **2117 Lehigh UDM** added an active `home.rytim.com`
forwarder to Newark HA AdGuard `192.168.1.163:53` alongside the NAS forwarder.
Before the change, the wired Newark NAS verified exact A and empty AAAA
answers from both AdGuards for five protected names over UDP and TCP.
Newark's gateway returned the expected cabin HA A and empty AAAA over both
transports. The NAS reached cabin HA at its registered address. Its system
resolver failed to resolve the cabin name in this follow-up. The December 9
DHCP check verified system DNS and by-name HTTP from a Newark client.
[Newark DHCP follow-up](#newark-dhcp-acceptance)

After the change, HA AdGuard logged three fresh protected-zone UDP queries
from the Lehigh gateway. A capture showed HA AdGuard answering two fresh TCP
queries and both Newark resolvers answering the UDP control. All three
captured test queries received the expected negative responses.

**300 Newark Cloud Gateway Max** applied `Block Lehigh direct Newark add-on
ports`. From the Lehigh DHCP client, fresh TCP connections to all six scoped
ports timed out. Newark HA TCP/8123 and HTTPS TCP/443 remained reachable.
All 32 shared checks and all 20 protected A and empty AAAA checks passed from
Lehigh. The continuous monitor recorded one isolated public UDP DNS miss and
zero cabin HA misses. The wired NAS reached the raw dashboard and Newark HA
and received the expected sign-in redirect from the protected dashboard.
[Policy scope and rollback](home-dns.md#cabin-lehigh-access)

### Newark DHCP acceptance

December 9, 2026. A Mac on the 300 Newark trusted LAN used `192.168.1.1` as
its DHCP-advertised resolver. `just --no-dotenv site-acceptance newark shared`
passed all 31 required checks. System DNS and both gateway transports
returned the registered cabin HA address. Newark and cabin Home Assistant
and both wiki names responded by name. Public DNS and verified HTTPS passed.

The separate certificate check confirmed that Auth and Grid Dashboard served
the renewed production wildcard expiring March 8, 2027. Auth returned HTTP
200 and the anonymous Grid Dashboard check returned HTTP 401 as expected.
Fresh Newark gateway queries also confirmed the cabin A and empty AAAA
answers over both transports, and the published LDAP and Kerberos SRV records.
The later owner-published canary resolved through system DNS and both gateway
transports from the Newark DHCP Mac. The record was removed and the normal
controls recovered.
[Certificate renewal](household-identity.md#names-and-certificate-trust) ·
[Owner-published DNS test](home-dns.md#lehigh-owner-published-name-test) ·
[Lehigh DNS receiver check](#lehigh-dns-receiver-check)

### Lehigh DNS receiver check

December 9, 2026, 3:23–3:24 p.m. Eastern. A Mac on Newark's trusted DHCP LAN
sent queries to `192.168.1.1`, its advertised resolver. A bounded capture
at the **2117 Lehigh UDM** recorded eight matching packets on its Site Magic
interface. The forwarder's source was `192.168.0.1` and the receiver was
`192.168.8.1:53`. The receiver replied `NXDOMAIN` to a different fresh test
name on each transport and returned `192.168.8.137` for
`homeassistant.cabindomain` over both UDP and TCP. The TCP positive ran after
the UDP answer's five-second TTL elapsed. Newark saw the same responses.

Both Home Assistants returned HTTP 200 by name and Newark's public DNS and
verified HTTPS controls passed. The capture stopped after its time limit and
the debug console was closed. DNS, DHCP, routing and firewall settings stayed
as configured.
[DNS ownership and rollback](home-dns.md#cabin-lehigh-access)

### Lehigh recovery drill

The new encrypted Supervisor backup contains only Home Assistant configuration
with the recorder database excluded. The archive is 1,792,000 bytes. An independent
SHA-256 of the Mac's copy matched the original in Lehigh's `/backup`. The Mac
recovered the matching password from its separate age envelope using the
existing workstation recovery master. SecureTar authenticated the payload
and rejected an incorrect password.

The dry run restored six files to a fresh private directory and matched each
to the direct Lehigh source hash. It checked the YAML bootstrap and the
automation, script and scene includes, and read the Tuya Local manifest. It
validated the archived config-entry, entity and device registry JSON in memory.
The temporary plaintext was removed. This exercised configuration recovery to
a clean filesystem without starting an HA instance or running any automations.

The archive, hashes, dry-run procedure and receipt are under the external Lehigh
`backups/lehigh-config-20261207T001519Z` directory. The timestamp uses UTC.
The encrypted password is under Lehigh's separate `recovery/native-backup-keys`
directory. Supervisor retains the native encrypted copy.

## Home Assistant configuration ownership

December 6, 2026. The authenticated `lehigh-before-assist-20261207T023233Z`
archive and a read-only Lehigh SSH inspection agreed on the bootstrap and
all three UI include files by SHA-256. The bootstrap loads `default_config`,
frontend themes through `!include_dir_merge_named themes`, and the automation,
script and scene files. It had no `homeassistant` key. `/config/packages` was
absent both in the archive and on the host. The [reviewable include](sites.md#lehigh-configuration-and-recovery)
adds one mapping to the existing bootstrap. Its package is empty until the
pilot supplies verified entity IDs. An isolated Home Assistant Core 2026.10.4
configuration check passed against the restored bootstrap and the empty
package. The same Core version loaded and merged a synthetic package with an
absent `homeassistant` mapping, an existing `homeassistant` mapping, and an
existing `packages` mapping. The other settings and includes were preserved.

For Newark, the checked-in bootstrap is the deploy source. Ten archived
bootstrap copies from January through May 2026 predate its `homeassistant`
and generated `input_text` entries. Keep these snapshots as recovery evidence.
The two October service rollout staging copies are build artifacts. The
ignored controller `automations.yaml` and `secrets.yaml` are links into the
private state tree, and root `scripts.yaml` and `scenes.yaml` are build outputs.
The registered Newark hostname still failed to resolve from the cabin LAN.
The live comparison remains a Newark trusted-LAN follow-up in `smarthome-22p`.

### Guarded Lehigh deployment qualification

December 6, 2026. Both Just site-selection forms produced a live read-only
preview for the empty pilot package. Terminal & SSH 10.6.0 was protected and
exposed `/config` as a link to its `/homeassistant` mount. Supervisor 2026.12.0
checks the live `/config` tree. A restorable protected archive supplied the
same candidate bootstrap and package to the official isolated Home Assistant
Core 2026.10.4 image, which accepted it with networking disabled. The on-host
health probe read successful Supervisor Core stats and received the expected
401 from Core's HTTP API on port 80. Live package activation and retention of
the HomeKit pairing are acceptance checks for the FlowDec6 pilot.

## Lehigh Geeni and Alexa inventory

December 6, 2026. Ryan confirmed that Geeni, iHome and Alexa serve only Lehigh.
The Geeni Cabin home showed 20 top-level entries, including 15 lights and five
socket devices. The kitchen strip adds four AC channels and one USB channel.
Alexa showed 43 app entries across its device filters, including the Geeni
devices and strip channels, repeated speaker registrations and a phone
endpoint. The inventory also captured six Alexa smart-home groups and one
multi-room music group. To reconcile long lists in Alexa, filter by device type
and compare overlapping results from both sort directions.

- Geeni showed no usable automations or Tap-to-Run scenes. Both unavailable
  sunrise and sunset rules referenced the same removed light. All five strip
  channel schedules were empty. Confirm the physical sockets and loads before
  re-pairing the strip. Keep the master control, the mini-fridge feed and the
  channel labeled for speaker power out of aggregate control.
- Alexa showed two enabled voice routines that switch the same Lights group on
  and off. That group contains seven plug entries and one unresponsive light.
  The 30-day activity view showed no routine runs. The alarm and timer screens
  showed no configured alarms or active timers at capture. Preserve kitchen light
  control and timers in Home Assistant. Review the two routine phrases and
  their intended lighting loads before recreating them.
- The December 6 Alexa Your Skills view showed 20 enabled entries, four
  flagged for attention and zero Blueprints. Alexa retirement was the plan
  at capture. On December 7, Ryan deferred paid Alexa linking to Home
  Assistant and kept existing skills, routines and vendor links in service.
  See the [current voice plan](sites.md#lehigh-assist).
- Alexa identified two VeSync outlets, a Ring lighting group and a Ring
  transformer. During each device wave, confirm the physical models and loads
  and verify any required local control before changing pairings or retiring
  vendor controls.

The private crosswalk is at
`sites/_shared/migration/geeni-alexa/crosswalk.md` under the external smarthome
state directory. It links the source receipts and lists the outstanding
confirmations. Before the December 7 local-control test, both outdoor pilot
outlets reported `unavailable` through the cloud integration. The
[FlowDec6 local-control record](#flowdec6-local-control-and-first-package-deployment)
documents the subsequent test. Use [Lehigh device setup](lehigh-device-setup.md)
for current onboarding.

### Lehigh kitchen light pairing

December 7, 2026. Thirteen of the fourteen shared-switch fixtures enrolled
on the first Smart Life pass. The missing fixture still fast-flashed after
an ordinary power cycle. Manual rapid-blink Wi-Fi setup recovered that one
without resetting the shared switch again. All fourteen fixtures accepted
local on/off in Tuya Local. The Lehigh Cabin Bridge exported one Kitchen
Lights group and retained the two pilot accessories. The signed package
baseline was `b7445966`.

### Lehigh device-only WAN test

December 7, 2026. With the approved temporary Internet egress rule active
for Kitchen Overhead 1, Home Assistant reported the bulb off, at the test
white brightness, then back at its starting white brightness. The cabin
control client retained public HTTPS. No matching drop appeared in the
gateway log, and no independent observation of the fixture was recorded.
The rule was removed, the previous policy and bulb state were verified,
and one paired Apple Home client was checked.

Ryan accepted this single representative run and nominal operation for the
other migrated devices and declined a full-system recovery test. The device
waves (`smarthome-90w`) and WAN test (`smarthome-90w.10`) closed within that
scope. The [FlowDec6 physical offline test](#flowdec6-local-control-and-first-package-deployment)
is separate.

### Lehigh legacy outlet reconnect test

December 7, 2026. Kitchen Foo joined Smart Life through the model's
slow-blink hotspot after rapid-blink pairing timed out. This was a
coordinated migration of an installed strip with protected loads.

During the reconnect test, with the three Tuya Local entries disabled,
Kitchen Fancy, Cabin Light and Kitchen Foo reset new LAN sessions before
receiving a request.
After Smart Life and Geeni were closed on the iPhone, the same devices answered
direct status reads using their existing protocol 3.1 settings. The retained
Tuya Local entries then returned after a Home Assistant Core 2026.10.4 restart.
The local Kitchen Foo diagnostics showed channels 1, 2, 3, 4 and 7 on before
and after Core restarted. The strip stayed powered throughout.

### Lehigh Kitchen Under Cabinet and Spiral Lamp migration

December 7, 2026. The Merkury MI-WW102 replacement for the under-cabinet
light matched the Tuya Local switch profile on protocol 3.1 after Smart Life
and Geeni were closed. The Merkury BW904 Spiral Lamp matched the
RGBW light profile on protocol 3.3. Home Assistant switched both off and
back on through Tuya Local, then retained the matching cloud entities as
disabled duplicates.

### Lehigh Assist commissioning

December 6, 2026. Over the verified Lehigh LAN connection, the built-in Home
Assistant conversation agent answered a text request for the current time.
Core 2026.10.4 on the Lenovo had one Assist pipeline with no speech-to-text
or text-to-speech engine, no installed voice apps, and no registered lights or
Assist satellites. The app store lists Speech-to-Phrase, Piper and Whisper as
available. The Lenovo has a Bluetooth adapter and an enabled Bluetooth
integration. Both outdoor pilot cloud outlet entities still reported
`unavailable`.

Later that evening, a new protected Supervisor partial backup passed the
off-device SHA-256 and dry-run restore checks. The Lenovo then started
Speech-to-Phrase 1.4.5 and Piper 2.5.5 with automatic startup. Both Wyoming
integrations loaded. **Lehigh Local** uses those engines and the built-in
Home Assistant conversation agent. The existing preferred assistant stayed
selected. An audio test sent a generated time question through **Lehigh Local**.
Speech-to-Phrase transcribed the question, Home Assistant returned the time,
and Piper produced a playable audio response on the LAN.

The archive and test receipt are under the external Lehigh
`backups/lehigh-before-assist-20261207T023233Z` directory. The Kitchen Lights
group is available for testing. The satellite, spoken light control, audible
timer tests, and WAN-loss acceptance remain open in the
[Assist commissioning sequence](sites.md#lehigh-assist).

### Lehigh HVAC field acceptance

December 7, 2026. Verified through the registered Lehigh Home Assistant
endpoint with the dedicated site identity.

| Integration | Observed and verified |
| --- | --- |
| LG ThinQ | The owner saw the living-room one-degree Home Assistant adjustment in the ThinQ app. Home Assistant restored the original target. An integration reload produced fresh readings from all four rooms. Home Assistant also received the owner's remote adjustment and restored the starting target. The owner accepted the living-room test as representative of the other three units. |
| Google Nest | The cabin-only production grant used the existing Lehigh topic and subscription. An owner-observed Home Assistant adjustment and a targeted reconnect passed. Home Assistant received the owner's wall-thermostat adjustment and restored the starting target, which Google Home independently displayed. |
| Recovery | The protected ThinQ post-import and Nest production archives passed host/off-host checksum checks and authenticated isolated restore checks. The encrypted archives, separately stored unlock envelopes and detailed evidence are in the external Lehigh state tree. |

The vendor records use generic hardware profiles. Exact model numbers and
the equipment and rooms served by the Nest are unverified. The
[Lehigh HVAC runbook](sites.md#lehigh-hvac) covers maintenance and the
[Apple Home follow-up](sites.md#cabin-nest-in-apple-home).

### Cabin Nest HomeKit deployment

December 7, 2026. The approved Lehigh package added only the Cabin Nest to
the existing bridge as a Thermostat. The protected Home Assistant-only
backup matched the on-host checksum and passed an authenticated isolated
restore with Core 2026.12.1. Supervisor validated the candidate and Core
recovered after restart. The bridge retained its identity, pairing and nine
existing accessory IDs. Kitchen Countertop remained off and Kitchen Seating
remained on.

The owner confirmed one thermostat in the intended Apple Home room and
verified the setpoint change with an independent readback. Home Assistant
history recorded a 60°F target, a brief 62°F reading, then 61°F and a return
to 60°F. Heat mode held throughout. The owner confirmed the restored target
in Apple Home.

### Living Room LG HomeKit pilot

December 7, 2026. The Living Room LG was the sole addition to the existing
Lehigh Cabin Bridge. A protected Home Assistant-only backup passed the
host checksum comparison and authenticated isolated Core validation.
Supervisor validated the new package and Core recovered after restart. The
bridge retained its pairing and the IDs of all ten prior accessories. The
Living Room LG reported Heat with its original 73°F target. The three other
LG units and the Cabin Nest retained their modes and targets on readback.
The owner confirmed the Living Room tile and an independent ThinQ or unit
readback of the setpoint change. Home Assistant recorded 73°F, briefly 71°F,
then 72°F and a return to 73°F. Heat mode held throughout. The owner confirmed
the restored target in Apple Home and accepted this trial as representative
of the other three LG units.

### Remaining Lehigh LG HomeKit rollout

December 7, 2026. After the Living Room pilot passed, the same bridge added
Office LG, Guest Room LG, and Bedroom LG as Heater Cooler accessories. The
guard detected a registry change on the first attempt. A new protected
Home Assistant-only backup matched its host checksum and passed an isolated
Core 2026.12.1 restore before the successful retry. All three new accessory
IDs were allocated. The existing eleven IDs and bridge pairing matched the
pilot baseline. Home Assistant read Office and Guest Room as Off, Bedroom
in Heat at 70°F, Living Room in Heat at 73°F, and the Cabin Nest in Heat at
60°F. The owner accepted the Living Room control trial as representative.

### Lehigh lighting and inventory reconciliation

December 7, 2026. The guarded package added **Inside Lights**, **Bedroom
Closet**, **Kitchen Seating** and **Yard Lights** to the existing bridge.
The package retained the pairing and fourteen prior accessory IDs. Kitchen
Lights kept its existing ID and added the four confirmed lamp outlets to
its fourteen bulbs. Home Assistant followed a reversible Kitchen Countertop
light-adapter command and restored the outlet to off. The Home Assistant
inventory was refreshed after the verified room and name assignments. The
owner confirmed Spiral Lamp is in Office and Cabin Light is in Living Room.

The connection failures on Kitchen Overhead 1, Dining Nook, and Spiral Lamp
began around 9:56 p.m. Eastern, before these changes. They did not accept
local TCP connections on the expected lamp port. Kitchen Overhead 6 accepted
the connection and returned an unknown Home Assistant state. The other
kitchen bulbs also reported unavailable. Closing the phone apps and
reloading Kitchen Overhead 1 did not restore connectivity. This limits the
fixture and Siri acceptance.
The Apple Home room audit assigned the cabin lights and heaters to matching
rooms. The Kitchen Lights tile represents the full kitchen group. Home
Assistant also has individual bulb controls. Siri verification is tracked
in `smarthome-bjg`.

### Lehigh Tuya address recovery

December 7, 2026. The owner confirmed the affected bulbs were powered and
visible in Smart Life. Passive LAN discovery matched all sixteen original
device identities at new IPv4 addresses. Two of the new addresses had
belonged to other bulbs in the same set. The UniFi audit records a Lehigh DNS
policy change at 9:53:22 p.m. Eastern. Home Assistant first saw Spiral Lamp
drop at 9:56:18 p.m., then Dining Nook at 9:56:24 p.m. and Kitchen Overhead 1
at 9:57 p.m. The available gateway history contained no DHCP event accounting
for the address changes.

The installed Tuya Local 2026.11.1 disabled its background address updater.
The normal integration options flow validated each new address with the
existing local key. The bulbs then switched to `Auto` host discovery and
reported state under their original entity IDs after the Core restart. The
existing Apple Home bridge pairing and accessory IDs survived the restart.
An isolated Core 2026.12.1 test verified that a sustained interruption
triggers one targeted reload, brief interruptions and unrelated devices are
ignored, and a later outage can trigger a reload after the bulb recovers.
An isolated TinyTuya 1.21.1 test verified that it can rediscover the same
device identity at a changed address. Protected recovery evidence and the
private address comparison are in the Lehigh lighting inventory.
[Tuya Local release notes](https://github.com/make-all/tuya-local/releases)

### Lehigh bulb startup validation

December 7, 2026. Official Tuya cloud and Tuya Local diagnostics for the
14 kitchen bulbs, Spiral Lamp and Dining Nook showed no writable startup
setting. Targeted local reads on Kitchen Overhead 1, Spiral Lamp and Dining
Nook also found no power memory or do-not-disturb setting. The Merkury
BW904 profile provides a fixed white channel. Dining Nook supports
2700–6500 K.

December 8, 2026. The owner dimmed all 14 kitchen bulbs to 33/255 (13%)
through Apple Home and turned the shared wall switch off for ten seconds.
The owner saw the bulbs come back in warm white at the same dim level.
Fresh Tuya Local reads at 11:40 a.m. Eastern confirmed all 14 on in white
mode at 33/255 before any restore command. Home Assistant kept reporting
the bulbs as available throughout the cut, and the reconnect automation
did not run.

The owner then restored the group to full brightness through Apple Home.
Thirteen bulbs responded. One targeted Home Assistant retry restored
Kitchen Overhead 6. A read at 11:42 a.m. Eastern confirmed all 14 on in
white mode at 255/255. The Spiral Lamp and Dining Nook still need separate,
owner-coordinated switch trials under `smarthome-pq6.1`. The private Lehigh
lighting inventory holds the per-device diagnostics and event evidence.

### Lehigh lights-off verification

December 7, 2026. Home Assistant confirmed all sixteen smart bulbs and
the yard transformer off. The six older lamp outlet controls were still
unavailable locally. Tuya cloud diagnostics showed Kitchen Fancy,
Countertop and Under Cabinet already off. The matching cloud controls for
Cabin Light, Bedroom Closet and Kitchen Seating were temporarily enabled
to turn those lamps off. Cloud state confirmed all six off afterward. The
three cloud entities returned to their prior disabled state. Kitchen Foo's
protected channels 1, 2 and USB remained powered on readback. Stair Lights
was unavailable and the fixture remains listed as out of service. Before
retrying local Siri or group acceptance, restore the five legacy devices'
local connections and read back the six outlets.

### Lehigh lamp classification

December 7, 2026. Apple Home now displays the four kitchen lamp outlets,
Cabin Light and Bedroom Closet as lights in their existing rooms. Home
Assistant exposes six matching `light` controls to Assist and uses them in
Kitchen Lights and Inside Lights. The underlying switches are hidden from
default Home Assistant views and excluded from Assist. The guarded package
deployment passed matching Core validation and retained the stored bridge
accessory IDs and pairing. The Assist text command “Turn off the kitchen
lights” resolved to the Kitchen Lights group. All six local lamp controls
still reported unavailable after deployment, and cloud status confirmed
the outlets remained off. Physical control and Siri testing are tracked
with the local recovery work.

### Lehigh legacy lamp recovery

December 8, 2026. The owner's Apple Home screenshot showed the four kitchen
lamp outlets and Cabin Light as No Response while Kitchen Lights and the
LG controls still reported state. Home Assistant also showed the six
legacy lamp controls unavailable. All five configured endpoints accepted
TCP, and Tuya cloud diagnostics still reported their states. With the
Cabin Light entry unloaded, direct local status failed. After the owner
closed the phone apps, the same outlet answered using its existing address,
key and protocol 3.1. The local entry then reported off. Disabling and
re-enabling the remaining four entries individually restored all six
controls. Apple Home showed all six lamps off in their assigned rooms.
Tuya cloud diagnostics confirmed Kitchen Foo's protected feeds stayed on.
No device was reset or re-paired.

## Release gates

- Repeat the named, authenticated Newark HA read from the Newark trusted LAN as
  a separate site check. Use Safari for UniFi reads while the Newark MCP
  credential is rejected.
- For future Lehigh package changes, review the package and include, verify a
  fresh protected backup for the candidate, and validate it before activation.
- A replacement-hardware restore would still need an isolated HAOS boot and
  a post-restore check before joining Lehigh. The dry run covered the
  configuration archive.
