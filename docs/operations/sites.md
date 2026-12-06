# Multiple sites

`SITE` selects a destination; it defaults to `newark`. The Mac's current LAN
never changes that selection. Both forms work:

```sh
just site-info
SITE=lehigh just site-info
just SITE=lehigh site-network
```

The source of truth is `sites/registry.json`. `site-info` prints non-secret
configuration without contacting a controller. `site-network` makes bounded,
read-only local interface, route and DNS observations. Failed probes remain
failures; an interface match is not proof of HA identity or of a booted OS.

| Selection | Place | LAN / gateway | Home Assistant | Configuration |
| --- | --- | --- | --- | --- |
| `newark` (default) | 300 Newark | `192.168.1.0/24` / `192.168.1.1` | `hass.home.arpa`, expected `192.168.1.163` | `new-hass-configs` |
| `lehigh` | Cabin | `192.168.8.0/24` / `192.168.8.1` | Uncommissioned; address and hostname unset | `sites/lehigh/home-assistant` |

The Newark address is established inventory, not a fresh connectivity receipt.
`hass.home.arpa` remains Newark's name from either LAN. `homeassistant.local`
must not select a site. No DNS record, DHCP reservation, VPN, firewall or
controller setting is changed by choosing `SITE`.

## Home Assistant and deployment

`ha-state`, `ha-call` and `ha-inventory` use the selected HA profile and its
dedicated SSH key. Before authentication the shared API client checks that the
hostname resolves only to the registered address. A conflicting connection or
identity override fails, and Lehigh cannot consume an ambient Newark
`HASS_TOKEN`. An uncommissioned site fails before DNS or authentication.
Inherited `HASS_HOST`/`HASS_SERVER` values using the old `homeassistant.local`
default are canonicalized to the selected profile; mDNS is never contacted.

Newark-only shell, Talos and maintenance entrypoints validate their site even
when called directly. HA transports also validate the dedicated key and exact
DNS answer before SSH/SCP or API access. SSH agents are disabled. Command-line
site selection takes precedence over an inherited `SITE`, including the key
used by legacy rsync recipes.

```sh
SITE=newark just ha-state sensor.example
SITE=lehigh just ha-inventory
```

The second command is intentionally blocked until cabin commissioning records a
verified HA endpoint. Inventory output belongs to the selected site's private
directory; it no longer replaces the legacy Newark generator input files.
Existing inventory snapshots remain in place.

The existing deployment, config fetch/reconciliation, Z-Wave, area/catalog,
HomeKit reconciliation, NAS/DNS and private module workflows own Newark data.
They reject `SITE=lehigh` before running those workflows. Talos also rejects
Lehigh deployment when called directly. `SITE=newark just deploy` retains the
existing add-on/config deployment and wiki publication behavior, using the
explicit Newark hostname. Connection overrides cannot retarget it to the cabin.

Lehigh deliberately has no deployment driver yet. Its first deployment must
have its own reviewed file allowlist and backup/restore procedure; reusing the
Newark generator or selecting all repository add-ons would import unrelated
devices and services. The existing `homekit-apply` continues to reconcile only
Newark's paired bridge. A new cabin bridge and export catalog belong to Lehigh.

## Credentials, private state and backups

Paths are relative to `SMARTHOME_STATE_DIR`, which defaults to
`~/.local/share/smarthome` and must be outside the checkout:

| Input or evidence | Newark | Lehigh |
| --- | --- | --- |
| Dedicated HA key | `tree/.ssh/id_ed25519_codex_smarthome` (preserved identity) | `tree/sites/lehigh/ssh/id_ed25519` |
| Inventories | `tree/sites/newark/inventory` | `tree/sites/lehigh/inventory` |
| Native add-on backups / reserved cabin backup root | `tree/sites/newark/backups` | `tree/sites/lehigh/backups` |
| UniFi audit | `tree/sites/newark/unifi/audit.jsonl` | `tree/sites/lehigh/unifi/audit.jsonl` |

Newark's existing `.ssh` compatibility link remains valid. Historical backups,
inventories and UniFi audit logs are retained in their previous locations; none
are moved or deleted. `addon-state-backup` now writes new native add-on backups
under Newark's site directory. It remains a Newark-only operation because its
add-on selection is based on Newark's installed repository stack.
The legacy YAML config-backup recipes still use their existing Newark-only
`new-hass-configs/backups` directory.

The new private directories are created only when their operation needs them.
`checkout-state backup` includes them because it captures the external `tree`.
The existing encrypted workstation recovery master is unchanged. This does not
extend the private module's separately allowlisted SOPS credential escrow;
enroll new cabin credentials there in a later reviewed recovery checkpoint.
See [workstation recovery](../setup/disposable-checkout.md).

`SITE=<site> just ha-ssh-key-create` uses that site's key after its endpoint is
commissioned. The matching `ha-ssh-key-copy` remains human-only. A dedicated-key
authentication failure stops the workflow; never substitute another site's
key, API token, host or browser session.

## UniFi

Both appliances use a controller-local site ID of `default`; that string does
not distinguish the physical sites. The launcher selects the controller and
credential together:

| `SITE` | Controller | MCP environment credential | Tools |
| --- | --- | --- | --- |
| `newark` | `192.168.1.1:443` | `UBIQUITI_API_KEY` (existing setting) | Existing approval-gated network profile |
| `lehigh` | `192.168.8.1:443` | `UBIQUITI_LEHIGH_API_KEY` | Read-only network profile |

Use two distinct MCP registrations, setting `SITE` in each server's environment.
An already running Newark connector does not change when a shell changes SITE.
The Lehigh launcher refuses to reuse the Newark key and its policy removes
write tools, even if callers supply confirmation flags. Credentials remain in
user-managed MCP settings; `site-info` prints only variable names.
The launchers share the pinned upstream package and non-secret caches.

The [UniFi approval policy](../../network-infra/unifi-mcp/POLICY.md) is unchanged.
Cabin write enablement and each concrete mutation, including any temporary WAN
block and rollback, require the existing explicit approval process. This change
does not install a connector, provision an API key or verify Lehigh API access.

## Cabin commissioning handoff

December 6, 2026: this Mac's active `en0` reported `192.168.8.177/24`, matching
Lehigh. The command sandbox denied the default-route and DHCP inspection and
did not expose DNS configuration. Gateway/DNS behavior, Lenovo identity, booted
OS and HA endpoint remain unverified. `checkout-prepare` was also denied access
to update the external state directory; existing links were retained.

Next, verify the Mac's gateway and DNS, identify the Lenovo in the Lehigh
controller and corroborate its hardware and booted OS locally. Only then record
the cabin hostname/address in the registry and enable HA access. Any DNS or
reservation change needs its concrete UniFi approval first.

Continue the IH-OW103-101 pilot with only the new plug: verify supported LAN
control, map both physical sockets, test each with plug-only Internet isolation,
record onboarding cloud dependencies, create the separate cabin HomeKit bridge
and test Siri. Then write the existing-device migration sequence and stop.
That plan must distinguish Siri from a separately tested local voice path for
lights and timers. Neither plug commissioning nor existing-device migration is
part of this repository preparation.

## Offline verification

`just sites-test` checks defaults, per-site isolation, DNS mismatch rejection,
uncommissioned-host refusal and the real Just command guards without contacting
a controller. The UniFi launcher tests use synthetic credentials and an inert
package runner. Run the normal `just test` and `just wiki-check` before release,
plus the separate HA, UniFi, DNS and Plex suites. See the
[test plan and validation record](sites-validation.md) for exact scope and
remaining live checks.
