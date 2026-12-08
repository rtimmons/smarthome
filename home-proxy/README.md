# Home web proxy

A stateless Caddy add-on. [Caddyfile](Caddyfile) owns executable routes; the
[service-hostname runbook](../docs/operations/service-hostnames.md) records
routing decisions, the `go` shortcut, dated acceptance and recovery. Add-on
ports and dependencies are generated in the wiki's Services reference from
[addon.yaml](addon.yaml).

It binds only Home Assistant's LAN address, `192.168.1.163`, on ports 80 and
443, and accepts clients from `192.168.1.0/24` by default. Outside peers return
403. Unknown hosts return 404 for allowed peers. The source check uses the
direct TCP peer address.
HTTPS uses the renewed public Let's Encrypt certificate from the read-only SSL
mount. Caddy's admin socket is private to the container and configuration
persistence is disabled. No Docker or Home Assistant API access is granted.

Authelia checks every Arr browser request before the gateway credential is
injected. The upstream cloud gateway requires this credential and HA's actual
source IP, then strips credentials and identity headers before the app. Private
SSL state, including this credential, is retained by the encrypted identity
backup. The `.home.arpa` Git and Arr aliases redirect to canonical HTTPS names.

Host networking is intentional: binding the exact LAN interface avoids exposing
this listener on Home Assistant's other interfaces. There is no Docker port
mapping or Supervisor bridge-address TCP probe. Supervisor starts the add-on
at boot and watches its process. Verify HTTP separately after deployment.

Run from the repository root:

```sh
just --justfile home-proxy/Justfile --working-directory home-proxy deploy
```

The image build validates Caddy's configuration before starting it. Test the
friendly URL, static assets, original port-3000 URL, unknown hosts and source
restrictions. Do not exercise lighting/music controls merely as smoke tests.

See [DNS and proxy operations](../docs/operations/home-dns.md#http-service-pilot)
for the paired-DNS update and rollback procedure. The existing NAS wiki is
independent. Stopping `local_home_proxy` disables all its friendly web routes;
use the original host-and-port URLs or HA ingress during recovery. Rebuild this stateless add-on from
source during recovery; retain DNS runtime policy and resolver backups.

## Service routing and checks

Shared routes import `shared_lan` before dispatch. The offline Lehigh candidate
adds `192.168.8.0/24` through Caddy's `SMARTHOME_PROXY_ADDITIONAL_LAN` environment
input. The add-on leaves this input unset. After the routed peer and isolation
checks in `smarthome-0nv.4`, activation can set it in the add-on manifest's
`environment` map and redeploy `home-proxy`. For rollback, remove the setting
and redeploy `home-proxy` to restore the Newark-only default.

The shared scope covers the HTTPS routes, HTTP redirects to HTTPS, and the
native HTTP Jellyfin, Moonfin, Plex and Seerr entrances. The HTTP Grid Dashboard,
printer, TinyURL and both `go` shortcuts remain Newark-only. TinyURL's legacy
host serves both short links and its unauthenticated management API. Its HTTPS
hostname requires Authelia MFA. The direct HA service listeners on ports 3000,
8099 and 4100 have separate host and routing boundaries. The static wiki at
`wiki.home.arpa` is served separately by the NAS.

No access logs are enabled. HTTP request-error dumps are excluded to avoid
recording tokens in media URLs; startup/configuration diagnostics remain enabled.
Jellyfin trusts only `192.168.1.163` as the additional known proxy; remote access
and automatic port mapping remain disabled. Retain that exact network setting
when restoring Jellyfin (it is application state, outside this stateless image).

Run `just --justfile home-proxy/Justfile --working-directory home-proxy verify`
before DNS publication, then repeat with `--dns` afterward. It checks HTTP entry
points, login gates, isolation and existing routes without reading media catalogs or invoking controls. A separate
non-LAN-source check must return 403 even with a forged `X-Forwarded-For` header.
See the [service route inventory](../docs/operations/service-hostnames.md) for
acceptance details and limitations.

Run the isolated regression suite with Podman, OpenSSL and the pinned Caddy and
Python images available locally.

```sh
just --justfile home-proxy/Justfile --working-directory home-proxy runtime-test
```

It adapts the original Caddyfile with both source settings, then exercises the
route graph with synthetic TLS, backends, credentials and three distinct
loopback peers. It checks shared and Newark-only entrances, unknown hosts,
redirects, native login, the Authelia gate and credential injection, sibling
path isolation, and denials despite forged headers or cookies. Real-client
acceptance follows on the verified routed networks.
