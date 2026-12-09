# UniFi MCP on the Mac

Set `SITE=newark` or `SITE=lehigh` explicitly when launching UniFi MCP. The
[site registry](../../sites/registry.json) binds each site to its local address
and credential variable. Both controllers use the local site ID `default`.
Use two named registrations with explicit site values. Lehigh uses its own
credential, a read allowlist, upstream read-only mode and the viewer role.
Changes to the environment take effect in new launcher processes.
See [multiple sites](../../docs/operations/sites.md).

New audit records use `tree/sites/<site>/unifi/audit.jsonl` in the external
controller state. Historical Newark records under `build/unifi-mcp` are retained.
The Newark-specific acceptance below remains dated evidence.

The launcher uses [enuno/unifi-mcp-server 0.6.1](https://github.com/enuno/unifi-mcp-server/releases/tag/v0.6.1)
through Homebrew `uvx`, pinned to Git commit
`12b4c6e964f920806e2604ab8554e98a4b92536f`. Release `0.6.1` is available on
GitHub, while PyPI only publishes through `0.2.5`; retain the Git source pin.
The server uses local stdio. The repository Python is pinned, and package/cache/tool
environments stay under ignored `build/unifi-mcp/`.

## Write support — October 27, 2026

The launcher now enables the upstream network write tools under the
[approval policy](POLICY.md) and `policy.json` allowlist. Every live change
requires explicit approval of the concrete plan. The wrapper defaults omitted
`dry_run` to true, restricts controller/site, and rejects unlisted calls.
The policy is loaded on every call; malformed/missing policy fails closed.
Server initialization sends the approval policy to clients. Confirmation flags
are caller assertions, not independent proof of human consent.

Restart/reconnect the desktop MCP server to load this change. Existing sessions
keep their old tool list. No live write has been performed for acceptance.
Private upstream audit records go to ignored `build/unifi-mcp/audit.jsonl`;
audit failures block writes. Preserve these records privately.

## Previous read-only acceptance — October 22, 2026

The first installation passed the following live checks in October 2026.

Ryan added **UBIQUITI_API_KEY** to UniFi's environment variables in the ChatGPT
MCP settings and explicitly selected that credential path. The launcher now
requires that variable, maps it to upstream's `UNIFI_API_KEY`, then removes the
duplicate variable. It does not invoke 1Password or Keychain.

The enabled configuration points to this launcher with a 120-second startup
timeout. The resumed Mac session exposes **26 native tools** from `0.6.1`, with
no controller mutation/debug entries. Live reads succeeded against the local
Max at `192.168.1.1`, site `default`: current clients, VLANs/networks, four WLANs,
WAN definitions, DNS-filter settings, statistics and DHCP reservations. All
seven expected infrastructure reservations matched. Safari corroborated the
Max identity and Network `10.6.106`.

Earlier direct-stdio initialization succeeded but live reads were blocked.
The ordinary command sandbox still denies TCP with `PermissionError`, errno 1;
the identical TCP/TLS probe succeeds through approved `require_escalated`
execution. Native MCP works independently of that command sandbox. Direct
DNS/SSH checks use the approved network-capable executor path. No credential
change, GUI terminal, reinstall or broad sandbox setting change was needed.

The dedicated key is **Codex UniFi MCP - 300 Newark**, expiring **November 22,
2026**. Its initially unused value was revoked and replaced before storage.

## Owner enrollment and smoke check

On December 7, 2026, the user's Codex config contained `unifi` with the
absolute launcher and the Newark credential variable name, plus an implicit
Newark site selection. The `unifi_lehigh` registration was absent. The active
connector returned `default` for its controller label and HTTP 401 on
`list_vlans`. Safari confirmed the dedicated Newark key expired November 22
and Lehigh had zero API keys. See `smarthome-0nv.9` for owner enrollment.

A December 9 check still found only Newark registered, with an HTTP 401 on a
one-row network read. Authenticated reads on both consoles remain pending in
`smarthome-0nv.9`. Both physical consoles were seen on Network 11.1.61 and
UniFi OS 6.0.19 on December 7.

The observed Network 10.6.106 key form is **Integrations > Create New API Key**.
It offers name, description and expiry, with no read-only scope selector. The
underlying credential is not constrained by the MCP server's read-only mode.

| Codex registration | Server environment | Owner credential setting | Trusted LAN target |
| --- | --- | --- | --- |
| `unifi` | `SITE=newark` | `UBIQUITI_API_KEY` | 300 Newark Cloud Gateway Max, `192.168.1.1:443` |
| `unifi_lehigh` | `SITE=lehigh` | `UBIQUITI_LEHIGH_API_KEY` | 2117 Lehigh UDM, `192.168.8.1:443` |

1. Run `just unifi-mcp-preflight` against the checked-in template. Merge the two
   entries from `codex.toml` into the owner’s desktop MCP settings. Preserve
   the existing Newark environment entry. Use the absolute checkout path for
   the launcher command, an empty argument list, and a 120-second startup timeout.
   Run `just unifi-mcp-preflight "$HOME/.codex/config.toml"` to validate a Codex
   config at that path. Pass the actual config path if it differs.
2. In Safari UniFi Site Manager, select the physical console in the table and
   verify its title before accepting any credential for that site. For any
   separately approved enrollment or replacement, Ryan enters the dedicated
   value in that registration's MCP environment settings. Keep values out of
   repository files, command lines, logs and chat. Empty or whitespace-containing
   values fail before launcher startup.
3. Restart or reconnect the desktop MCP servers and open a fresh chat with
   both enabled. Confirm that `unifi_lehigh` exposes the `policy.json` read
   allowlist and that `unifi` exposes the approval-gated network profile.
4. From the site's trusted operator LAN, select the named connector and run
   `list_controllers`. Compare its single local host with the table above.
   Call `get_site_inventory` with `site="newark"` on `unifi` and
   `site="lehigh"` on `unifi_lehigh`. A successful report verifies the
   registered Default LAN and reads networks, WLANs, clients and reservations.
   Cross-check the endpoint and Default LAN against the recorded physical
   console baseline. Record the site, identity checks and source outcomes.
   An authentication failure stops that site's checks until the owner verifies
   its key. A route failure goes to the site's trusted operator access path.
   See [the physical-console baseline](../../docs/operations/sites-validation.md#cross-site-network-and-controller-baseline).

Newark uses the `network` profile and admin stdio role under the repository
approval middleware. Lehigh uses the same profile with upstream read-only,
dry-run and viewer settings and the repository read allowlist. Debug requests,
cloud tools, external telemetry and network transport are disabled. Controller
access goes through the repository tool allowlist, with upstream MCP resources
and templates disabled. The launcher bypasses ambient HTTP proxies for the
selected controller. The local
connector uses HTTPS with certificate verification disabled, so its identity
check uses the previously verified LAN destination and the returned Default
LAN. Use the trusted operator path described above.

## Inventory for IoT planning

`get_site_inventory` checks the requested site and the connector's configured
destination before opening a connection. It requires a matching Default IPv4
LAN before reading WLANs, active clients, the active/remembered client search
and DHCP reservations. The inventory returns counts, the observation time and active
client counts grouped by known network and SSID, reported VLAN and attachment
type. Missing labels remain empty. The active and remembered reads are
adjacent snapshots. Counts deduplicate MACs, which may change for the same
device, and the tool rejects results that reach the pinned per-source page
limit. Use the report for first-pass sizing. Keep device-level reconciliation
and raw evidence in the site's private inventory directory for
`smarthome-hzt`.

For a targeted follow-up on the same connector, call `list_vlans`,
`list_wlans`, `list_active_clients`, or `search_clients` with the explicit
`controller="default"` and `site_id="default"`. Use `limit=1` for a smoke read.
Use client statistics for current counters and last-seen fields where
available. For dependency history, use Insights Activity and existing flow
exports from the verified console. Newark's Max supports allowed and blocked
flows, subject to logging and storage. Lehigh's Dream Router logs blocked
flows only. Gateway flow logs cover routed sessions and miss traffic that
stays on one LAN. [Ubiquiti Traffic Flows guide](https://help.ui.com/hc/en-us/articles/32201256219799-Traffic-Flows-and-Traffic-Logging-in-UniFi-Network).

### API coverage

The MCP column describes the pinned repository tool profile. The API and
provider columns describe documented capabilities pending checks against the
two installed builds. The December 9 Safari observations established that both
sites had populated Activity views and blocked flow entries. The client UI
showed 112 remembered and 39 online at Newark and 43 remembered at Lehigh, with
21 clients shown in Lehigh's Wi-Fi overview. The UI counts used different
filters and provide a dated baseline.

The physical-console baseline and later DNS verification recorded Newark's
Default and printer networks, native DNS forwarding, and the Lehigh Default
network's automatic DHCP settings and `cabindomain` suffix. Lehigh now forwards
both Newark suffixes to the two Newark resolvers. Both controllers showed the
opposite Default prefix through the named Site Magic peer. The observed
firewall and route state is recorded with the site baseline.
[Site validation](../../docs/operations/sites-validation.md#cross-site-network-and-controller-baseline).

| Capability | Local MCP | Official API or provider |
| --- | --- | --- |
| Connected and remembered clients | Active clients, narrow remembered-client search, inventory counts and per-client statistics | Network Integration has paginated connected clients. The published endpoint covers active connections. [Connected clients](https://developer.ui.com/network/v11.0.97/getconnectedclientoverviewpage). |
| Activity and session flows | Current counters and available last-seen values | Network Integration's DPI endpoints list application definitions. Use console Activity and Flow export for observed history. [DPI applications](https://developer.ui.com/network/v11.0.97/getdpiapplications). |
| Wi-Fi and VLANs | Read WLANs and networks, with approval-gated Newark previews | Network Integration covers WLANs and networks by a per-console site UUID. The provider covers managed settings with the field-preservation gaps in the [IaC plan](../../docs/plan-unifi-iac.md). |
| DHCP and DNS | LAN DHCP parameters, reservations, WAN DNS, DNS filtering and DDNS | Integration documents native DNS policies. The candidate provider adapts the legacy API for fixed-IP reservations. [Network API](https://developer.ui.com/network/v11.0.97/gettingstarted) · [Provider scope](https://github.com/BadgerOps/terraform-provider-unifi/blob/master/README.md). |
| Firewall zones and policy order | Outside the repository tool profile | The Network API documents zone and policy resources. The provider also models order, with controller-specific import and protocol limitations. [Firewall zones](https://developer.ui.com/network/v10.0.162/getfirewallzones) · [IaC plan](../../docs/plan-unifi-iac.md#options-and-gaps). |
| Site Magic | Use the recorded Site Manager console and route checks | Site Manager documents cloud host, site and SD-WAN status reads. Verify coverage for this mesh against the existing Site Manager view before relying on it. [SD-WAN status](https://developer.ui.com/site-manager/v1.0.0/getsdwanconfigstatus) · [Mesh runbook](../../docs/operations/unifi-post-migration.md#lehigh-site-magic-mesh). |

Use the local MCP for the everyday inventory and Newark change-preview
workflow. It reuses the existing per-site key and approval boundary. For a
specific missing read, review an allowlisted Network Integration request with
a verified site UUID and separate credential handling. Treat cloud Site
Manager access as a separate account-scoped option with explicit console-ID
binding. Keep Terraform or OpenTofu for narrowly adopted configuration where
refresh, import and two successive zero-change plans establish the baseline.
A provider plan covers the fields that provider reads. Access outside the
existing profile requires review under the [change approval policy](POLICY.md).

## Review a Newark change preview

This offline example renames the synthetic network `fixture-lan` on the
Newark profile from `Fixture LAN` to `Fixture LAN Revised`. The target is
`192.168.1.1:443`, local controller and site `default`. The offline fixture
covers only the label. For a real proposal, verify the network ID and current
name on that physical console and inspect references before preparing an
impact estimate.

```json
{
  "controller": "default",
  "site_id": "default",
  "network_id": "fixture-lan",
  "name": "Fixture LAN Revised",
  "dry_run": true,
  "confirm": false
}
```

Use `update_network` in the named Newark registration. The native preview
shows proposed inputs. Pair it with a fresh read showing the before value,
any dependent references, expected disruption, verification and rollback.
For this fixture, verification would read the same network ID and compare its
name, subnet and VLAN and confirm its DHCP and WLAN associations. Rollback
would set its name back to `Fixture LAN` and repeat those checks. The offline
protocol check proves the preview and unconfirmed write make zero requests
and Lehigh refuses the operation. Any live apply or rollback requires explicit
approval of the concrete plan.

## Verification and updates

Synthetic tests verify environment mapping, invalid/missing values, protocol
stdin preservation, tracing/output privacy, the source pin and forced server
controls. They do not contact the gateway:

```sh
build/wiki/venv/bin/python -B -m unittest discover -s network-infra/unifi-mcp -p 'test_*.py' -v
bash -n network-infra/unifi-mcp/run.sh
shellcheck network-infra/unifi-mcp/run.sh
```

`just unifi-mcp-preflight [registration.toml]` validates the expected names,
explicit site values and launcher path. It prints only the expected credential
variable names and private audit paths. It runs the pinned package in offline
cache mode with synthetic values and temporary audit directories, checking the
in-process tool list, inventory, credential and site mismatches, and preview
with controller connections blocked. An offline protocol failure can indicate
a missing pinned `uvx` cache. `SITE=<site> just unifi-mcp-check` checks the
credential lookup and local tool registry in a process already supplied with
the selected site's key. An MCP settings variable applies to its server
process.

Review upstream release notes before changing the immutable source pin, then
repeat protocol/tool-list and live-read verification. See the
[post-migration checklist](../../docs/operations/unifi-post-migration.md).
