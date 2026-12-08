# UniFi MCP on the Mac

`SITE=newark` is the default. `SITE=lehigh` selects `192.168.8.1` and requires
`UBIQUITI_LEHIGH_API_KEY`; it never consumes the existing Newark credential.
Lehigh exposes only the existing read allowlist, with upstream read-only mode
and viewer role. Both controllers use a local site ID of `default`, so keep two
distinct MCP registrations with explicit SITE values. Shell environment changes
affect only new launcher processes. See [multiple sites](../../docs/operations/sites.md).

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
4. From each site's trusted LAN, use that site's named connector to run
   `list_vlans`, `list_wlans` and `list_active_clients` with
   `controller="default"` and `site_id="default"`. Start with one VLAN
   (`limit=1`). Match a known VLAN or WLAN in the corresponding Safari console
   and record only the site, identity match and result. Both controllers
   return the local ID `default`. A 401 stops that site's check until the owner
   verifies the credential. A route or timeout failure stops at the trusted
   LAN access path. Use no mutation tools during acceptance.

Newark uses the `network` profile and admin stdio role under the repository
approval middleware. Lehigh uses the same profile with upstream read-only,
dry-run and viewer settings and the repository read allowlist. Debug requests,
cloud tools, external telemetry and network transport are disabled. TLS
verification uses the current local launcher settings.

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
in-process tool list with controller connections blocked. An offline tool-list
failure can indicate a missing pinned `uvx` cache. The existing
`just unifi-mcp-check` checks credential lookup and the local tool registry in
a process already supplied with the selected site's key. An MCP settings
variable applies to its server process.

Review upstream release notes before changing the immutable source pin, then
repeat protocol/tool-list and live-read verification. See the
[post-migration checklist](../../docs/operations/unifi-post-migration.md).
