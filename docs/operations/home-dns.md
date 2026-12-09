# Household DNS operations

## Design and rollout status

Accepted **October 22, 2026**: trusted clients use gateway `192.168.1.1` for DNS.
The Max now has four native **Forward Domain** policies for `home.arpa` and
`home.rytim.com`, one per suffix for HA AdGuard `192.168.1.163` and NAS AdGuard
`192.168.1.66`. Both resolvers remain running and required. They resolve public
names over encrypted DNS. Newark's separate `cabindomain` policy is described
under [Cabin / Lehigh access](#cabin-lehigh-access).

AdGuard owns `wiki.home.arpa` → `192.168.1.66`,
`hass.home.arpa` → `192.168.1.163`, and local negative answers.
Unknown local names stay local. Bonjour host records can be discovered and
reconciled with the command below.
The native wiki A policy is saved but **paused**: enabling it caused empty
`NOERROR` at the zone apex instead of required `NXDOMAIN`. Keep it paused.
Default's existing native Ad Block remains on; categories and Safe Search are
off. The [generated policy](../../network-infra/dns/policy.json) records this
hybrid. Native forwarding/filter settings are UI-owned; DHCP is unchanged.

### Accepted gateway-forwarding hybrid — October 22

Gateway and both direct resolvers passed the exact UDP/TCP contract: wiki A
exactly `192.168.1.66`, empty wiki AAAA, unknown local names/subdomains and apex
`NXDOMAIN`, plus public A resolution. A synthetic unknown gateway query was
handled locally by AdGuard without an upstream. Gateway ad blocking returned
`0.0.0.0` for the tested ad domain over UDP/TCP.

A fresh Mac Wi-Fi lease used gateway DNS and ordinary wiki-by-name HTTP returned
200. HA provided a second trusted-host check for wiki A and local negatives.
These checks do not establish every VLAN or browser encrypted-DNS override.

### Automatic local-zone failover — October 22

The gateway selects between the two forwarders automatically; policy order
does not promise a preferred server or immediate failback. Each-backend outage,
both-down containment and recovery passed without stopping either AdGuard:

| Phase | Accepted evidence |
| --- | --- |
| Either backend unavailable | Fourteen client UDP/TCP checks passed, cold wiki answers and normal system resolution/HTTP 200 worked; LAN capture showed the survivor answering and no reply from the denied backend |
| Both unavailable | Fresh local UDP timed out and TCP returned `REFUSED`; public resolution and ad blocking still worked; WAN capture had no `home.arpa` DNS and observed a fresh `iana.org` public control |
| Restored | Exact original access lists/configuration and running services verified; full DNS contract and wiki HTTP 200 recovered without client/DHCP changes |

Cold positive checks waited beyond the observed ten-second rewrite TTL.
Backend capture queries used UDP; client UDP and TCP were tested separately.
The drill covered fifty accepted DNS questions plus application checks. Raw
captures, prior attempts and restoration receipts remain private under
`build/unifi-dns-failover-20261022/`; verified encrypted Max exports are retained.

For a future drill, capture each resolver's `/control/access/list` privately.
Temporarily add only the gateway to `disallowed_clients` with
`/control/access/set`; keep protection, upstreams, filters and both daemons
unchanged. Refuse conflicting allowlists or concurrent edits. Restore the exact
captured lists in `finally`, with an independent deadline/watchdog, and verify
services and configuration afterward. NAS administration uses its existing
pinned SSH command path; port forwarding remains prohibited.

## Public upstream repair — November 23, 2026

Wired tests reproduced public lookup timeouts and multi-second responses on both
AdGuards using Quad9. The gateway continued answering public queries promptly.
Both AdGuards now use Cloudflare DNS-over-HTTPS at `https://1.1.1.1/dns-query`.
The gateway still sends household zones to the two AdGuards, which forward
`ad.home.arpa` to the directory resolver without a public fallback.

After the change, both AdGuards answered all 18 public probes. Their slowest
responses were 147 ms on the NAS and 81 ms on Home Assistant. Local records,
private AD records and negative responses passed over UDP and TCP through both
AdGuards and the gateway. The NAS discovery worker resumed with its current
inventory. The private upstream rollback snapshot sits beside its runtime policy.

## Configuration ownership

`network-infra/dns/policy.json` owns local records and desired AdGuard rules.
`just dns-deploy` captures private snapshots, deploys/validates the secondary,
then updates primary custom rules. It refuses unreviewed primary upstream/filter
drift and uses HA's authenticated Supervisor ingress with tokens in memory.
Keep credentials, full configuration and rollback copies outside Git; never
publish query history or client browsing data.

For a record change, retain the reviewed previous `policy.json` in ignored
`build/` before editing, then deploy with
`just usenet dns deploy --previous-policy /absolute/path/to/previous-policy.json`.
This permits replacement of that exact previous custom-rule list while retaining
the upstream/filter drift checks. Checks cover every configured name's A and
empty AAAA answers and reject unknown subdomains. Home Assistant is available at
`http://hass.home.arpa:8123/`; DNS does not change its listening port.

The NAS resolver has separate configuration/state directories under the NAS
application root. Its non-root image listens internally on 1053, publishing
LAN TCP/UDP 53. Password-protected administration binds to loopback port 3001
and uses the dedicated NAS SSH identity. NAS query logging/statistics are off;
existing QNAP loopback/bridge listeners and wiki isolation remain intact.

## Cutover and rollback

Normal recovery keeps gateway DHCP DNS and repairs a backend. If both fail,
use **http://192.168.1.66/** or port 8090. To reverse dual forwarding, pause
only the NAS-targeting native policy, retaining HA forwarding and the paused
native A; this restores the former single-backend dependency. Never use a
public fallback for `home.arpa` or retire either resolver in the accepted design.

Direct-AdGuard DHCP is an **unselected alternative**, not pending migration
work. If deliberately chosen later, first capture Default's current DHCP fields
and validate both independent resolvers/containment. Pilot a client, then use
the supported UniFi UI to advertise both `192.168.1.163` and `192.168.1.66`, with fresh client
leases and either-server failover checks. Preserve printer settings and native
DNS interception/filtering behavior. Roll back by restoring the captured
Automatic DNS/manual fields and renewing leases; never remove a resolver still
advertised in outstanding leases.

Primary rule rollback:

```sh
just dns-rollback-primary /absolute/path/to/dns-before-*.json
```

Snapshots remain in `build/wiki-private/` and
`/share/Container/usenet/dns/backups/`. For secondary recovery, retain
`secondary-<timestamp>.tgz`. After removing it from client/gateway service and
allowing affected leases to expire, stop only `home-dns`, restore the chosen
configuration/runtime archive, then run its Compose definition with
`up -d --force-recreate --wait resolver`. Deployment-failure recovery uses the
same restoration. Do not stop an advertised resolver to clean up snapshots.

## Backup and recovery

NAS settings backups include secondary configuration/runtime and private primary
policy snapshots, excluding query/statistics data. A complete HA primary restore
also needs a native HA backup explicitly containing `a0d7b954_adguard`; the
repository-add-on partial backup does not include it. Capture and verify
fresh configuration archives after accepted changes. Readback is not proof of
a replacement-host restore.

## Boundaries

This is trusted-LAN unicast DNS. `.local` is separate mDNS discovery. Hard-coded
public/encrypted DNS can bypass DHCP and needs client-specific checks. VPN
private-name resolution needs its own verified DNS route.

<a id="commands-and-accepted-resolver-checks-2026-10-09"></a>

## Commands

```sh
just dns-check
just dns-check --resolver 192.168.1.1
```

The default checks both AdGuards; explicit `--resolver` checks the selected
endpoint without an AdGuard administration session. Repeat the option for
multiple targets. Checks require `dig` and do not change configuration; packet
containment and real-client failover need the separate drill above.

Exact-name exceptions matter: allowing every subdomain of the wiki would leak
unknown local names upstream. See [AdGuard rule syntax](https://adguard-dns.io/kb/general/dns-filtering-syntax/).

## Bonjour hostname import

Before automatic operation is enabled, the trusted-LAN Mac can run
`just dns-discover` to preview discovered hostnames, then
`just dns-discover --apply` for a one-shot import. Once the NAS owns updates,
manual apply is refused; preview compares with the current NAS inventory.
The command enumerates Bonjour service types, extracts SRV target hostnames,
and resolves their IPv4 addresses. Service display names and TXT metadata are
not saved. A host such as `fixture-device.local` becomes
`fixture-device.home.arpa`; application ports and Bonjour service discovery
remain unchanged. Only single-label, DNS-safe hostnames with exactly one
address in `192.168.1.0/24` are imported. Multiple interfaces advertising the
same address are deduplicated; hosts with multiple LAN addresses are skipped.
A previously learned ambiguous name is withdrawn rather than left misleading.

### Laptop interface aliases

Ryan's laptop uses separate UniFi DHCP reservations on the Newark Default LAN:

| Interface | Client MAC | Reserved address | Manual DNS name |
| --- | --- | --- | --- |
| Wi-Fi | `70:8c:f2:aa:4f:0c` | `192.168.1.72` | `ryan-laptop-wifi.home.arpa` |
| CalDigit Ethernet | `64:4b:f0:13:ee:76` | `192.168.1.109` | `ryan-laptop-ethernet.home.arpa` |

The October 27 change reserves the existing Wi-Fi lease and retains the existing
Ethernet reservation. The Ethernet identity belongs to the dock/adapter; a new
adapter or changed Wi-Fi MAC needs its own reservation review. Each alias remains
pinned in the paired AdGuard policy, including while that interface is disconnected.
DNS resolution alone does not establish that the laptop is awake or reachable.

`spaceblack-m4-max.local` advertises both addresses when both interfaces are
connected, so automatic discovery deliberately skips its shared hostname. The
manual interface names avoid that ambiguity and survive subsequent scans.
Update an alias through the existing transaction, after verifying its reservation:

```sh
just usenet dns set-record --name ryan-laptop-wifi.home.arpa --address 192.168.1.72
just usenet dns set-record --name ryan-laptop-ethernet.home.arpa --address 192.168.1.109
```

Each command pauses only discovery, retains the current policy privately,
recovers any known pending generation, validates the paired update through both
resolvers and the gateway over UDP/TCP, then resumes discovery. It preserves
learned records and records only the explicit alias in the repository seed.

October 27 acceptance: both reservations were read back from UniFi. A single
paired transaction accepted both aliases and verified all 70 configured names.
Independent Mac checks passed both aliases' exact A and empty AAAA answers,
unknown subdomains, zone negatives and public DNS through the gateway and both
AdGuards over UDP/TCP; ordinary macOS lookups also returned the reserved addresses.
NAS load caused the first recovery attempt to time out before adding either
alias; the successful retry retained the same checks with a 15-second per-query
deadline. Neither DNS resolver was restarted.

### Discovery ownership and acceptance

Manual records, including `wiki` and `hass`, always take precedence.
`policy.json` records ownership and last-seen timestamps under `mdns_records`.
Later successful apply runs update changed addresses and remove discovered
records unseen for seven days. An empty or failed discovery aborts; it never
clears the zone. A missing device is not proof it has left the network.
Discovery only covers advertisements visible to this Mac and can miss sleeping
or isolated devices. The initial Mac command is a bounded preview/import. Automatic operation now
uses the NAS service described below; its scans perform refresh and expiry.

Apply retains the previous policy privately, uses the existing paired resolver
deployment and rollback checks, then writes the accepted desired policy.
Unchanged rules avoid resolver deployment. Private previews and snapshots live
under `build/wiki-private/`; the preview contains host addresses, not service
metadata. Review source changes and publish the updated wiki after a record
change. `just dns-test` exercises parsing, conflicts, manual ownership,
address changes, grace expiry and DNS answer validation without LAN access.

October 24 acceptance: the initial import added 31 discovered hostnames alongside
both manual aliases. All 33 names passed exact A, empty AAAA, unknown-subdomain,
zone-negative and public-resolution checks over UDP/TCP through each AdGuard
and the gateway. One host advertising multiple LAN addresses was skipped.
The NAS resolver was running and healthy after deployment. This establishes
name resolution, not application compatibility or every VLAN's discovery coverage.

## Automatic NAS discovery

`just dns-auto-deploy` installs or updates the separate `home-dns-discovery`
Compose project on the NAS. It starts on boot through `restart: unless-stopped`
and scans the trusted LAN about once a minute, independently of the Mac.
New advertisements are normally imported within one or two minutes; a full
DNS validation or recovery can take longer. Only advertisements visible on the
NAS trusted-LAN interface are eligible. It is not a DHCP/all-VLAN inventory.

The scanner uses host networking for mDNS and loopback access to NAS AdGuard.
It is non-root, drops all capabilities, has a read-only root filesystem, no
Docker socket, and no HTTP server or new administration port. The image
recreates source-file bytes to strip inherited QNAP ACLs; ordinary chmod alone
was insufficient. Deployment tests application and dependency imports as the
configured non-root user before starting the scanner. Source lives in
`dns/runtime/automatic`, credentials in `dns/config/automatic`, and learned
policy, health and recovery journal in `dns/backups/automatic-state`, relative
to the NAS application root. These paths fall inside existing DNS backup scope.
The dedicated `Household DNS Discovery` Home Assistant token is private and
also retained under ignored `build/wiki-private/` on the Mac. Its permission
comes from the provisioning account; it is not a DNS-only Home Assistant token.
The NAS password is the existing loopback-only resolver administration credential.
No SSH access key is copied to the scanner.

The scanner can use a separately provisioned QTS-local runtime account through
paired positive `DNS_DISCOVERY_UID=<id>` and `DNS_DISCOVERY_GID=<id>` entries in
`dns/runtime/.env`. With neither entry it retains the existing `DNS_UID` and
`DNS_GID` default; a partial or invalid override is refused. The resolver keeps
its existing identity. Deploy the updated scanner Compose file with the defaults
first. Provision and verify the account's access to the two scanner bind roots
in a separate, backed-up identity checkpoint before setting the override.
Deployment does not create accounts or change payload ownership.
With an override, it preserves the existing credential file, checks its hash
against the private controller input, and checks state access before replacing
the scanner. Status and policy reads use the selected scanner identity. Static
resolver deployment refuses to run with a selected scanner identity.

Updates change only AdGuard custom rules through authenticated APIs, secondary
then primary, without restarting either resolver. Manual aliases stay pinned.
Every changed generation is validated through both resolvers and the gateway
over UDP/TCP, including exact A, empty AAAA, local negatives and public
resolution.
Unknown-descendant NXDOMAIN checks apply only inside the owned `home.arpa`
zone outside delegated zones. Public certificate aliases override exact names.
Upstream DNS answers queries for their descendants.
Delegated AD records and negative responses retain their separate checks.
A failed update attempts to restore the prior rules on both. A durable pending
journal recovers interruption between writes. Unexpected custom rules, extra
rewrites or disabled filtering pause updates instead of overwriting drift.
Empty/failed scans preserve existing records; seven-day expiry requires a
successful scan. Service display names, TXT data and credentials are not logged.

Use `just dns-auto-status` to read last-scan health and counts, and
`just dns-check` to check the live runtime inventory rather than the initial
repository snapshot. `just dns-auto-stop` stops only discovery and retains
both resolvers and their last accepted names. `just dns-auto-deploy` resumes it.
The repository policy remains the initial seed plus an automatic-ownership
marker; runtime host churn does not modify Git files. Static deploy, one-shot
apply and manual primary rollback refuse to compete with automatic ownership.
For deliberate manual policy changes or recovery, stop the scanner first,
retain its runtime policy/journal, reconcile the accepted generation with both
resolver rule lists, then resume. Do not replay the older seed over learned
state or clear a pending journal merely to suppress an error.

October 24 automatic acceptance: the NAS scanner started healthy with 34 records.
A new synthetic Bonjour hostname advertised after startup appeared on both
AdGuards and the gateway in 70 seconds without a manual import. After its
accepted runtime generation completed, the synthetic record was removed and
all remaining DNS records plus negative/public checks passed over UDP/TCP.
Discovery was resumed; neither resolver was restarted for these updates.

## Cabin / Lehigh access

Lehigh's own gateway answers `homeassistant.cabindomain` with `192.168.8.137`.
On December 7, 2026, **300 Newark Cloud Gateway Max** enabled one native
**Forward Domain** policy for the whole `cabindomain` suffix to `192.168.8.1`
on DNS port 53. Newark's four existing household forwarders stayed active.
Wired queries to Newark's own gateway confirmed the expected cabin answers
and negatives. On December 9, a Newark DHCP client got the expected cabin HA
address through system DNS and both gateway transports, then reached cabin HA
by name. A capture on the Lehigh gateway's Site Magic interface confirmed that
the Newark forwarder sent the questions from `192.168.0.1` to `192.168.8.1`
and that the Lehigh gateway sent the expected replies over UDP and TCP.
[Pilot evidence](sites-validation.md#newark-dns-pilot) ·
[Newark DHCP acceptance](sites-validation.md#newark-dhcp-acceptance) ·
[Lehigh DNS receiver check](sites-validation.md#lehigh-dns-receiver-check)

To roll back, open the **Forward Domain** policies for **300 Newark Cloud
Gateway Max** in Safari and pause only `cabindomain` → `192.168.8.1`. From the
same wired Newark source, repeat the original checks against `192.168.1.1`
over UDP and TCP. Expect `NXDOMAIN` again for the cabin HA A and AAAA queries
and a fresh name under `cabindomain`. Verify Newark's wiki and auth answers,
public DNS, and pinned cabin HA HTTP. Recheck Lehigh's local HA and public
DNS/HTTPS using its normal client path.

<a id="lehigh-owner-published-name-test"></a>

On December 9, 2026, an initial temporary native Host (A) record under `cabindomain` with
a 15-second TTL tested owner publication. Newark's DHCP gateway returned
the new record over UDP and TCP through its existing forwarder. The Mac's
normal resolver still had a negative result during the test. Lehigh DNS briefly
refused both transports after provisioning, and the existing
`homeassistant.cabindomain` record stopped resolving during the test. Public
HTTPS continued to pass from the Lehigh monitor. The canary was removed
through the direct gateway session, restoring the original five DNS policy
rows. Newark's gateway and the Lehigh gateway, checked from its LAN, returned
the expected cabin HA address and `NXDOMAIN` for the canary on both
transports. Newark's shared acceptance checks passed after removal. The
Lehigh Home Assistant internal resolver retained an `NXDOMAIN` with a public
root SOA and about 26 minutes left on its TTL. Restarting only the Supervisor
DNS service cleared it, and cabin HA and public HTTPS returned HTTP 200 by
name from Lehigh. A retry of the same name hit a cached negative answer at
the Newark gateway with about 15 minutes left on its TTL.

The passing test used `canary-20261209-02.cabindomain` with a 15-second TTL
on **2117 Lehigh UDM**. At 4:26:30 p.m. Eastern, Lehigh's gateway returned
`192.168.8.137` over UDP and TCP. Only then did a Newark trusted DHCP Mac query
the name. Newark's existing forwarder returned the same address on both
transports, and the Mac's normal resolver returned it as well. The operator
removed the canary through the direct Lehigh gateway session and verified
that all five original DNS policies were back in place. By 4:27:31 p.m.,
Newark's gateway returned `NXDOMAIN` on both transports and macOS returned no
address. Lehigh's gateway and Home Assistant's internal resolver also returned
`NXDOMAIN` for the removed name after recovery.

Provisioning briefly interrupted Lehigh DNS during the approved test. All 24
sampled public HTTPS checks passed, and the observed default routes matched
before and after the test. A restart of only Lehigh's Supervisor DNS service
cleared its stale negative cache. Both named Home Assistant endpoints and
public HTTPS returned HTTP 200 from Lehigh. Newark passed all 31 required
shared checks. Use a fresh name for any repeat, and wait for the owner to
answer on both transports before the first consumer query.

On December 7, 2026, **2117 Lehigh UDM** enabled two native **Forward Domain**
policies, first `home.arpa` and then `home.rytim.com`. Both point to Newark NAS
AdGuard `192.168.1.66` on DNS port 53. The Lehigh DHCP client verified
Newark HA and wiki addresses, delegated AD SRV records, and private negatives
under `home.arpa`. It also verified the protected dashboard, auth, and
Jellyfin aliases under `home.rytim.com` through normal system DNS and
gateway queries over UDP and TCP. Each save missed one public DNS sample
on both transports. The follow-up DNS and verified HTTPS checks passed.
[Lehigh `home.arpa` evidence](sites-validation.md#lehigh-dns-pilot) ·
[Lehigh `home.rytim.com` evidence](sites-validation.md#lehigh-protected-name-dns-pilot)

On December 8, 2026, **2117 Lehigh UDM** added a second `home.arpa`
forwarder to Newark Home Assistant AdGuard `192.168.1.163:53`. The NAS
forwarder for `home.arpa` stayed active. The HA resolver logged fresh
production-zone questions from the Lehigh client's UDP checks. Client TCP checks passed and those questions
had no matching entries in the HA receiver log. During the later NAS-path
outage, HA answered fresh questions on both transports. Public DNS, HTTPS and
cabin HA passed all safety samples across that drill, the two-resolver outage,
and the IPv4 tunnel interruption.
[Second production forwarder evidence](sites-validation.md#lehigh-homearpa-second-forwarder)
[Failure drill evidence](sites-validation.md#lehigh-dns-and-tunnel-failure-drills)

A second `home.rytim.com` forwarder to `192.168.1.163:53` was added later on
December 8. Both NAS entries remain active. The tunnel capture showed HA
AdGuard answering protected-zone TCP queries and both Newark resolvers
answering the UDP control. Newark completed production DNS-01 renewal on
December 8 and checked the renewed certificate from Newark DHCP on December 9.
[Protected-domain batch evidence](sites-validation.md#lehigh-protected-dns-and-newark-listener-batch)
[Certificate renewal](household-identity.md#names-and-certificate-trust)

To roll back, open the **Forward Domain** policies for **2117 Lehigh UDM**
in Safari and pause only the rule being rolled back. From a Lehigh DHCP
client, run `just --no-dotenv site-acceptance lehigh controls` to verify
public DNS and HTTPS plus local HA DNS and HTTP. Query `192.168.8.1` over
UDP and TCP and check system resolution after any cached answers expire.

- To roll back the second `home.rytim.com` forwarder, pause the entry to
  `192.168.1.163` and verify the active NAS entry still serves protected A
  and empty AAAA answers and valid HTTPS. If both entries are paused, expect
  the pre-pilot `NXDOMAIN` results for the private protected names. Verify
  the Newark HA and wiki records under `home.arpa` still resolve and work by
  name.
- To roll back the second `home.arpa` forwarder, pause only the entry to
  `192.168.1.163`. Leave the entry to `192.168.1.66` active. Check Newark HA
  and wiki by name, exact A and AAAA responses, AD LDAP and Kerberos SRV,
  private negatives and the protected HTTPS names.

On December 8, a temporary `lehigh-dns-pilot.home.arpa` rule reached the Newark Home
Assistant AdGuard. Saving and pausing this narrow rule each interrupted
public and private DNS checks. The test rule is paused. Allow for a brief
DNS interruption when scheduling the next provisioning change, and keep
public DNS and local Home Assistant controls running through rollback.
[Second-resolver pilot evidence](sites-validation.md#lehigh-second-resolver-pilot)

On **300 Newark Cloud Gateway Max**, `Block Lehigh direct Newark add-on
ports` blocks IPv4 TCP from `192.168.8.0/24` in VPN to `192.168.1.163/32`
in Internal on destination ports `3000`, `4010`, `4100`, `5006`, `8099`, and
`27017`. For rollback, pause that named rule in Newark's Policy Table.
Check a fresh Lehigh connection to the raw dashboard, the protected HTTPS
entrance, and authenticated HA on 8123. The protected dashboard or
authenticated HA ingress is the normal Lehigh path.

Site Magic advertises Newark `192.168.1.0/24` and Lehigh `192.168.8.0/24`.
On October 24, a Newark-side probe reached Lehigh's gateway, and a DNS query
addressed to it returned the Newark wiki address. On December 6, a Lehigh-side
query addressed to Newark's gateway returned the same answers as Lehigh's
local resolver. These off-subnet DNS queries leave the responding resolver's
identity uncertain. Use a client on the destination's trusted LAN to verify
its DNS contract, then correlate the query at the receiving service to
attribute the forwarding path.

The NAS scanner accepts only Newark LAN addresses and listens on
`192.168.1.66`. Keep cabin Bonjour discovery local. If shared discovery is
needed later, first identify a persistent discovery source on the cabin LAN.
Preserve manual aliases, resolve duplicate names by site, and retain the
paused manual VPN peers and printer-network restrictions.

## HTTP service pilot

`grid-dashboard.home.arpa` is an explicit manual alias to `192.168.1.163`.
The separate `home-proxy` Home Assistant add-on binds only that IPv4 address
on port 80. Its Caddyfile accepts source addresses in `192.168.1.0/24`; the pilot
route matches `grid-dashboard.home.arpa` and proxies to `http://hass.home.arpa:3000`.
Additional explicit routes are maintained alongside it; the Git-host route is
documented separately in the [Git hosting guide](../../git-host/README.md).
Other sources receive 403; unknown hostnames receive 404. Forwarded client-IP
headers are not trusted for the source check. No wildcard DNS, HTTPS listener,
WAN forwarding or service-name discovery is introduced. Cabin/VPN clients are
outside this pilot's allowed subnet.

The original `http://hass.home.arpa:3000/` and HA ingress are unchanged. The NAS
wiki retains its separate static-only container and port-80 listener. No API
credentials or Docker access are granted to the proxy. Caddy forwards ordinary
HTTP and WebSocket upgrades; each future application's URL/redirect behavior
still requires acceptance testing.

Build and deploy only this proxy with:

```sh
just --justfile home-proxy/Justfile --working-directory home-proxy ha-addon
just --justfile home-proxy/Justfile --working-directory home-proxy deploy
```

The image build validates Caddy configuration. The current HA CLI discovers
new local add-ons through `ha store reload`; `ha apps reload` only lists apps.
Before DNS publication, test the hostname route using curl `--resolve`, then
check the normal URL, representative static assets, direct port-3000 access,
unknown-host rejection, and a request from outside the permitted subnet.

To add an explicit alias while preserving the current automatic inventory:

```sh
just usenet dns set-record --name grid-dashboard.home.arpa --address 192.168.1.163
```

This command pauses only the scanner, locks its worker state, recovers any known
pending transaction, refuses unreviewed rule drift, and saves `manual-before-*.json` under
its private state directory. It preserves all runtime learned records and
updates both resolvers through the existing transactional reconciler. Every
name, local negative and public control is checked over UDP/TCP through both
resolvers and the gateway before accepting the generation. The scanner resumes
on success or failure; neither resolver restarts. The explicit seed edit is
saved locally only after remote success. A discovered name cannot be silently
converted to a manual alias. Retain the transaction log under `build/wiki-private/`.

Rollback can simply stop `local_home_proxy` through the HA add-on UI and use
port 3000; a retained DNS alias then points at a closed port. To remove an alias,
pause discovery and reconcile only that record against the current runtime
policy and both rule lists, retaining learned names and pending recovery state.
Do not restore the old seed or an entire older runtime policy over newer names.
The proxy has no mutable application state: rebuild it from source after HA
replacement. The repository add-on backup now includes it automatically; include
it explicitly when manually selecting add-ons for native HA backups.

October 24 HTTP acceptance: the proxy returned 200 for dashboard HTML, all 25
referenced CSS/JavaScript assets and a read-only thermostat request. HTML and
static asset bytes matched direct port-3000 access, including query strings.
An unknown hostname returned 404. The SSH add-on's internal-bridge request
returned 403 even with a forged LAN `X-Forwarded-For` header. Supervisor reported
the proxy started with automatic boot; NAS wiki HTTP access remained healthy.
No lighting, playback, printing or thermostat writes were used as smoke tests.
These checks do not establish cabin/VPN access or an external WAN probe.

The explicit alias transaction passed every retained record, empty AAAA, local
negative and public control over UDP/TCP through both AdGuards and the gateway.
Ordinary Mac DNS resolution then opened `http://grid-dashboard.home.arpa/`
with HTTP 200. An in-flight scanner journal was recovered through the existing
reconciler before the alias was added; learned names were retained. Discovery
was resumed, and neither resolver restarted. Private transaction evidence is in
`build/wiki-private/dns-manual-1792863833727302000.log`.

### Additional service routes

The [service hostname inventory](service-hostnames.md) records the October 24
expansion to eleven web-service aliases. All point to the same LAN-only proxy;
NAS and cloud upstreams keep their existing listeners and authentication.
`ha.home.arpa` is deliberately absent. Run `home-proxy/verify.py` using the
repository Python runtime, then repeat with `--dns` after publishing aliases.
For a route-specific rollback, remove only its Caddy handle and rebuild the
proxy; leave other service handles and the live DNS inventory intact. The
original host-and-port address remains the recovery path.
