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

## DNS design

Newark clients use the gateway for DNS. It automatically forwards `home.arpa` to either
Home Assistant or NAS AdGuard; both remain running and required. AdGuard owns
`wiki.home.arpa`, `hass.home.arpa`, and imported Bonjour hostnames, and answers unknown local names locally. The duplicate native
wiki record stays paused. Native ad blocking remains enabled, with category
filtering and Safe Search off.

Choose [Home Assistant by site](index.md#home-assistant-by-site). Each link
uses that site's registered name and HTTP port. If DNS fails, check the
[site access paths](../../docs/operations/sites.md#access-paths) before signing in.

October 22 checks passed during either resolver outage and after recovery.
With both unavailable, private names failed closed without appearing in the
WAN DNS capture. Public DNS and ad blocking continued working. See the
[generated DNS policy](wiki-reference:network) and [DNS recovery](../../docs/operations/home-dns.md).

## Named web services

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
  multi-factor authentication (MFA). For a failed code prompt, follow the
  [OTP checks](../../docs/operations/household-identity.md#forgejo-sign-in-stops-at-the-authelia-otp-form).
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

Automatic hostname discovery covers Newark. On December 6, the Lehigh
resolver returned the cabin HA address for `homeassistant.cabindomain` and
`NXDOMAIN` for both Newark HA and wiki names. That test preceded the
December 7 forwarding changes. Use each site's trusted LAN for administration. [Lehigh access and DNS results](../../docs/operations/home-dns.md#cabin-lehigh-access)

`just dns-auto-status` reports the last scan. `just dns-check` validates the
live inventory. `just dns-auto-deploy` installs/updates the scanner and
`just dns-auto-stop` pauses discovery without stopping DNS. Updates use the
resolver APIs without restarts. See
[automatic NAS discovery](../../docs/operations/home-dns.md#automatic-nas-discovery)
for ownership, recovery and credentials.
