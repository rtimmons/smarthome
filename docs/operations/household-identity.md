# Household identity rollout

The accepted design uses an AD-compatible Samba directory on Home Assistant for SMB
credentials and Authelia on Home Assistant for browser sign-in. Migration order
is QNAP, Forgejo, Arr, then the remaining hosted services. Existing local
administrators, service identities, SSH keys and application ownership remain
available during each cutover.

## How sign-in works

| Request | Authentication path | Authorization boundary |
| --- | --- | --- |
| SMB shares | Client → QNAP domain member → Samba AD on HA | QNAP share grants for AD groups; existing local recovery grants retained |
| Forgejo browser | Client → HTTPS Forgejo → Authelia OIDC → LDAPS AD + OTP | `git-users`, explicit link to existing `ryan` account; Forgejo keeps repository permissions |
| Arr browser | Client → HA Caddy → Authelia forward-auth → VPN cloud gateway → app | `arr-users` + OTP on every route, then an HA-only gateway credential |
| App-to-app calls | Existing internal routes and application API keys | Application API authorization; browser cookies are not service credentials |
| Git SSH | Existing Forgejo SSH listener and public keys | Forgejo repository grants; OIDC does not replace SSH keys |

Authelia runs on HA loopback; AD runs in a separate app network namespace.
The directory-route app exposes the existing `.10` LAN address and waits for
LDAPS before Authelia starts. A failure of the HA host affects both new domain
logins and browser SSO. QNAP local recovery administration remains available.
Neither the private directory nor browser services require inbound Internet ports.
Public DNS supplies only ACME validation; LAN DNS supplies the service addresses.

## Names and certificate trust

Keep `.home.arpa` for LAN discovery, the AD realm and existing aliases. The
directory is `dc1.ad.home.arpa` at `192.168.1.10`; the realm is `AD.HOME.ARPA`
and the NetBIOS domain is `SMARTHOME`.

Browser HTTPS uses `*.home.rytim.com` and Let's Encrypt DNS-01 validation.
`home-acme` runs on Newark HA, uses a DNS-only DreamHost API v1 key and tests staging
issuance before production. It has no listening ports. Certificate and account
keys persist in the add-on's `/data`; the credential persists in its `/config`.
Production publication verifies public trust, the wildcard SAN, expiry and key matching
before atomically replacing the `current` certificate directory. Renewal runs
twice daily with jitter, retains keys, and leaves the previous publication intact
on failure. The client uses ACME renewal information and its normal due-date
checks; a successful check does not necessarily issue a replacement certificate.
Propagation checks use both Quad9 recursive resolvers on their supported port
9953, because the gateway intercepts ordinary port-53 traffic. Direct
authoritative checks through that intercepted path are disabled; recursive
propagation checks, ACME validation and public-chain verification remain active.

Save the replacement API v1 key with `just identity dreamhost-key`, then use
`SITE=newark just identity stage-acme` to transfer it through the dedicated Newark SSH
identity. The add-on imports the credential into its persistent configuration
and removes the transfer copy. The v1 upgrade runs staging again and requests
one fresh production certificate with the existing ACME account and certificate
key. The proxy reloads after the verified production certificate is published.

On December 8, 2026, Newark renewed the production wildcard with `home-acme`
0.2.0 and DreamHost API v1. Both public resolvers saw the production challenge
and later returned no TXT records after cleanup. Auth and Grid Dashboard served
the new trusted certificate, which expires March 8, 2027. All 284 sampled TLS
connections succeeded through the transition, and the prior certificate
generation remains available for rollback.

No new root certificate is required on client devices. The private CA is for
server-to-server LDAPS only, explicitly trusted by Authelia. Its signing keys
stay outside the repository and off both servers. HTTP `.home.arpa` aliases can
redirect to the public-certificate names after each service migrates. Publicly
trusted HTTPS cannot be issued for `.home.arpa` itself.

## Rollout checkpoint — October 24, 2026

* The initial AD container ran on its own QNET address. LDAPS, rejection
  of bad passwords and cleartext binds, Kerberos, and Kerberos SMB passed.
  QNAP's native SMB maintenance uses host-wide process termination, which also
  kills containerized Samba. Migration to a kernel-isolated Virtualization
  Station VM was attempted before the HA hosting decision.
  The abandoned trial guest had one CPU, 768 MiB
  RAM and an 8 GiB virtual disk. Preparation uses DHCP and masks Samba services;
  no directory state has been copied into it. The trial has not passed the
  capacity gate: the 4 GB, two-core NAS showed sustained load around 20–27,
  paging and SSH timeouts during startup. Do not cut over on this evidence.
  HA has 32 GB RAM and approximately 27 GiB available. Moving AD there is now
  approved. On October 24, the user approved removal of this unused trial VM,
  its disk/folder and Virtualization Station. The VM and trial files were deleted
  after confirming it was the only VM, powered off, with autostart disabled.
  QNAP App Center confirmed Virtualization Station was uninstalled.
  Remaining installer/seed images were checksum-verified against the preserved
  originals and removed with their empty directories. QNAP domain trust, live AD
  verification and encrypted SMB3 share/denial tests passed after uninstall.
  Original operator and host keys remain in encrypted recovery; the HA directory
  still uses those identities, despite their historical `vm/` filenames.
  The HA directory app now runs in its own network namespace. A
  separate routing app retains the directory's LAN address without changing
  HA's DHCP address or conflicting with AdGuard's host-wide DNS listeners.
  Historical repair seeds and original keys remain in controller recovery;
  VM preparation/start commands now refuse use after HA cutover. Never run two
  copies with the same directory identity and address.
* The HA cutover passed: exact cold-copy file hashes, domain and every account's
  SID/GUID, password material and memberships matched. SYSVOL file hashes and
  Windows permissions matched after rebinding the inode-based ACL database.
  The original SSH host/operator and LDAPS keys were retained. HA passed an
  offline Samba restore before activation, then live LDAPS, bad-password and
  cleartext-bind denial, both household Kerberos logins, Kerberos SYSVOL access,
  database checks, UDP/TCP DNS, QNAP machine trust and Authelia HTTPS health.
  The NAS container is stopped with restart disabled and a cutover guard. Its
  original state and an independently decrypted encrypted cold copy remain.
  A native HA cold backup containing all four identity apps was also encrypted
  and decrypted independently. Its directory data was restored into a separate
  HA directory with new inodes; account identities/password material, SYSVOL
  contents and ACLs, and database checks passed. No restored listener was
  started. The disposable restore directories were removed after verification.
* Both AdGuards forward only `ad.home.arpa` to the directory. Other household
  names and independent public upstreams remain intact; gateway, UDP and TCP
  checks passed. The ordinary DNS services were not stopped.
* SYSVOL uses Samba's database-backed extended attributes, avoiding extra host
  capabilities. Fresh provisioning, repeat provisioning and permission checks
  passed. The guarded initialization repair preserves the newly created domain
  and account identities.
* QNAP joined `SMARTHOME`; native winbind verified the domain trust. Its DNS
  proxy uses the directory first and HA's resolver second. Existing local
  accounts and share grants remain. Approved domain share grants are applied:
  both household users have FromDrobo read/write and Public read-only; Ryan has
  Multimedia read-only and SpaceBlackTimeMachine read/write; Michael has
  Multimedia read/write and no Time Machine access. Actual encrypted SMB3
  create/read/write/delete and denial checks passed using synthetic files,
  which were removed afterward. Container and Usenet remain denied to both;
  the LDAP service account was denied all six shares. No recursive ACL changes
  were applied. Native domain trust passed again after all share changes, and a
  post-grant QTS settings backup was encrypted and independently decrypted.
  Its pre-join configuration has an encrypted, decrypt-verified rollback copy.
  The AD restore drill passed, including the restored database, SYSVOL ACLs,
  domain/account SIDs, human group memberships, household passwords and QNAP's
  member-machine trust secret. The resulting encrypted
  archive is retained off-NAS in the controller recovery directory.
  During Virtualization Station installation, trust and LDAPS checks timed out.
  Both subsequently passed again without changing credentials; continue to
  verify actual authenticated operations rather than relying on DNS health alone.
* Authelia is running at `https://auth.home.rytim.com`, with publicly trusted
  HTTPS and verified LDAPS. Its old HTTP aliases redirect there. It retries
  startup after directory outages, preserving its configuration and keys.
  Ryan and Michael's AD accounts exist; Ryan confirmed first-factor sign-in.
  Gmail SMTP is configured with required TLS, certificate verification and
  startup checks; Authelia restarted successfully. Ryan confirmed receipt of
  the enrollment email and completed OTP enrollment. Forgejo account linking
  and a fresh OIDC sign-out/sign-in cycle subsequently passed.
  Ryan belongs to the Git and Arr access groups. Michael has NAS groups only.
  Both initial credentials passed LDAPS and Kerberos authentication, with exact
  approved group memberships. The private 1Password import is
  `identity-private/household-logins.1password.csv` beneath controller state.
  Temporary HA bootstrap files were removed after verifying their exact bytes
  in a decrypt-checked HA backup. Authelia and ACME then restarted successfully
  from persistent configuration; the HTTPS health check passed.
* The DreamHost DNS-only key is stored externally, and the HA ACME service is
  running. Staging and production issuance passed; the public wildcard expires
  January 22, 2027. Browser trust, public-chain validation and OIDC discovery
  passed without installing a client root CA.
* The gateway forwards `home.rytim.com` to both existing LAN resolvers. The exact
  `auth.home.rytim.com` record passed the paired transaction's UDP/TCP checks
  through both resolvers and the gateway. Public DNS has no private service A
  records; DNS-01 challenge records remain public.
* Forgejo HTTPS at `https://git.home.rytim.com` passed public certificate and
  login-page checks. Its exact private DNS alias passed the paired resolver and
  gateway transaction. The canonical HTTPS URL is deployed, and the old HTTP
  alias returns a verified 308 redirect;
  OIDC account linking and a fresh sign-out/sign-in cycle passed. The existing
  administrator remains user ID 1 with its original repository and SSH key.
  A post-link backup passed off-host download, SQLite integrity and Git-object
  verification; its restored database contains one explicit OIDC link to ID 1.
  Forgejo retains local recovery login. Arr's proxy and application changes are
  deployed as described below; the user confirmed browser acceptance on October 25.
* The full clean-checkout deployment exposed a startup race between Authelia
  and the directory route. Authelia now depends on the route, whose health check
  requires the production virtual address to answer LDAPS. The runtime retry
  loop remains enabled for HA boot ordering and temporary directory outages.
  Recreated directory containers also restore their own resolver to Samba on
  loopback, so AD hostname and Kerberos discovery survive Docker's regenerated
  resolver file. The HA host and other apps retain their existing DNS settings.
* The disposable checkout at `067930c` passed `git clean -dfx && just deploy`,
  followed by directory, household login, SMB permission and QNAP trust checks.
  All 66 selected credential files remained byte-identical. Its independent
  native HA backup restore retained the original Authelia configuration and
  one OTP enrollment. The backup writer now creates its output directory when
  running from freshly restored controller state.

## Time Machine after the domain join — October 25, 2026

`SpaceBlackTimeMachine` mounted through SMB after the AD join, but its existing
encrypted sparsebundle retained local-account ACLs. The scoped repair added
`SMARTHOME\nas-timemachine` (GID 10001109) to 11,520 access ACLs and three
directory default ACLs, preserving prior entries, ownership, modes, sizes,
mtimes and backup identity hashes. Membership remained Ryan-only. Original ACLs
and the receipt are in external controller state at
`build/identity-private/timemachine-repair-20261025`; do not blindly restore them
after newer backups have added files. Share-root synthetic access alone does
not establish access to an existing backup.

The Mac recognized **Use Existing Backup** with the original encryption password.
Authenticated attempts then failed the mounted-volume write test with `EINVAL`
(22) / `BACKUP_FAILED_TARGETVOL_NOT_MOUNTED` (19); the cause was not established.
A normal Mac restart and retry eventually cleared that failure. Do not disable
SIP to restart protected `backupd`. The October 25 run reported **Backup succeeded**
at 19:24:43 Eastern using the existing encrypted image and history; hourly
backups remain enabled and the temporary monitor was removed. Cleanup warnings
were nonterminal and no manual deletion occurred. A sample restore remains
untested; agent `tmutil` history listing still lacks Full Disk Access.

The NAS/AD login and backup-encryption passwords are separate. Preserve encryption
and history when refreshing network credentials. If setup offers a new encryption
password, verify existing bundle access before proceeding; never erase or replace
the backup to fix authentication. QNAP's
[domain-account destination procedure](https://www.qnap.com/en-ca/how-to/faq/article/how-can-i-use-a-domain-user-for-time-machine-after-adding-my-nas-to-ad-domain)
uses `tmutil setdestination -p` with administrator privileges and Full Disk Access,
prompting privately for the network password.

## Arr browser gateway

The Arr migration uses `radarr`, `sonarr`, `prowlarr` and `sabnzbd` beneath
`home.rytim.com`. Caddy checks Authelia locally before forwarding any request,
including API and WebSocket paths. The `arr-users` group requires two factors;
missing authorization or an unavailable identity service fails closed.
Legacy `.home.arpa` browser routes redirect to these HTTPS names.

HA authenticates to the existing VPN-only cloud gateway using a dedicated
random service credential. The cloud checks both its Argon2id hash and HA's
actual source IP; forwarded headers cannot satisfy that restriction. Existing
numeric-address recovery credentials remain valid. The cloud gateway strips
authentication and identity headers before the application. No new listeners
or VPN routes are needed. Existing app-to-app API keys stay unchanged.

`SITE=newark just identity arr-gateway` creates this credential once in external
controller state and stages the exact bytes into HA's protected SSL directory.
It refuses to replace an existing credential. The encrypted native HA backup
includes that directory and verifies the gateway credential when configured.
`just usenet configure-cloud-sso` updates only the cloud gateway. Live Arr
acceptance is recorded separately after browser sign-in and API checks.

The deployed gate passed public TLS validation and anonymous denial for all
four apps, including API paths. HA's machine credential reached the existing
cloud gateway from its actual LAN address. Prowlarr's scoped restart retained
the original API key and every setting except `AuthenticationMethod`; its
original configuration remains in a protected recovery directory. Cloud health
checks passed with the same pre-existing SAB warnings and retired-worker holds.
The full repository suite passed, alongside 14 isolated cloud-gateway tests and
three home-proxy authorization tests. The infrastructure unit suite completed
550 tests with 12 runtime checks skipped; its final history scan still reports
the previously documented findings.
Current source/index scanning passed separately. A new encrypted identity seal
was restored into a disposable directory: all 58 files were identical, including
the gateway credential and original CA material; the plaintext restore was removed.
On October 25, 2026, the user completed Authelia sign-in/MFA and confirmed
Prowlarr, Radarr, Sonarr and SABnzbd opened without a second application
password. This verifies browser sign-in, not searches, downloads or playback.

When restoring an older native HA backup, run `SITE=newark just identity arr-gateway`
after restoring the controller identity seal. This reinstalls the same gateway
credential into SSL state without replacing the cloud credential or any user key.

## Catalog SSO — October 24, 2026

Catalog uses `https://catalog.home.rytim.com`; `catalog.home.arpa` redirects
there. The proxy requires Authelia MFA on every path, including APIs and the
OAuth callback, and strips caller-supplied identity and authorization headers.
OliveTin then uses its native confidential OAuth client. Only the verified
`preferred_username` value `ryantimmons` matches the additional action ACL;
empty identities and other users receive no action permissions. Local recovery
credentials and the existing `catalog-operators` ACL remain unchanged. No new
NAS share grants, media changes or acquisition settings accompany this update.

[OliveTin's Authelia guide](https://docs.olivetin.app/security/oauth2_authelia.html)
describes the integration, but the pinned 3000.19.0 implementation does not
support PKCE or array-valued group claims. This client alone therefore uses a
confidential authorization-code flow without PKCE, an exact HTTPS callback and
an owner-only two-factor policy. Forgejo still requires S256 PKCE. Do not use
`addToUsergroup`: this implementation can reach group computation after an
unsuccessful user-info request. Match the verified username instead. The adapter
also suppresses upstream OAuth-state log messages and redacts client secrets.
Reassess these compatibility exceptions when upgrading OliveTin.

Preparation and scoped rollout:

```sh
just usenet identity prepare-catalog
just usenet identity render-authelia
just credentials capture
just credentials verify
SITE=newark just identity stage-authelia
# Restart only local_authelia through the dedicated HA connection, then check health.
just usenet identity deploy-catalog          # fresh idle preflight only
just usenet identity deploy-catalog --apply  # repeats the check, then updates only dashboard
```

The rollout refuses active transfers and a changed recovery credential. It
preserves the original adapter and auth file under the NAS's owner-only
`/share/Container/usenet/secrets/catalog-pre-sso` directory. A rollback restores
those two files with their original owner/mode and recreates only `dashboard`;
the HTTPS MFA gate can remain. The prior Authelia configuration is retained in
its persistent configuration directory. Do not rotate the existing OIDC signing
key or recovery login to undo a Catalog change.

Validation includes the real Caddy runtime with synthetic allow/deny/unavailable
authorizers, spoofed identity headers and callback paths; adapter tests preserve
the local login and deny unmapped usernames. Live checks confirm the exact OAuth
client/callback, Secure/HttpOnly state cookie and client-secret agreement with
Authelia. These checks do not substitute for a human completing the MFA/OAuth
browser flow. The expanded SOPS capture verifies 96 files, including Catalog's
new client credential and the unchanged recovery credential.

## Jellyfin and Moonfin directory login — October 24, 2026

Use `https://jellyfin.home.rytim.com` for Jellyfin and
`https://jellyfin.home.rytim.com/Moonfin/Web/` for Moonfin. Existing `.home.arpa`
URLs remain available to avoid changing saved native-client addresses. Sign in
with `ryantimmons` (or the existing `ryan` alias) and the AD password. An existing
client may need to sign in again. This is shared-directory authentication, not
Authelia browser MFA; putting a redirect gate over playback APIs would break
native clients.

The official [LDAP Authentication plugin](https://github.com/jellyfin/jellyfin-plugin-ldapauth/tree/v24)
version 24.0.0.0 supports the installed 12.3.0 server. It uses LDAPS port 636,
validates the DC hostname and private CA inside the server, and never skips TLS
verification. This server-only trust requires no root certificate on a Mac or
TV. `svc-jellyfin` has no administrative/access groups or delegated password-write
privileges, and passed encrypted SMB denial checks on all six NAS shares.

The LDAP filter admits only the existing Ryan identity. AD's `uid=ryan` alias
preserves the Jellyfin username; an explicit plugin link preserves the original
Jellyfin user ID. Automatic account creation and LDAP-driven admin changes are
disabled. Ryan's original admin/library policy and Moonfin's existing Seerr user
link passed live verification. Michael's NAS account was denied Jellyfin access
and no new profile was created. No media scan, acquisition or library move was
part of the migration.

A hidden local `smarthome-recovery` administrator was created and authenticated
before changing Ryan's provider. Its private credential is in
`build/identity-private/secrets/jellyfin-recovery.json` in external controller
state and the SOPS vault. The previous local Ryan credential remains in
`secrets/jellyfin-operator-before-ad.json`, with the original account database
in the verified pre-AD snapshot. The controller's existing Jellyfin operator file now
uses Ryan's AD password so the Moonfin repair helper keeps the same account ID.
After an intentional AD password change, update that private operator copy and
recapture SOPS; normal clients should use the new AD password directly.

```sh
just usenet identity verify-jellyfin
just usenet identity backup-jellyfin --post-ad
```

The read-only verifier checks the original user ID/policy, TLS settings and the
NAS-only user's denied access. The backup refuses active playback, stops only
Jellyfin, archives settings/databases/plugins and server CA, restarts Jellyfin,
and verifies exact decryption of the off-host age archive. It excludes media,
artwork and playback cache. Pre-AD and post-AD snapshots have separate filenames
and receipts. These are successful point-in-time backups, not an assertion that
a recurring Jellyfin backup schedule exists.

For repair, `just usenet identity jellyfin-directory` validates the saved bind
identity and alias without rotating passwords; `migrate-jellyfin` validates the
installed plugin, certificate and original account linkage before applying the
saved configuration. It tests local recovery first and restores Ryan's previous
policy if native AD login or Moonfin linkage fails. Install the official plugin
and its server CA before using that migration helper. A full rollback uses the
verified pre-AD archive and original provider/credential, preserving all user IDs.
Never recreate Ryan's profile to resolve a login failure.

## Remaining service assessment

| Service | Current authentication | Next integration boundary |
| --- | --- | --- |
| QNAP SMB | Verified AD accounts and preserved local recovery accounts | Keep the native domain join and share groups; browser proxy authentication cannot authenticate SMB. |
| QNAP administration | Existing local administrator; domain membership is active | Preserve emergency administration independently of the browser identity service. |
| Catalog / OliveTin | Native Authelia OAuth at `https://catalog.home.rytim.com`, with an outer MFA gate and existing local recovery login | Only `ryantimmons` receives the existing operator capabilities. The user confirmed OAuth sign-in and visible operator actions on October 25, 2026; no copy or transfer was started. |
| Jellyfin / Moonfin | Jellyfin 12.3.0 with official LDAP-Auth 24.0.0.0, verified LDAPS and the existing `ryan` profile | Shared AD password on native clients; no browser redirect gate or Authelia MFA on the playback API. Local recovery administration is separate. |
| Plex and Seerr | Native Plex login plus the explicitly approved dedicated Moonfin request account | Preserve those client and API flows; do not put browser redirects in front of native playback or the request integration. |
| HA administration and community add-ons | Existing HA authentication and ingress | Keep HA ingress as the authenticated boundary pending a separate supported integration. |
| Standalone LAN tools: grid dashboard, printer, tinyurl and wiki | New HTTPS browser entrances use Authelia MFA, restricted to `ryantimmons` | Existing LAN HTTP, direct ports and HA ingress remain for kiosks and native clients. These are explicit ungated compatibility paths, not universal SSO enforcement. |

The [QTS domain-security guide](https://docs.qnap.com/operating-system/qts/5.2.x/en-us/domain-security-5933D0DB.html)
supports directory accounts for NAS access. This does not turn QTS administration
into an Authelia/OIDC application, or justify granting domain-wide administrative
privileges to ordinary household users. The local administrator remains available.

[Home Assistant's supported providers](https://www.home-assistant.io/docs/authentication/providers/)
include local authentication and an external command adapter, but no built-in
OIDC provider. An LDAP command adapter would require a maintained runtime and
verified linkage to the existing HA owner and mobile clients. Do not replace it
with trusted-network login bypass. Existing HA authentication and ingress remain.
[Plex's supported federated sign-in](https://support.plex.tv/articles/use-federated-authentication-to-sign-in/)
uses Google or Apple with a Plex account; that is not an arbitrary household
OIDC provider. Keep Plex/Seerr's native account and the approved Moonfin request
integration. Full universal browser SSO would require unsupported integration or
replacing those services. API keys, SSH keys, emergency accounts and device/kiosk
sessions also remain distinct from browser cookies.

## Standalone browser entrances

Use `https://grid-dashboard.home.rytim.com`, `https://printer.home.rytim.com`,
`https://tinyurl.home.rytim.com` and `https://wiki.home.rytim.com` for browser access.
Each exact alias resolves privately to the HA proxy. The existing public wildcard
certificate covers them without installing a root CA. Every path on these origins,
including API paths, requires Ryan's Authelia MFA session. Other household users
have no new grants. Incoming credentials and identity headers are stripped before
forward authentication; unavailable SSO fails closed.

The old `.home.arpa` names, direct service ports and HA ingress stay available.
They remain a LAN trust boundary: knowing a direct address still bypasses this
browser gate. Do not describe this rollout as network-wide enforcement. Kiosk
segmentation and per-client credentials would be separate work before closing those
paths. The HA printer REST command on localhost and existing QR links are unchanged.
The HTTPS dashboard links to the HTTPS printer; the printer proxy retains its LAN
Host when generating QR URLs. TinyURL management uses HTTPS, but copied short links
still use `http://tinyurl.home.arpa` unless an explicit public base URL is configured.
The dashboard's server-side self calls use loopback rather than the browser Host.

DNS `set-record` accepts repeated `--name` options with one `--address`. All aliases
are validated and applied in one existing paired-resolver transaction, preserving
learned discovery records, pending-generation recovery and rollback. Only discovery
is paused during verification; the DNS resolvers stay running.

### HA and Plex/Seerr support assessment

The official HA providers above do not include OIDC. Community custom providers
exist, but introducing one requires version compatibility, owner-account linkage,
mobile refresh-token and recovery testing. Keep native HA authentication and ingress;
do not use `trusted_networks` as a substitute for SSO or gate its native API with
browser redirects. No HA Core authentication settings changed in this rollout.

[Seerr's stable user settings](https://docs.seerr.dev/using-seerr/settings/users/)
document local and media-server authentication. The configured deployment is pinned
to v3.5.1 after the security update. Its [native OIDC implementation](https://github.com/seerr-team/seerr/pull/2715)
is still an open PR at this review, with a separate preview build. An integration
guide or preview image does not establish stable support. Preserve Plex login,
existing Seerr user IDs, API keys and the approved Moonfin local request account.
Reassess native OIDC after a supported release, with a settings/database backup and
account-linking trial. Plex's Google/Apple federation does not accept Authelia as a
custom provider. Neither Plex nor Seerr was restarted or reconfigured for this review.

## Upstream practice review — October 24, 2026

The design was checked against project-maintained guidance, rather than treating
forum examples as a security specification. This is a configuration review and
targeted runtime validation, not a penetration test or vendor certification.

| Area | Guidance and current assessment |
| --- | --- |
| AD and SMB | [Ubuntu's Samba AD guide](https://ubuntu.com/server/docs/how-to/samba/provision-samba-ad-controller/) separates directory and file-server roles. QNAP is the member file server; the HA Samba app is the DC. Reusing QNAP's own Samba process namespace proved unsafe and was abandoned. |
| LDAP | [Authelia's AD integration](https://www.authelia.com/integration/ldap/activedirectory/) uses LDAPS. The deployment verifies the private CA and server name, uses a dedicated bind account and rejects cleartext binds. Password reset/change are disabled, so the bind account needs no password-write delegation. |
| Browser proxy | [Authelia's Caddy guide](https://www.authelia.com/integration/proxies/caddy/#trusted-proxies-and-integration-security) supports native forward-auth and warns against trusting whole client subnets as proxies. Our LAN is a client allowlist, not a trusted-proxy list. Spoofed identity headers are stripped; unauthenticated API/WebSocket paths and failed auth services cannot reach Arr. |
| Git SSO | [Authelia's Forgejo guide](https://www.authelia.com/integration/openid-connect/clients/forgejo/) supports OIDC. Existing-account linkage, a confidential client, exact callback, group policy and OTP preserve Forgejo ownership. Native Git SSH and local recovery login remain independent. |
| Public certificates on private services | [Let's Encrypt DNS-01 guidance](https://letsencrypt.org/docs/challenge-types/#dns-01-challenge) supports wildcard certificates without publicly exposing the web servers. The DreamHost key has DNS permissions only. The renewal app and web proxy run separately. |
| Git secrets | [SOPS documentation](https://getsops.io/docs/) supports age-encrypted Git files. The master stays outside Git and outside its payload; the new vault has authenticated decrypt, restore/readback, wrong-key and tamper tests. Historical ciphertext is retained. |

Remaining improvements are explicit:

* **Directory availability:** AD and Authelia share one HA host. A second DC on a
  separate always-on machine would remove that single host failure for directory
  login; a second browser identity/proxy instance would be a separate project.
  The underpowered NAS VM is not a suitable redundancy solution. Keep off-host
  native backups and local emergency access; a snapshot alone is not replication.
* **DNS credential scope:** DreamHost's DNS-only key still controls DNS across
  the account. Let's Encrypt recommends narrower credentials or challenge
  delegation. A dedicated `_acme-challenge.home.rytim.com` zone/provider with a
  zone-scoped token would reduce the impact of compromise. No delegation/provider
  change was made as part of this review.
* **Backup scheduling:** the successful identity restore drills are point-in-time
  evidence. Do not assume that existing NAS/cloud schedules include the new HA
  identity apps, SSL files or private controller CA. Include them explicitly in
  a recurring off-host policy and test renewal/restore after credential changes.
* **Emergency browser access:** legacy numeric HTTP recovery endpoints retain
  existing authentication but do not gain browser TLS from this rollout. Use a
  trusted management network or pinned SSH tunnel; prefer canonical HTTPS for
  ordinary sign-in. Do not disable recovery access before testing its replacement.
* **Acceptance and clients:** The user confirmed all four Arr/SAB browser entrances
  on October 25, 2026. The user also confirmed Catalog OAuth sign-in and visible operator actions;
  no copy or transfer was started.
  Jellyfin, Plex/Seerr and HA require their native-client/authentication behavior
  to be preserved; an indiscriminate browser redirect gate is not appropriate.

## Recovery and operations

### Forgejo sign-in stops at the Authelia OTP form

On December 11, 2026, normal Safari showed the OTP form, but the submission
returned HTTP 403 and a same-profile `GET /api/state` showed
`authentication_level: 0`. Authelia reported a successful password check and
logged no code rejection for the failed attempt. Its health and OIDC discovery
passed, and Newark and Mac clocks agreed. Fresh private and later normal Safari
sign-ins succeeded with the existing enrollment. The failed response body and
the cause of the intermittent session loss are unknown.

For Authelia 4.39.28, inspect the response to `POST /api/secondfactor/totp`.
A plain-text `403 Forbidden` from Authelia indicates that its first-factor
session check rejected the request before TOTP validation. A JSON 403 with
`status: KO` and `Authentication failed, please retry later.` comes from
the TOTP handler. Match that result to the Authelia error at the same time to
distinguish an invalid code, reuse of a code, or a storage or session error.
For HTTP 429, wait until `Retry-After` before a fresh attempt. In
`GET /api/state`, level 0 is anonymous, 1 has passed the first factor and 2
has passed both factors.
[Authelia route and middleware](https://github.com/authelia/authelia/blob/v4.39.28/internal/server/handlers.go#L296-L305) ·
[TOTP handler](https://github.com/authelia/authelia/blob/v4.39.28/internal/handlers/handler_sign_totp.go#L70-L205)

If the account owner approves a diagnostic retry, open Safari Web Inspector
in the sign-in tab, select **Network**, enable **Preserve Log**, and keep cache
and privacy settings as they were. Start at the canonical Forgejo HTTPS login
in the affected profile. For `POST /api/firstfactor`, the following
`GET /api/state`, and the OTP POST, hand-transcribe the timestamp with time
zone, host and path without query parameters, HTTP status, and Content-Type.
Record the state level and the OTP error category. For `authelia_session`,
record whether responses set or cleared it, its Domain, Path, SameSite, Secure,
HttpOnly and expiration attributes, and whether subsequent requests sent that
cookie name. Note duplicate names and any browser-reported rejection reason.
If the cookie was sent but the state was 0, correlate Authelia session errors
and process restarts with the same time. Keep cookie and authorization values,
passwords, OTPs, OAuth query parameters, screenshots and HAR exports out of
diagnostic notes.
[Safari Network tab](https://webkit.org/web-inspector/network-tab/)

For immediate access, close other sign-in tabs and start a fresh Forgejo sign-in
from the canonical HTTPS URL. Use a newly generated code from the existing
enrollment. If the regular profile still fails, try a fresh Private Browsing
window through the same Forgejo login and complete both factors there. Verify
that Forgejo opens the existing account. If the failure also recurs in private
browsing, retain the metadata and correlate the server logs. Preserve the MFA
enrollment and session policy.

### Git-tracked SOPS credential escrow

`identity-infra/credentials.sops.json` is the current, separate SOPS vault.
It encrypts the entire payload, including paths and checksums. Its public
recipient is in `identity-infra/.sops.yaml`; its existing private age identity is
`~/.config/smarthome/recovery.agekey`, outside the checkout and payload.
The historical `usenet-infra/vault/secrets.sops.json` and its older master remain
unchanged. Keep both recovery identities in 1Password; they are not interchangeable.

Coverage includes DreamHost DNS and Gmail SMTP credentials, all Authelia secrets
and OIDC signing/client keys, AD bootstrap/user credentials, private CA and LDAP
keys, original HA/directory/deployment/signing SSH identities, current controller
inventory/environment inputs, existing service operator credentials and four
live Arr/downloader API keys. Preserved ACME account/certificate keys and Forgejo
server secrets were additionally escrowed from the independently verified native
HA and post-link Forgejo backups. Those server exports are dated snapshots;
refresh them from a verified backup after server-side credential rotation.
The October 24 capture and independent filesystem restore verified 89 files
byte-for-byte; wrong-key, modified-ciphertext and unsafe-path tests also passed.

```sh
just --no-dotenv usenet-crypto-bootstrap
just usenet identity escrow-app-keys
just credentials capture
just credentials verify
just credentials restore --destination /absolute/new-credential-restore
```

On a fresh checkout, run the bootstrap and restore commands; the app-key escrow
command is for an already configured controller with live cloud access.

Capture never rotates keys. Verification decrypts with an isolated SOPS process,
authenticates its MAC, compares current source bytes, restores into a new private
directory and reads every file back. Restore refuses existing destinations,
unsafe paths, symlinks, checksum mismatches and wrong keys. The result separates
`tree/` controller files from `pki/`; reconcile selected files into the external
controller state and `~/.config/smarthome/pki` only after reviewing the recovery
target. No automatic overwrite or deployment occurs. Use
`SMARTHOME_RECOVERY_KEY` for a key retrieved independently from 1Password.

After a credential change, refresh its escrow, run capture/verify, review the
ciphertext-only diff and commit it. A `git clean` removes untracked source work,
so the vault and helpers must be tracked. The current-source scanner accepts only
this exact SOPS path with an encrypted payload and valid age metadata; plaintext
or renamed copies fail its checks.

SOPS protects credentials in Git. It does not make running application files
encrypted, nor replace native database backups. AD databases/SIDs/password
hashes, Authelia OTP enrollment, Forgejo repositories/account links and ACME
runtime state still require their consistent native backups. The age workstation
archive additionally preserves operational state excluded from this small vault.

Controller private state is under
`~/.local/share/smarthome/tree/build/identity-private`; CA signing material is
under `~/.config/smarthome/pki`. The existing encrypted-checkout recovery master
is `~/.config/smarthome/recovery.agekey`. Store its complete contents as a
1Password Document and retain the encrypted archives separately. Never commit
these paths' contents or paste credentials into chat or command arguments.
Certificate renewal refuses missing established CA or leaf-key material;
restore the identity seal before renewal instead of creating replacement keys.

Directory state lives in the HA `directory` app's persistent `/data`, outside
the checkout. The stopped NAS copy remains at
`/share/Container/home-identity/dc-state`; do not restart it. The controller's
`ha-cutover.json` selects HA for verification and backups. The NAS-side cutover
guard makes `just usenet identity deploy` refuse the retired container.
Use `SITE=newark just deploy directory` and `SITE=newark just deploy directory-route` for HA app updates.
Startup refuses to reprovision existing or incomplete state.
Restoration uses the preserved cold state or a Samba domain backup, never a new
domain with the same name. Cold HA backup shutdown saves portable SYSVOL ACLs;
startup rebinds them if a restore changes filesystem identity, after checking
account identities and file content. Missing or mismatched evidence fails closed.

### If directory-backed sign-in fails

1. Keep an existing local Home Assistant or NAS administrator session open.
   Use Newark's dedicated SSH connection and the pinned directory operator
   for diagnosis. Leave the retired NAS controller stopped. An AD outage can
   affect new SMB sessions, Authelia and Jellyfin even when the web proxy
   still responds.
2. Check the four identity apps in Supervisor, the directory route and both
   DNS transports. From Newark, confirm the LDAP and Kerberos SRV answers
   point to the existing domain controller. Check its LDAPS certificate
   against the private CA and the published directory name. A healthy
   Authelia endpoint alone cannot prove a sign-in.
3. Run the status and trust checks below. Inspect the private logs for the
   database result and the machine trust RPC result. Verify a started
   directory app, its expected bridge address and the dedicated guest
   host key. Stop on an unexpected address or failed SSH authentication.
   Restore the enrolled key or have the owner re-enroll it before retrying.
4. For a planned login check, use the verification command below. It checks
   a non-administrative LDAPS bind and expected denials before requesting a
   Kerberos ticket and opening SYSVOL. If the ticket fails, check account
   expiry and lockout from the local maintenance session before retrying.
   Keep household passwords and domain policy unchanged during diagnosis.

```sh
SITE=newark just identity status
SITE=newark just identity qnap-domain-status
SITE=newark just identity verify
```

The identity helpers use the Newark profile and its dedicated key. Supply
`SITE=newark` for staging, native HA backup and SMB fixture operations.
A fixture run writes test files and requires a separate operational window.

### Restore the identity apps in isolation

Use a protected partial backup of directory, directory-route, Authelia,
home-acme and the identity SSL folder. Cold capture can interrupt sign-in.
Obtain approval for the window and check the scope, available disk and
running jobs first. Keep the native archive and its SHA-256 receipt under
the Newark backup root. Keep the matching age password envelope under the
separate [site recovery path](sites.md#credentials-private-state-and-backups).
The workstation recovery master and the encrypted SOPS vault are required
to recover the operator keys. Neither belongs in the archive.

1. On a trusted recovery machine, compare the downloaded size and SHA-256
   with the source. Open the separate envelope. Authenticate every protected
   member with SecureTar before extracting any files. Check the app and
   folder list against the requested scope.
2. Use an isolated directory image with no network, published ports or live
   data mounts. Restore only regular files and directories from the app's
   data tree into fresh private storage. Preserve numeric owners and modes.
   The runtime must represent Samba's high numeric group IDs. Stop if an
   ownership change fails. Do not flatten SYSVOL permissions to fit a user
   namespace.
3. Compare the domain and all accounts with the saved checkpoint. Use the
   app's `directory_state.recover_checkpoint` to rebind SYSVOL permissions
   to the new filesystem. Compare content and ACLs, then run
   `samba-tool dbcheck` and `samba-tool ntacl sysvolcheck` against the
   restored configuration. Keep the domain services stopped.
4. Recover the maintenance key and host pin from SOPS. Test the restored
   local administrator over loopback inside the isolated runtime and check
   noninteractive sudo. Keep private keys out of command arguments and logs.
   Check Authelia SQLite integrity, MFA enrollment, original signing and
   storage configuration, directory TLS, route trust, gateway authorization
   and ACME key material. Discard the temporary plaintext.
5. Before any production recovery, isolate the failed instance and confirm
   that no duplicate directory can start. Restore the matching state and
   credentials together. Verify DNS, LDAPS, Kerberos, NAS trust, group
   enforcement and the local recovery entrances before reopening access.

### December 11, 2026 recovery check

Newark's database check covered 295 objects with zero errors. UDP and TCP
returned the expected LDAP and Kerberos targets. The LDAPS chain and name,
service bind, rejection of invalid credentials and unencrypted binds, live
SYSVOL ACLs and QNAP machine trust passed. The built-in AD Administrator
password had expired on December 5. Its initial ticket check failed. Both
household logins and both lookup accounts were unexpired and unlocked.

With owner approval, the operator rehearsed the change in isolation and
rotated only Administrator.
The directory retained all eight other account records, group assignments
and password policy. The new password passed Kerberos ticket acquisition
and SYSVOL access before and after the second cold backup. The 42-day policy
puts the next expiry on January 22, 2027 at 16:10 Eastern. The directory
owner should renew it before then and refresh escrow and recovery evidence.

A separate restore of all 99 SOPS entries confirmed the Administrator update.
Four earlier differences remain between the controller and the vault in
DNS renewal, Newark YAML and two infrastructure inputs. Reconcile those
separately before a wholesale controller restore or recapture.

The protected off-host copies matched the source SHA-256 and byte counts.
All four apps restarted and Authelia HTTPS health passed. On a new filesystem
the isolated restore matched all nine account records and twelve SYSVOL
entries, passed both Samba checks and verified a pinned local administrator
login with sudo. The original Authelia configuration matched SOPS, SQLite
integrity passed and MFA enrollment was present. The restore also verified
the LDAPS key and chain, route key, gateway credential and ACME account,
renewal and certificate material.

The observed automatic archive included the identity apps and SSL on HA's
local storage. This separate off-host capture was manual. Recurring off-host
delivery, independent restore drills and expiry alerts still need verification.

### Other recovery tools

`SITE=newark just identity backup` creates a consistent Samba backup,
restores it in a separate directory and checks account identity, the database
and SYSVOL. `SITE=newark just identity seal` protects controller configuration
and CA material. Keep the native app backup as well to recover later database
and ACME state. The older `backup-ha`, `verify-authelia-backup` and
`ha-native-restore-trial` commands use an age-wrapped archive and a separate
receipt. The last stages a trial on the running directory host. Use the
isolated procedure above for a password-protected Supervisor archive.

For internal LDAPS leaf renewal, `just usenet identity pki` reissues a certificate
within thirty days of expiry using the existing leaf key. Install the renewed
leaf through the pinned HA directory maintenance connection, preserving the
existing key and CA, then restart only the directory app and run
`just usenet identity verify`. Seal the updated recovery material. The old NAS
deployment command is blocked after migration. This remains an operator-run procedure;
public web certificate renewal is handled by the HA ACME service.

### Home Assistant credential recovery

| Material | Newark recovery | Lehigh recovery |
| --- | --- | --- |
| Dedicated HA SSH identity | Restore the existing `.ssh/id_ed25519_codex_smarthome` pair from SOPS into the external controller tree. | Restore only the `sites/lehigh/ssh/id_ed25519` pair with `--site lehigh`. If the HA host was replaced, have Ryan re-enroll the corresponding public key on Lehigh. |
| Controller YAML secrets and API clients | The private `new-hass-configs/secrets.yaml` and dedicated Pebble HA API token are in SOPS. Reconcile the files into the restored controller tree. Reissue any other client token that native restore or approved private custody cannot recover. | Deployment uses the dedicated SSH identity. `secrets.yaml` stays on Lehigh and is recoverable from its protected Home Assistant archive. The initial bootstrap has no `!secret` references. |
| HA accounts and integrations | Recover host-owned authentication, UI config entries and pairing through an applicable native HA backup. Operator credentials and MFA remain in approved private custody. | Use the protected HA partial archive and its separate age password envelope for the cabin account database and UI config entries. Take a fresh protected backup after the pilot creates the Tuya Local entry and pairs the cabin HomeKit bridge. Verify recovery of those entries without displaying their values. |
| Smart Life, Apple and UniFi operator access | The operator keeps provider login, MFA and UniFi access in existing private custody. | Smart Life onboarding and Apple Home pairing can require operator authorization on an intended client. UniFi uses separate operator credentials outside HA deployment. |
| Native backup unlock | For scoped HA and identity archives, open the matching age envelope in `tree/sites/newark/recovery/native-backup-keys` with the workstation recovery master. For other Newark archives, use that archive's password or emergency kit from private custody. [Newark restore procedure](nest-integration.md#newark-home-assistant-recovery) | Open the matching age envelope in `tree/sites/lehigh/recovery/native-backup-keys` with the workstation recovery master. [Lehigh restore procedure](sites.md#lehigh-configuration-and-recovery) |

```sh
just credentials capture --site lehigh
just credentials verify --site lehigh
just credentials restore --site lehigh --destination /absolute/new-lehigh-restore
```

The Lehigh scope requires both existing key files. Scoped capture re-encrypts the
vault while preserving every pre-existing entry. The default capture refreshes
the controller's existing inputs and preserves the enrolled Lehigh pair.
Run the scoped verification after a Lehigh key change. The recovery master is
needed to open the vault. Ordinary SSH uses the restored identity directly.

On December 6, 2026, authenticated SOPS readback matched the current Newark
SSH pair, controller YAML secrets and app-specific HA token. An isolated
Lehigh restore verified both files byte for byte and applied mode `0600` to
the private key. That key authenticated to Lehigh and read Core 2026.10.4.
The [Lehigh recovery drill](sites-validation.md#lehigh-recovery-drill)
authenticated the protected archive with its separate password envelope and
checked the bootstrap, runtime YAML and configuration registries.

## Migration acceptance

QNAP migration must preserve local emergency administration and service users.
Record existing share access before adding equivalent domain access. In
particular, ordinary users must not gain Container/Usenet access, and Time
Machine access must retain its existing per-user scope. Do not recursively
rewrite ownership or ACLs on stored files. Verify permitted and denied SMB
operations using synthetic disposable files.

Forgejo must link the existing account to OIDC without replacing its user ID,
repositories or SSH keys. Keep registration closed and verify Git over SSH and
authenticated HTTPS. Arr migration must protect browser paths while preserving
authenticated service API integrations; a blanket `/api` bypass is not acceptable.

Authelia initially uses a private filesystem notifier for bootstrap enrollment;
that mode does not send email. Gmail SMTP with an app password is the approved
delivery method. Run `just usenet identity gmail-smtp` interactively to enter the
sending address and hidden app password. The helper verifies Gmail over TLS
without sending mail, then stores mode-0600 credentials outside the checkout.
Render and stage Authelia configuration, restart only that app, and check its
startup SMTP validation before asking the user to retry enrollment. Rendering
refuses to fall back to file notifications if an existing SMTP credential is
missing. Preserve the original session/storage/OIDC keys and MFA database.
Seal the credential and take a fresh native backup after enrollment. A valid
SMTP connection and actual receipt of enrollment email are separate checks;
human MFA enrollment remains required before browser SSO is complete.
