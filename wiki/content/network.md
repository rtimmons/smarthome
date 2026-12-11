# Network and local names

The repository distinguishes `SITE=newark` (the default) from `SITE=lehigh`
(the cabin). Site selection binds a controller to its own credential; the
Lehigh UniFi launcher is read-only until a separately approved write rollout.
It does not change DNS, Site Magic or an already running MCP connector.
See [multiple sites](../../docs/operations/sites.md).

The [HTTPS wiki](https://wiki.home.rytim.com/) uses Ryan’s Authelia MFA. The HTTP entrances below remain available for LAN compatibility and recovery. These retained paths mean browser SSO is not universal network enforcement.

The Newark Cloud Gateway Max at `192.168.1.1` provides routing and UniFi management.
The USG and Cloud Key are retired and disconnected; their configurations and
encrypted backups remain available for rollback.

[Choose the right sign-in](#which-sign-in-should-i-use) · [Several services are down](#when-several-sign-ins-fail)

## Find this guide

Open [the authenticated HTTPS wiki](https://wiki.home.rytim.com/).
For LAN compatibility or SSO recovery, use `http://wiki.home.arpa/`.
If DNS fails, use [the NAS address](http://192.168.1.66/).
The [original port-8090 entrance](http://192.168.1.66:8090/) also works. The wiki
HTTP compatibility entrance is unauthenticated on the trusted home network;
the HTTPS entrance above requires Authelia MFA. Linked services have their own
authentication boundaries. There is no public wiki listener.
For name, routing or login failures, [check DNS and access](#check-dns-and-access).

## DNS design

A device on either trusted LAN normally gets its local gateway as DNS through
DHCP. Site Magic carries private queries and connections between the Default
LANs (`192.168.1.0/24` and `192.168.8.0/24`). Each site keeps its own
Internet exit. The [site access paths](../../docs/operations/sites.md#access-paths)
give the registered Home Assistant addresses and ports.

![Newark clients ask the Newark gateway, which forwards cabindomain to the Lehigh gateway. Lehigh clients ask their own gateway. Both gateways forward home.arpa and home.rytim.com to the Newark AdGuard pair.](wiki-diagram:private-dns-paths)

- **`cabindomain` belongs to Lehigh.** Its gateway (`192.168.8.1`) answers
  for cabin HA. Newark's gateway (`192.168.1.1`) forwards that whole suffix
  to Lehigh over Site Magic.
- **`home.arpa` and `home.rytim.com` belong to Newark's AdGuard pair.** Both
  gateways forward each suffix to AdGuard on Home Assistant
  (`192.168.1.163`) and AdGuard on the NAS (`192.168.1.66`). The pair
  serves `hass.home.arpa`, `wiki.home.arpa`, the protected HTTPS aliases
  and local negative answers. It delegates `ad.home.arpa` to Samba for
  directory discovery. The duplicate native wiki record stays paused.
  Default keeps native ad blocking on, with category filtering and Safe Search off.

Newark's local-zone failover passed in October. The December 8 Lehigh drill
validated `home.arpa` with one resolver down, both unavailable and a tunnel
interruption. Lehigh HA and public DNS and HTTPS passed the safety checks.
See the [generated DNS policy](wiki-reference:network) and
[dated drill results](../../docs/operations/sites-validation.md#lehigh-dns-and-tunnel-failure-drills).

### Check DNS and access

1. **A name is missing or wrong.** Confirm trusted Wi-Fi and compare the
   ordinary client lookup with explicit UDP and TCP queries to its own
   gateway. A reachable address or a successful direct gateway query can
   coexist with a stale negative in the client cache. A query addressed to
   an off-subnet gateway alone cannot identify which resolver replied.
   See [DNS checks and receiver evidence](../../docs/operations/home-dns.md#cabin-lehigh-access).
2. **The name resolves but the page will not open.** Compare local HA and
   public HTTPS with the intended service. If only cross-site targets fail,
   check the [site route and tunnel](../../docs/operations/sites.md#access-paths).
   [Direct NAS HTTP](http://192.168.1.66/) bypasses DNS and the HA proxy
   when the NAS is reachable. Use each site's trusted LAN for direct HA
   administration.
3. **The browser flags the certificate.** Check the resolved address and
   [certificate trust](../../docs/operations/household-identity.md#names-and-certificate-trust)
   before entering credentials. A TLS-verified redirect to Authelia on an
   MFA route shows that the proxy is reachable. A blocked path can still be
   a [LAN scope restriction](../../docs/operations/service-hostnames.md#shared-proxy-access).
4. **The app opens but sign-in fails.** Follow the
   [app's own sign-in path](#which-sign-in-should-i-use). If Forgejo reaches
   the code form but returns 403, check the
   [Authelia OTP response](#forgejo-otp-checks).

### Verify a new cabin name

The [December 9 owner-publication test](../../docs/operations/home-dns.md#lehigh-owner-published-name-test)
showed why a consumer gateway check alone is insufficient. The first temporary
`cabindomain` record gave Newark's gateway the expected address on UDP and
TCP while the Mac's ordinary resolver still returned no address.

1. For an approved repeat, use a fresh temporary name. Wait for the Lehigh
   owner gateway to return the exact address on UDP and TCP before the first
   consumer query.
2. From a Newark trusted DHCP client, require the same exact answer via
   its gateway over UDP and TCP, then via ordinary system resolution. Reusing
   a name can hit a cached `NXDOMAIN` at the gateway or client.
3. Remove the exact test record and verify the original policies. Once the
   cached positive expires, require `NXDOMAIN` over UDP and TCP at each
   site's gateway and no address in the consumer's ordinary lookup.
   Recheck both named HA endpoints, local DNS and public DNS and HTTPS.
   Compare the default routes before and after.
4. If the gateways are correct but Lehigh HA still has an old public-root
   negative for its local HA name, follow the [Supervisor DNS recovery branch](../../docs/operations/home-dns.md#lehigh-owner-published-name-test).
   The December 9 check recovered after restarting only Lehigh's
   Supervisor DNS service.

## Named web services

On both trusted LANs, shared HTTPS names resolve to the Home HTTP Proxy
on Newark HA (`192.168.1.163:443`). The proxy terminates TLS and checks the
connecting network. Forward-auth routes ask Authelia before delivering
the app, while services such as Forgejo and Jellyfin handle sign-in in
their own application. The wiki's protected route forwards to static
files on the NAS. Its LAN HTTP entrances go straight to the NAS.

Both trusted LANs can open [Grid Dashboard](https://grid-dashboard.home.rytim.com/)
with Authelia MFA. It controls Newark. Its DNS alias points to the Home HTTP
Proxy on Newark Home Assistant. The HTTP kiosk route remains Newark-only.
For [direct access and recovery](dashboard.md), use the Newark LAN.
See [shared proxy access](../../docs/operations/service-hostnames.md#shared-proxy-access).

See [proxy operation and recovery](../../docs/operations/home-dns.md#http-service-pilot).

For a saved TinyURL slug, use `http://go/<slug>` on the Newark trusted LAN.
The gateway resolves `go` (also `go.localdomain`), and the proxy redirects to
the same path at `tinyurl.home.arpa`. Use the explicit `http://` prefix;
public or encrypted DNS overrides may bypass the household shortcut. See
[short-name setup and recovery](../../docs/operations/service-hostnames.md#tinyurl-short-name).

## Household sign-in rollout

### Which sign-in should I use?

- **[Forgejo](https://git.home.rytim.com/)** uses Authelia through OpenID Connect
  (OIDC). Choose the existing linked account. You need `git-users` and
  multi-factor authentication (MFA). To save the same permissions for seven
  days, select **Remember Consent** on the Household Git screen.
  [Check remembered consent](../../docs/operations/household-identity.md#remember-forgejo-consent).
  For a failed code prompt, follow the
  [OTP checks](#forgejo-otp-checks).
  Git over SSH still uses repository keys.
- **[Radarr](https://radarr.home.rytim.com/radarr/), [Sonarr](https://sonarr.home.rytim.com/sonarr/),
  [Prowlarr](https://prowlarr.home.rytim.com/) and [SABnzbd](https://sabnzbd.home.rytim.com/)**
  require `arr-users` and MFA. Newark's proxy asks Authelia to authorize
  each request (forward-auth). If only these apps fail after sign-in, check
  the [cloud gateway](../../docs/operations/household-identity.md#arr-browser-gateway).
  It uses a separate machine credential. Internal clients keep their API keys.
- **Dashboard, [Printer](https://printer.home.rytim.com/),
  [TinyURL](https://tinyurl.home.rytim.com/) and this wiki** require Ryan's
  MFA on HTTPS. [Catalog](https://catalog.home.rytim.com/) adds its own OAuth
  check before showing operator actions. [Home Assistant](index.md#home-assistant-by-site)
  and its sidebar apps use the selected site's own login.
- **NAS files** use your household domain account over SMB. If one share
  fails, check [group and share permissions](../../docs/operations/household-identity.md#directory-grants-and-account-ownership).
  Check domain trust if every share fails.
- **[Jellyfin](https://jellyfin.home.rytim.com/) and [Moonfin](https://jellyfin.home.rytim.com/Moonfin/Web/)**
  use Ryan's existing Jellyfin profile and directory password. Check the
  [profile link](../../docs/operations/household-identity.md#jellyfin-and-moonfin-directory-login-october-24-2026)
  and keep the original account. [Plex](http://plex.home.arpa/) and
  [Seerr](http://seerr.home.arpa/) retain Plex sign-in. Moonfin requests
  use a separate [restricted Seerr account](../../usenet-infra/docs/seerr.md).

### Forgejo OTP checks

In the pinned Authelia 4.39.28, a plain-text `403 Forbidden` on
`POST /api/secondfactor/totp` means the first-factor session check failed
before the code was validated. A JSON 403 with `status: KO` and the
authentication-failed message came from the TOTP handler. Match it to the
server error at the same time. If you receive 429, wait for `Retry-After`.
The cause of the intermittent December 11 Safari session loss is unknown.
Use the [Forgejo sign-in runbook](../../docs/operations/household-identity.md#forgejo-sign-in-stops-at-the-authelia-otp-form)
for a fresh sign-in and the response metadata to record.

### When several sign-ins fail

Newark hosts Active Directory (AD) and [Authelia](https://auth.home.rytim.com/).
Authelia and Jellyfin each have a separate read-only directory account.
Both check the server certificate over encrypted LDAP (LDAPS). QNAP checks
domain membership independently of the browser.

![Browsers use OIDC or forward-auth with Authelia MFA. SMB clients use QNAP. Both paths depend on Samba AD. Keep local administrator access if AD fails.](wiki-diagram:household-sign-in)

1. **Name or certificate error.** Check the [site's private DNS](../../docs/operations/home-dns.md#cabin-lehigh-access)
   and [HTTPS certificate](../../docs/operations/household-identity.md#names-and-certificate-trust)
   before entering a password. If DNS is down, open the
   [direct NAS wiki](http://192.168.1.66/) on the trusted LAN.
2. **SMB and browser logins both fail.** Keep a local HA or NAS administrator
   session open. Follow the [directory outage checks](../../docs/operations/household-identity.md#if-directory-backed-sign-in-fails)
   for Newark's directory route, LDAP and Kerberos discovery, LDAPS and NAS
   trust. Leave the retired NAS directory stopped.

The [December 11, 2026 inventory](../../docs/operations/household-identity.md#sign-in-inventory-december-11-2026)
and [isolated restore](../../docs/operations/household-identity.md#december-11-2026-recovery-check)
document the verified paths. [Client acceptance](../../docs/operations/household-identity.md#acceptance-still-needed)
remains open, including native SMB access and denial from both sites.
See [service hostnames](../../docs/operations/service-hostnames.md) for retained
LAN routes and [Maintenance](maintenance.md#recover-household-sign-in) for recovery.

## Restricted printing and recovery

`sintheta-printer` permits discovery and the Home Assistant print endpoint,
while blocking Internet, unrelated LAN/gateway access and peer clients. On an
iPhone, temporarily turn cellular data off if a local request fails, then
restore it after testing. `sintheta-iot` is a compatibility Wi-Fi name on the
trusted LAN, not a separate security boundary.

The October 22 acceptance included leases, reservations, a physical test print,
printer restrictions, Apple TV Remote, AirPlay, Sonos and cloud-app sign-ins.
Site Magic connects only the Newark and Lehigh Default LANs; the cloud VPN uses
SHA-256. Intrusion detection is Notify-only on Default, excluding printer.
Current radio and Sonos tuning is preserved.

For help, use [network setup](../../docs/operations/unifi-network-setup.md),
[SSH access](../../docs/operations/unifi-ssh-access.md),
[Bonjour troubleshooting](../../docs/operations/unifi-apple-tv-remote.md) or
[accepted changes and rollback](../../docs/operations/unifi-post-migration.md).
SSH is verified on the Max, both APs and switch; printer and external WAN access
remain blocked. The acceptance record lists test limits and recovery steps.

## Discover device names

The NAS discovers Bonjour hostnames automatically about once a minute and
maintains matching `.home.arpa` names on both resolvers, even while the Mac is
off. New names normally appear within one or two minutes. Existing manual
aliases win over discovered names; learned names missing for seven days expire.
Only unambiguous Newark trusted-LAN IPv4 addresses are imported.

Ryan's laptop has two reserved addresses: `ryan-laptop-wifi.home.arpa` resolves
to `192.168.1.72`, and `ryan-laptop-ethernet.home.arpa` to `192.168.1.109` through
the CalDigit adapter. These manual names remain pinned when an interface is
disconnected. Its shared Bonjour hostname can advertise both addresses and is
therefore skipped by discovery. See [laptop interface aliases](../../docs/operations/home-dns.md#laptop-interface-aliases).

Automatic hostname discovery covers Newark. Cabin Bonjour stays local.
See [Lehigh access and DNS results](../../docs/operations/home-dns.md#cabin-lehigh-access)
for the routed private names.

`just dns-auto-status` reports the last scan. `just dns-check` validates the
live inventory. `just dns-auto-deploy` installs/updates the scanner and
`just dns-auto-stop` pauses discovery without stopping DNS. Updates use the
resolver APIs without restarts. See
[automatic NAS discovery](../../docs/operations/home-dns.md#automatic-nas-discovery)
for ownership, recovery and credentials.
