# Web service hostnames

Browser additions: `grid-dashboard`, `printer`, `tinyurl` and `wiki` beneath
`home.rytim.com` use HTTPS and Ryan-only Authelia MFA through the HA proxy.
Their `.home.arpa` names and direct ports below retain compatibility access.
See [household identity](household-identity.md#standalone-browser-entrances) for
client exceptions and supported HA/Plex/Seerr integration limits.

The October 24, 2026 deployment established the Newark baseline. The web
proxy binds `192.168.1.163:80` and `:443`. Use `hass.home.arpa:8123` for Home
Assistant. `ha.home.arpa` remains deferred.

## Shared proxy access

Since December 7, 2026, the deployed proxy accepts Lehigh `192.168.8.0/24` and
Newark `192.168.1.0/24` on shared routes. It checks the direct connection peer.
Shared routes include the canonical HTTPS entrances, their HTTP redirects,
and native HTTP for Jellyfin, Moonfin, Plex and Seerr. They retain native
login, Authelia MFA and group grants, TLS and upstream origins.

The HTTP Grid Dashboard, printer, TinyURL and both `go` aliases remain
Newark-only at the proxy. The raw add-on ports `3000`, `8099` and `4100` keep
their existing host and routing rules and bypass the proxy's authentication. Normal
remote dashboard use goes through protected HTTPS or authenticated HA
ingress. The static `wiki.home.arpa` route is served by the NAS.

### December 7 proxy checks

Deployment was scoped to `home-proxy`. A read-only bundle of the exact
previous add-on was verified for rollback.

| Source | Verified result |
| --- | --- |
| Newark wired NAS, before and after | With valid TLS, dashboard redirected to `https://auth.home.rytim.com` with 302, auth returned 200, and Jellyfin `/Users/Me` returned its native 401. Legacy Dashboard HTTP returned 200. |
| Lehigh, canonical names pinned to `192.168.1.163` with TLS verification | Auth returned 200. Dashboard, wiki, catalog, Radarr and SABnzbd returned 302 to `https://auth.home.rytim.com`. Jellyfin returned its native 401. An unknown HTTPS host returned 404. |
| Lehigh, normal `home.arpa` DNS | Dashboard, printer and TinyURL HTTP aliases returned 403. |
| Excluded Supervisor peer | A request with a forged Lehigh forwarding header returned 403. |

After Lehigh enabled private `home.rytim.com` forwarding, normal client DNS
and TLS validation passed. Auth returned 200. Dashboard, wiki, catalog, Radarr
and SABnzbd returned 302 to `https://auth.home.rytim.com`, and Jellyfin
`/Users/Me` returned 401. The legacy Dashboard, printer and TinyURL HTTP
aliases again returned 403. Safari opened the canonical Dashboard URL and
reached Authelia's Sign in page. Interactive MFA, signed-in workflows and
playback remain to be verified.

For rollback, remove `SMARTHOME_PROXY_ADDITIONAL_LAN` from the add-on manifest's
`environment` map and redeploy only `home-proxy`. Verify that Newark's routes
work and a Lehigh client receives 403. The scoped deployment command is
`just --justfile home-proxy/Justfile --working-directory home-proxy deploy`.

## Home proxy Caddy image

The [home-proxy Dockerfile](../../home-proxy/Dockerfile) pins Caddy
2.11.9 Alpine by the Docker Official Image index digest. The index covers
Linux amd64 and arm64. This patch includes Caddy's fix for an upstream
connection mix-up on routes that use both `forward_auth` and `reverse_proxy`,
as the protected browser routes do.
[Caddy advisory](https://github.com/caddyserver/caddy/security/advisories/GHSA-6365-7ppr-5r92)

Before an approved Newark rollout, retain a verified copy of the deployed
`home-proxy` add-on bundle. If ordinary route or sign-in checks regress, restore
that bundle and rebuild only `home-proxy`, then repeat the Newark and Lehigh
checks above. The NAS wiki runtime has its own image lifecycle.

## Explicit mappings

The proxied names have exact A records pointing to **192.168.1.163**, even
when the upstream is on the NAS or cloud VPN. `wiki.home.arpa` keeps its existing
NAS address and isolated static server. `hass.home.arpa` remains the host alias.

| Browser hostname | Upstream reachable from home | Entry path / routing requirement | Inventory evidence |
| --- | --- | --- | --- |
| `jellyfin.home.rytim.com` | `http://192.168.1.66:8096` | Publicly trusted HTTPS; preserve paths and streaming APIs; Moonfin is `/Moonfin/Web/` | AD-backed Jellyfin login verified; no Authelia redirect gate on native playback APIs |
| `jellyfin.home.arpa` | `http://192.168.1.66:8096` | Retained HTTP native-client/compatibility entrance; preserve all paths | NAS container running/healthy; `/` returned 302 |
| `moonfin.home.arpa` | `http://192.168.1.66:8096` | Redirect only `/` to `/Moonfin/Web/` on the same hostname; proxy every other path unchanged | Moonfin Web returned 200; same Jellyfin container |
| `plex.home.arpa` | `http://192.168.1.66:32400` | Redirect only `/` to `/web/`; preserve other paths | Native NAS listener; `/web/` returned 302 to its web client |
| `seerr.home.arpa` | `http://10.77.0.1:15055` | Existing private Seerr proxy, with its login and API-key restrictions | Cloud container healthy; 307 to login |
| `radarr.home.rytim.com` | `http://10.77.0.1:19696` | Root redirect to `/radarr/`; preserve that prefix; reject paths outside it | Active cloud Radarr healthy; public TLS and anonymous SSO redirect verified |
| `sonarr.home.rytim.com` | `http://10.77.0.1:19696` | Root redirect to `/sonarr/`; preserve that prefix; reject paths outside it | Active cloud Sonarr healthy; public TLS and anonymous SSO redirect verified |
| `prowlarr.home.rytim.com` | `http://10.77.0.1:19696` | Preserve paths, but deny the sibling `/radarr` and `/sonarr` routes on this hostname | Cloud container healthy; public TLS and anonymous SSO redirect verified |
| `sabnzbd.home.rytim.com` | `http://10.77.0.1:18080` | Existing authenticated private proxy | Cloud container healthy; public TLS and anonymous SSO redirect verified |
| `catalog.home.rytim.com` | `http://192.168.1.66:1337` | Owner-only Authelia MFA and native OAuth; old HTTP name redirects | Anonymous SSO redirect verified; user confirmed OAuth and operator actions October 25 (see household identity) |
| `printer.home.arpa` | `http://hass.home.arpa:8099` | Preserve `/bb` entry redirect and all service paths | HA add-on started; root returned 302 to `/bb` |
| `tinyurl.home.arpa` | `http://hass.home.arpa:4100` | Preserve UI and short-link paths | HA add-on started; HTTP 200 |

Home Assistant itself needs a separate trusted-proxy change and acceptance.
The old Arr HTTP names redirect to the same service beneath `home.rytim.com`.
The HTTPS Arr routes require Authelia MFA and membership in `arr-users`. The numeric
cloud gateway retains its Basic recovery login. App-to-app API keys remain
unchanged; Prowlarr now uses External authentication behind the gateway.
Seerr retains its login and API-key restrictions. Its numeric upstream Host must
be preserved because the existing cloud gateway matches `10.77.0.1:15055`.

## TinyURL short name

`http://go/<slug>` redirects with HTTP 302 to
`http://tinyurl.home.arpa/<slug>`, preserving the full path and query string.
DNS resolves the hostname; the `home-proxy` route performs the URL redirect.
The destination then resolves the existing saved short link normally.

The gateway owns two explicit Host (A) records, `go` and `go.localdomain`,
pointing at `192.168.1.163`. `localdomain` is the existing Default network's
DHCP search suffix; both bare and suffixed HTTP Host values are accepted.
These records live in UniFi **Settings → Policy Engine → DNS Records**,
separately from the AdGuard `home.arpa` inventory. They require gateway DNS;
direct AdGuard or public/encrypted DNS clients do not receive these aliases.
The shortcut keeps its explicit Newark trusted-LAN source restriction.

Use the explicit `http://go/` prefix to avoid address-bar search ambiguity.
This does not change generated QR/link URLs or the HTTPS administration entrance.
After configuring DNS, run the proxy `verify --dns` recipe and check both names'
A and AAAA responses through `192.168.1.1` over UDP/TCP. Confirm normal system
resolution and a synthetic path/query redirect, then recheck `home.arpa` local
negative answers. No real saved links need to be opened for acceptance.

For rollback, pause only the two `go` DNS records and remove the `@go` handle
from `home-proxy/Caddyfile`, then redeploy only that add-on. Keep the existing
TinyURL record, dual domain forwarders, DHCP settings and other proxy routes.
After gateway replacement, recreate these native records from this runbook;
replaying the AdGuard policy alone does not restore them.

October 24, 2026 acceptance: both records returned exactly `192.168.1.163` for
A and empty AAAA over UDP/TCP. Normal Mac resolution preserved the synthetic
slug and encoded query, and following `http://go/` reached TinyURL with HTTP 200.
The non-LAN SSH add-on source received 403 even with a forged LAN forwarding
header. All 45 proxy route checks and the gateway's full retained-record,
local-negative and public-resolution contract passed. No saved link mappings
were changed or opened.

The gateway's record provisioning briefly interrupted DNS. Home Assistant's
internal resolver then retained NXDOMAIN for `hass.home.arpa`, while the gateway
and both AdGuards returned the correct address. Restarting only `ha dns` cleared
that stale cache, after which the dashboard, printer and TinyURL routes passed.
For this symptom, compare the internal resolver (`172.30.32.3`) with the gateway
and both backends before applying that recovery; do not reset DNS configuration
or restart healthy applications.

## Two distinctions that affect the names

**Active Arr services are on the cloud host, not the NAS.** Their application
ports are loopback-only: Radarr 7878, Sonarr 8989, Prowlarr 9696 and SABnzbd 8080.
Keep using the accepted VPN-facing authenticated proxies above; do not publish
the raw backend ports. There is also a running Radarr add-on on Home Assistant
at port 7878. Its login responds, but this inventory does not establish its
purpose or authorize retiring it. Reserve `radarr-ha.home.arpa` for that instance
if it still needs a separate bookmark. The unqualified `radarr` name should go
to the active cloud acquisition service.

**Moonfin Web is a Jellyfin plugin/client entry point.** It is not another
container or port. Both names reach the same Jellyfin account system;
browsers may keep separate sessions for the two origins. For normal single-origin browser access, use
`https://jellyfin.home.rytim.com/Moonfin/Web/`. The old HTTP names retain their
existing compatibility routes; they have not been changed into redirects. Native Moonfin clients should use the Jellyfin
server root, not `/Moonfin/Web/`. No Seerr authentication mode migration is needed.

## Existing names and separate work

| Name | Destination / current role |
| --- | --- |
| `grid-dashboard.home.arpa` | Existing proxy to `hass.home.arpa:3000`; HTTP 200 |
| `wiki.home.arpa` | Existing NAS static server on port 80; HTTP 200 |
| `hass.home.arpa` | HA host alias; direct services retain their ports |
| `git.home.arpa` | Redirect to `https://git.home.rytim.com`, whose proxy reaches NAS port 3003; native Forgejo OIDC link and fresh sign-in passed |
| `git-ssh.home.arpa` | Separate Git-hosting rollout: NAS SSH service on port 2222, not an HTTP proxy route |

See [household identity](household-identity.md) for dated Git sign-in acceptance
and [Git hosting](../../git-host/README.md) for its separate backup scope.

## Defer or keep existing access

| Service | Observed state / port | Recommendation |
| --- | --- | --- |
| HA Radarr | Started; `192.168.1.163:7878`, login 302 | Optional `radarr-ha.home.arpa`; never confuse it with the cloud owner |
| Sonos API | Started; `hass.home.arpa:5006`; `/sonos/zones` returned 200 | Optional `sonos-api.home.arpa`; an API, not a separate household UI |
| Snapshot service | Started; `hass.home.arpa:4010`; `/healthz` returned 200 | Keep direct/internal access unless a named API endpoint is useful |
| QTS NAS administration | Native HTTP 8080 returned 200; HTTPS listener 443 | Defer `nas-admin.home.arpa` until HTTPS/backend certificate handling is reviewed |
| HA UniFi application | Started; HTTPS 8443, plus device/portal ports | Defer `unifi-ha.home.arpa`; the active gateway controller is a different service |
| HA AdGuard, Z-Wave JS, ESPHome, Tailscale, Terminal & SSH, Piper | Started with HA ingress; several ports unpublished/dynamic | Keep HA ingress; do not bypass its authentication with direct proxy routes |
| NAS AdGuard administration | Resolver healthy; admin bound to `127.0.0.1:3001` | Keep loopback administration and dedicated SSH access |
| Filex | Cloud service running; existing pinned SSH tunnel at `127.0.0.1:15213` | Keep the tunnel and certificate trust; no new LAN route |
| Whisparr | HA add-on stopped; configured port 6969 | No live alias or start action proposed |
| Node Sonos HTTP API | Stopped; retained port 5005 | No alias; active service is Sonos API on 5006 |
| Matter Server / SONOFF flasher | Stopped | No live aliases |
| MongoDB, MQTT, Whisper, multiprotocol, SFTP, SSH, SMB/NFS, iperf, DNS | Data/discovery/device protocols or background services | Outside HTTP hostname routing |

No running Lidarr, Readarr or Bazarr container/add-on was found on the inventoried
NAS, HA or cloud host. Do not create aliases to assumed default ports.

## Routing and recovery requirements

1. Add one explicit hostname route and test with `curl --resolve` before DNS.
   Use Caddy's host/port upstream plus explicit path matchers; a table entry with
   a URL prefix is not a literal `reverse_proxy` upstream containing that path.
2. Preserve the current Arr `/radarr` and `/sonarr` base URLs. Their friendly
   entry URLs will show those paths after the root redirect. Removing the paths
   is a separate application/base-URL and cloud-gateway migration; blindly
   prepending or stripping prefixes can break assets, API requests and redirects.
3. For Jellyfin/Moonfin, retain `192.168.1.163` as the exact known proxy and
   preserve WebSockets, streaming/range requests and original paths. Keep
   URL-bearing access/error logs disabled on the media proxy: Jellyfin can put credentials
   in query strings. Do not copy media responses or playback URLs into Git.
4. For Home Assistant, enable forwarded-client handling and trust only the
   verified proxy source address. Do not trust an entire LAN just for this alias.
5. Verify login/logout, redirects that retain the friendly origin, static assets,
   WebSockets where used, and representative user-approved playback. TinyURL's
   generated public links and Jellyfin's Seerr menu link need separate review;
   existing saved client/server addresses are not automatically rewritten.
6. Publish exact DNS records through the existing manual-record transaction,
   preserving current discovered records and authentication boundaries. Verify
   A/AAAA/local negatives through both resolvers and the gateway, then normal
   browser access. Keep direct ports, HA ingress, and numeric recovery available.

Initial simultaneous NAS probes timed out for Jellyfin, Moonfin, catalog and
wiki during other NAS work. Sequential bounded rechecks succeeded (302/200/200/200),
and the corresponding containers reported healthy. This is point-in-time reachability,
not a load test, playback test or proof that every VLAN can access these services.

Evidence: selected HA add-on metadata, NAS/container listener metadata, cloud
container status/bindings, and unauthenticated HTTP status/redirect probes.
Response bodies were discarded; no content catalogs or queue items were read.
Private raw operational evidence remains under ignored `build/service-inventory/`.

References: [DNS and proxy operations](home-dns.md),
[private cloud interfaces](../../usenet-infra/docs/lan-ui.md),
[Jellyfin/Moonfin deployment](../../usenet-infra/docs/jellyfin-trial.md),
[Jellyfin reverse proxy requirements](https://jellyfin.org/docs/general/post-install/networking/reverse-proxy/),
[HA HTTP proxy requirements](https://www.home-assistant.io/integrations/http/),
[Radarr URL Base](https://wiki.servarr.com/radarr/settings).

## October 24 rollout acceptance

- Eleven exact DNS aliases were accepted through the paired-resolver transaction.
  Every retained name, empty AAAA, local negative and public control passed over
  UDP/TCP through both AdGuards and the gateway. Resolver services stayed running.
  `ha.home.arpa` returned NXDOMAIN from all three DNS paths.
- The proxy image validated its Caddyfile during build. All 30 route checks
  passed before DNS publication, including unchanged dashboard/Git routes,
  unknown/deferred-host 404s, redirects, public client pages and login gates.
- Every new route rejected the SSH add-on's non-LAN source with 403, including
  a forged LAN `X-Forwarded-For` header. The listener remains bound to the exact
  LAN IPv4 address; no firewall or WAN forwarding changes were made.
- All twelve tested direct endpoints retained their prior responses. Arr
  sibling-path requests returned 404. Invalid Basic Auth remained rejected.
  Seerr's unauthenticated user endpoint returned 401 and API-key headers 403.
  Its existing request-only local account logged in with unchanged permissions;
  logout invalidated the test session (403 on reuse). Plex OAuth was not repeated.
- Jellyfin/Moonfin login, authenticated profile lookup and logout passed.
  Only the exact proxy address was added to Jellyfin KnownProxies; remote
  access and automatic port mapping stayed disabled. Public web bytes matched
  direct access, including each upstream's range behavior. Authenticated
  WebSocket upgrades passed through both Jellyfin and Moonfin hostnames. Three
  Jellyfin and one Moonfin referenced JS/CSS assets were byte-identical through
  normal DNS and direct access.

Private operational evidence is in ignored `build/service-rollout/`. No content
catalogs, downloads, printing or playback were invoked. This does not establish
a full browser login matrix, media transcoding or playback for every client.
