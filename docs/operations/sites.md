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
| `newark` (default) | 300 Newark | `192.168.1.0/24` / `192.168.1.1` | `http://hass.home.arpa:8123`, expected `192.168.1.163` | `new-hass-configs` |
| `lehigh` | Cabin | `192.168.8.0/24` / `192.168.8.1` | `http://homeassistant.cabindomain`, expected `192.168.8.137` | `sites/lehigh/home-assistant` |

The Newark address comes from established inventory. `hass.home.arpa` always
identifies Newark. Select the cabin with `SITE=lehigh` and its registered
hostname. Choosing `SITE` changes only the tools' destination. Keep
`homeassistant.local` out of site selection.

Use [Lehigh device setup](lehigh-device-setup.md) to pair and test a new
compatible iHome, Geeni or Merkury device from the cabin network.

## Access paths

Use the trusted LAN at each site for direct HA administration, SSH, and
inventory. Use the existing Safari UniFi Site Manager session for read-only
console inspection. See the [December 6 verification](sites-validation.md#site-access-and-lehigh-recovery-follow-up).

| Client and target | Expected result |
| --- | --- |
| Newark trusted LAN → Newark HA and wiki | The Newark gateway resolver returns `hass.home.arpa` → `192.168.1.163` and `wiki.home.arpa` → `192.168.1.66` over UDP and TCP. HA listens on 8123 and accepts the Newark profile. |
| Lehigh trusted LAN → Lehigh HA | The Lehigh gateway resolver returns `homeassistant.cabindomain` → `192.168.8.137` over UDP and TCP. HA listens on 80 and accepts the dedicated Lehigh identity. |
| Newark trusted LAN → Lehigh HA | On December 9, a Newark DHCP client resolved `homeassistant.cabindomain` to `192.168.8.137` through system DNS and the Newark gateway over UDP and TCP. Cabin HA returned HTTP 200 by name. |
| Lehigh trusted LAN → Newark `home.arpa` | The Lehigh gateway has active forwarders to Newark NAS and HA AdGuard. A Lehigh DHCP client received `hass.home.arpa` → `192.168.1.163` and `wiki.home.arpa` → `192.168.1.66` over UDP and TCP. Both returned HTTP 200 by name. The HA receiver logged fresh client UDP questions. |
| Lehigh trusted LAN → Newark `home.rytim.com` | The Lehigh gateway forwards `home.rytim.com` to both Newark AdGuards. Exact A and empty AAAA checks for five protected names passed over UDP and TCP after adding the second forwarder. The shared HTTPS checks passed. |
| Safari → UniFi Site Manager | Select **300 Newark Cloud Gateway Max** or **2117 Lehigh UDM** and confirm the console title before reading clients. The controller-local site ID `default` is shared. |

Before and after cross-site work, run the read-only probe on a Mac connected
to the relevant trusted LAN. The source argument identifies the client LAN.
The probe checks the local route and reports system DNS, explicit gateway
queries, and direct HTTP/TLS observations in JSON.

```sh
just --no-dotenv site-acceptance lehigh baseline
just --no-dotenv site-acceptance newark baseline
```

Use `controls` for a quick public HTTPS, local DNS and local HA check, and
`shared` to require the shared names and service responses after rollout.
For source preservation and resolver identity, correlate client observations
with evidence at the receiving host.
[December 7 baseline](sites-validation.md#cross-site-network-and-controller-baseline) ·
[Newark DNS pilot](sites-validation.md#newark-dns-pilot) ·
[Lehigh `home.arpa` pilot](sites-validation.md#lehigh-dns-pilot) ·
[Lehigh `home.rytim.com` pilot](sites-validation.md#lehigh-protected-name-dns-pilot)

Site Magic advertises both trusted LANs. Use the registered HA identity and
stop before authentication if DNS is missing, mixed or returns a foreign
address. Keep the cabin migration on its local HA path. Any live UniFi change
needs concrete approval. The DNS runbook records each active rule and its
pause-only rollback. Lehigh has two forwarders for both Newark suffixes.
The three `home.arpa` failure and recovery drills passed on December 8.
Newark verified a fresh production DNS-01 renewal on December 8. On December
9 the Newark DHCP client passed the shared acceptance suite. The Lehigh
gateway capture confirmed receipt and replies for the Newark `cabindomain`
forwarder over UDP and TCP. A temporary name published at Lehigh also resolved
through Newark's existing forwarder and the DHCP client's system DNS. The
record was removed and both sites' controls recovered.
[Certificate renewal](household-identity.md#names-and-certificate-trust) ·
[Newark DHCP acceptance](sites-validation.md#newark-dhcp-acceptance) ·
[Lehigh DNS receiver check](sites-validation.md#lehigh-dns-receiver-check) ·
[Owner-published DNS test](home-dns.md#lehigh-owner-published-name-test) ·
[Lehigh drill evidence](sites-validation.md#lehigh-dns-and-tunnel-failure-drills)
[Site Magic mesh](unifi-post-migration.md#lehigh-site-magic-mesh) ·
[Cross-site DNS](home-dns.md#cabin-lehigh-access) ·
[UniFi approval policy](../../network-infra/unifi-mcp/POLICY.md)

## Home Assistant and deployment

`ha-state`, `ha-call` and `ha-inventory` use the selected HA profile and its
dedicated SSH key. The registry defaults the HTTP port to 8123 and records
port 80 for Lehigh. Before authentication the shared API client checks that the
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
env -u HASS_TOKEN SITE=lehigh just --no-dotenv ha-inventory
```

Use the same token removal and `--no-dotenv` for Lehigh `ha-state` and
`ha-call` when the Mac has the Newark token in its environment or the root
`.env`. Lehigh uses the dedicated SSH key. Inventory output belongs to the
selected site's private directory and preserves the legacy Newark generator
input files and existing inventory snapshots.

Supply `SITE=newark` or `SITE=lehigh` for a live Home Assistant deployment.
Both `SITE=newark just deploy` and `just SITE=newark deploy` select Newark.
The same requirement applies to verbose deployment, direct Talos deployment,
and Newark's direct config apply and force-deploy commands. Read-only site
workflows and deployment previews keep the Newark default.

| Operation | Newark | Lehigh |
| --- | --- | --- |
| Prepare a fresh checkout | `just checkout-prepare` recreates controller links and checks private modules before deployment. | The package driver uses tracked cabin sources and the cabin's external backup and identity paths. |
| Fetch configuration | `just fetch-config` uses the dedicated Newark key and preserves generated and private inputs. | The package preview reads the live bootstrap and managed package over the cabin's dedicated SSH connection. |
| Preview and validate | `just deploy-dry-run` previews the add-on plan. `just -f new-hass-configs/Justfile check` compares generated config and validates it in isolated matching Core. | `SITE=lehigh just deploy-dry-run-verbose` shows the package candidate. `SITE=lehigh just lehigh-deploy-validate` authenticates a protected backup and validates the candidate in matching Core. |
| Apply | `SITE=newark just deploy` runs the Newark add-on and config prechecks. It validates the config candidate in matching Core, activates it under a recovery lock, and publishes the wiki after success. | `SITE=lehigh just deploy` applies the approved package and its managed include after a protected backup has been validated. Add-on arguments and force deployment are refused. |

Talos, config fetch and reconciliation, Z-Wave, area and catalog tools,
HomeKit reconciliation, NAS and DNS tools, and private modules require Newark.

### Newark configuration activation and recovery

Use `just -f new-hass-configs/Justfile check` for the read-only preview and
matching-Core validation. The standard deploy skips the Home Assistant
config phase when it finds no changes. The config activation and add-on
deployment are separate phases.

Every config activation, including `deploy-apply` and force deploy, freezes
the prepared files into a private candidate archive. Local Podman or Docker
runs the installed Newark Core version with networking disabled and the
candidate mounted read-only alongside the live inputs needed by the checker.
Validation happens before upload. A Core upgrade or a changed upload
aborts activation before any managed files are written. Run the command
again to validate a fresh candidate.

When the NAS backup health receiver choice is unknown after minimal checkout
recovery, the preview and deploy leave its installed package in place. The
checker uses a private copy of the installed package when it exists. The
uploaded archive contains only managed files. Under the activation lock,
the expected presence and contents of the retained receiver must still
match the validated input. A changed receiver stops activation. If it has
changed during an attempted restart, rollback keeps its recovery copy for
operator review. Use the [checkout recovery guide](../setup/disposable-checkout.md#reconnect-a-prepared-checkout)
to manage or deliberately remove the receiver.

The config phase uploads the checked archive to a private staging directory
on Newark. Under the configuration lock it requires a healthy baseline,
verifies the archive's SHA-256 and the installed Core version, and saves
the selected configuration files under
`/config/.recovery-newark-deploy.*/previous/`. The live file selection
covers the same YAML, JSON, shell files and light profiles used in the
preview. Secrets, native state, installed custom integrations and protected
recovery files stay out of the sync and recovery copy. The copy complements
the separate protected Home Assistant native backup described below.

The activation checks the synced files with Supervisor before restarting
Core. After restart it checks Supervisor's Core stats, the local Core
API's authentication response and the deployed file contents. A failed
sync or Supervisor check restores the earlier managed files. If restart
was attempted, rollback also checks the restored configuration, restarts
Core and waits for health. The command reports failure even after a
successful rollback.

If rollback cannot finish or the managed files changed after the candidate
sync, the command reports the recovery directory and further activations
stop. Preserve that directory. On the verified Newark host, compare its
`previous/` files with the current managed files and review the change
before completing recovery. Verify Supervisor's configuration check, Core
health and the affected behavior before removing the recovery directory
and retrying. After an interrupted deployment, check for a retained copy
before taking another backup or applying a new candidate.

## Credentials, private state and backups

Paths are relative to `SMARTHOME_STATE_DIR`, which defaults to
`~/.local/share/smarthome` and must be outside the checkout:

| Input or evidence | Newark | Lehigh |
| --- | --- | --- |
| Dedicated HA key | `tree/.ssh/id_ed25519_codex_smarthome` (preserved identity) | `tree/sites/lehigh/ssh/id_ed25519` |
| Inventories | `tree/sites/newark/inventory` | `tree/sites/lehigh/inventory` |
| Native backups | `tree/sites/newark/backups` | `tree/sites/lehigh/backups` |
| Scoped HA backup password envelopes | `tree/sites/newark/recovery/native-backup-keys` | `tree/sites/lehigh/recovery/native-backup-keys` |
| UniFi audit | `tree/sites/newark/unifi/audit.jsonl` | `tree/sites/lehigh/unifi/audit.jsonl` |

Newark's existing `.ssh` compatibility link remains valid. Historical backups,
inventories and UniFi audit logs are retained in their previous locations; none
are moved or deleted. `addon-state-backup` now writes new native add-on backups
under Newark's site directory. It remains a Newark-only operation because its
add-on selection is based on Newark's installed repository stack.
The legacy YAML config-backup recipes still use their existing Newark-only
`new-hass-configs/backups` directory.

The Newark HA-only native backup follows the same archive and separate age
envelope pattern as Lehigh. The December 9 isolated restore verified the YAML,
Nest credential and thermostat entries, registries, and HomeKit pairing.
[Newark recovery runbook](nest-integration.md#newark-home-assistant-recovery)

The new private directories are created only when their operation needs them.
`checkout-state backup` includes them because it captures the external `tree`.
The dedicated Lehigh SSH pair also has a site-scoped restore from the private
SOPS vault. Ordinary SSH uses the recovered identity directly. See
[Home Assistant credential recovery](household-identity.md#home-assistant-credential-recovery)
and [workstation recovery](../setup/disposable-checkout.md).

`SITE=<site> just ha-ssh-key-create` uses that site's key after its endpoint is
commissioned. The matching `ha-ssh-key-copy` remains human-only. A dedicated-key
authentication failure stops the workflow; never substitute another site's
key, API token, host or browser session.

### Lehigh configuration and recovery

| Configuration | Newark owner | Lehigh owner |
| --- | --- | --- |
| `/config/configuration.yaml` | `new-hass-configs/configuration.yaml` and the Newark deploy workflow | The cabin installation owns the bootstrap. The first package deployment adds one reviewed named include. |
| Packages | `new-hass-configs/packages/`, loaded by the Newark bootstrap | The repository owns only `/config/packages/smarthome.yaml`, sourced from `sites/lehigh/home-assistant/packages/smarthome.yaml`. |
| Automations | The TypeScript generator owns `generated/automations.yaml`, Git owns `manual/automations.yaml`, and the HA UI owns `automations.yaml`. The external controller copy of `automations.yaml` is a private sync snapshot. | The HA UI owns `automations.yaml`. |
| Scripts, scenes and generated helpers | The TypeScript generator in `new-hass-configs` owns `generated/`, the component's `scripts.yaml` and `scenes.yaml`, and the helper include `generated/input_text.yaml`. Git owns the manual scene source. | The HA UI owns `scripts.yaml` and `scenes.yaml`. |
| Secrets and native state | The Newark installation owns runtime `secrets.yaml`, `.storage`, UI config entries and pairing. The controller's private `secrets.yaml` is a recovery input. | The cabin installation owns runtime `secrets.yaml`, `.storage`, UI config entries, Tuya Local settings and the separate HomeKit pairing. |
| Custom integrations and backups | The host owns installed custom integrations and native backups. Controller backup directories and inventory snapshots are private recovery or discovery evidence. | The cabin host owns the approved custom integration installation. Record its version and archive checksum and preserve native configuration in a protected backup. |

From the repository root, regenerate the Newark files with the pinned Node runtime and the component Justfile.

```bash
bash -c 'source talos/scripts/nvm_use.sh && just -f new-hass-configs/Justfile generate'
```

The paired **Lehigh Cabin Bridge** exports **Kitchen Lights** with the 14
Tuya Local fixtures and four lamp outlets. The lamp outlets are Kitchen Fancy,
Kitchen Countertop, Kitchen Seating and Kitchen Under Cabinet. The bulbs can
also be controlled individually in Home Assistant. Kitchen Countertop and
Kitchen Seating use Kitchen Foo channels 3 and 4. The strip's protected
power feeds remain outside the lighting groups.

Use the six named `light` entities for automations and Home Assistant
Assist. The four kitchen adapters are `light.kitchen_fancy_lamp`,
`light.kitchen_countertop_lamp`, `light.kitchen_seating_lamp` and
`light.kitchen_under_cabinet_lamp`. Living Room uses `light.cabin_light`
and Bedroom uses `light.bedroom_closet`. Each adapter controls one known
lighting outlet. Its source switch is hidden from everyday Home Assistant
views and excluded from Assist. Apple Home uses **Display As → Light** on
the six existing paired accessories so room light commands include them.
The original bridge entries carry their existing pairing and room assignments.

**Inside Lights** includes Kitchen Lights, Dining Nook, Spiral Lamp, Cabin
Light and Bedroom Closet. **Yard Lights** is a separate on/off accessory
backed by the Ring MQTT transformer. FlowDec6's two sockets retain their
paired accessories while out of use. Yard Lights, the inactive Stair Lights
fixture and the pilot sockets are outside the indoor group scope.
Spiral Lamp is in Office, and Cabin Light is in Living Room.

Use “Hey Siri, turn on Inside Lights” for the indoor group and “Hey Siri,
turn on Kitchen Lights” for the kitchen. A HomePod can interpret “turn on the
lights” in its own room. Apple Home manages room assignments and cached
accessory names. Match the bridge accessories to the physical rooms there.
[Apple's Siri control guide](https://support.apple.com/en-us/105027)

Close Smart Life and Geeni on phones connected to the cabin LAN before a
Core restart. If the outlets show unavailable afterward, close the apps and
reload the affected Tuya Local entries. A phone app can occupy a device's
local connection. If a reload is insufficient and the configured endpoint
still accepts TCP, disable and re-enable only the affected integration
entry. Give the old session a few seconds to close before re-enabling.
This recovered the five legacy devices on December 8 without changing
their addresses, keys, protocols, or relay states. Check Kitchen Foo's
channel states before and after maintenance, and use only Kitchen
Countertop for switch tests.
[December 8 outlet recovery](sites-validation.md#lehigh-legacy-lamp-recovery)

The sixteen Tuya Local bulbs in the kitchen, Dining Nook and Spiral Lamp use
`Auto` for their host so they can discover their current LAN addresses by
device ID. The package queues one reload for each bulb that stays unavailable
for two minutes after reporting a valid state. This gives the bulb a fresh
lookup even if another device now answers at its former address. The queue
rechecks the bulb before reloading, and a reload can only repeat after the
bulb recovers and loses availability again. For a persistent outage, close
the phone apps and check power and LAN discovery. Compare the advertised
device identity with the existing Tuya Local entry before changing its
options. See the [December 7 recovery record](sites-validation.md#lehigh-tuya-address-recovery).

The 14 kitchen bulbs and Spiral Lamp use the Merkury BW904 profile. Their
white channel supports brightness but has no independent temperature
control. Dining Nook has tunable white with a 2700 K warm endpoint. The
installed bulbs report no configurable startup setting through Tuya Local
or the official cloud integration. In the December 8 trial, all 14 kitchen
bulbs returned to their previous 13% brightness in visually warm white after
a ten-second wall-switch cut. The wall switch has no Home Assistant state
entity, and the cut did not trigger the reconnect automation. Applying a
brightness preset after power returns would require a separate switch or
circuit signal.

The Spiral Lamp and Dining Nook trials are pending. For each trial, verify
that the switch isolates the intended fixture. Start with the bulb visibly
dim or colored, switch it off for 10 seconds, then switch it back on once.
Compare the immediate visible output with a fresh device read. Multiple
rapid cycles can enter pairing mode.
[Lehigh bulb startup validation](sites-validation.md#lehigh-bulb-startup-validation)

On the December 6 cabin bootstrap, the one-time include adds the following
mapping. The existing frontend themes, `automations.yaml`,
`scripts.yaml` and `scenes.yaml` includes stay in place.

```yaml
homeassistant:
  packages:
    smarthome: !include packages/smarthome.yaml
```

If `homeassistant` or `packages` already exists as a mapping, add only the
missing keys under it and preserve its other entries and comments. Treat the
identical include as already present. A conflicting `smarthome` entry or a
tagged, indirect or otherwise ambiguous parent needs a fresh preview and review.
Preview the package and bootstrap edit together. The protected Terminal & SSH
app mounts the directory at `/homeassistant` and exposes `/config` as its
compatibility link. The driver recognizes that exact link and refuses linked
managed files or a linked packages directory.
The [configuration packages documentation](https://www.home-assistant.io/docs/configuration/packages/)
describes Home Assistant's named includes and merge rules. See the
[ownership check](sites-validation.md#home-assistant-configuration-ownership)
for the observed configuration and historical copies.

1. Before the first deployment and each device wave, verify `SITE=lehigh`,
   the registered name and address, and the dedicated SSH identity. Create a
   protected Supervisor partial backup of **Home Assistant** with the database
   excluded and no apps or shared folders selected. Use a local backup
   location. Preserve its version, component selection, and protected flag
   with the SHA-256. Transfer the encrypted archive from `/backup` to the
   external Lehigh backup directory and compare both checksums. Store the
   backup's matching password in a separate age envelope under the Lehigh
   recovery directory. The envelope uses the existing workstation recovery
   master. Keep the master in its separate recovery custody.
   [Supervisor backup API](https://contributors.home-assistant.io/apps/supervisor-api/backups/#post-backupsnewpartial)
2. Dry-run the restore in a fresh owner-only directory with no running HA or
   access to either home's devices. Use the matching password and SecureTar
   to authenticate the Home Assistant payload. Check for the expected
   bootstrap, included automation/script/scene YAML, and any dependencies used
   by that candidate. Compare the staged files to source hashes from Lehigh.
   Validate expected registry files without exposing their contents. Record
   the checks beside the encrypted archive and remove the temporary plaintext
   when finished.
3. For a configuration regression, revert the reviewed file and include
   changes first. For recovery of lost integration or registry state, use
   Supervisor's partial restore with only Home Assistant selected and the
   corresponding archive password. This replaces HA configuration and
   restarts Core. For replacement hardware, start on a disconnected HAOS
   install with sufficient space and a compatible Core version. Test the
   restore before reconnecting it to the cabin network. App configurations,
   recorder history, and shared folders need separate backups if required.
   Recover the Lehigh SSH identity from SOPS or workstation state and have Ryan
   re-enroll it if required. Verify the registered hostname, dedicated access,
   config entries, and approved cabin device and HomeKit behavior before
   resuming a wave.

The December 6 drill verified the encrypted configuration archive and restored
files into a temporary directory. See the [drill record](sites-validation.md#site-access-and-lehigh-recovery-follow-up)
and [Home Assistant backup documentation](https://www.home-assistant.io/common-tasks/general/backups/).

### Deploy the Lehigh package

From the trusted cabin LAN, preview the package and its named include together.
The preview reads the bootstrapped paths and reports the candidate digest.
It keeps configuration values off the terminal.

```sh
SITE=lehigh just deploy-dry-run-verbose
```

Review the repository package and the reported include. For a changed deployment,
prepare the protected HA-only partial backup described above. Keep the host
archive's filename when copying it to the Lehigh `backup_root` printed by
`just SITE=lehigh site-info`. Put the matching password envelope under
`recovery/native-backup-keys` with the same filename stem and an `.age` suffix.
Validate the archive and candidate, then pass the approved preview digest to
the deploy recipe.

```sh
SITE=lehigh LEHIGH_DEPLOY_BACKUP=/absolute/lehigh/backups/backup-name.tar \
  just lehigh-deploy-validate
SITE=lehigh LEHIGH_DEPLOY_APPROVAL='<reviewed-hex-digest>' just deploy
```

The driver matches the off-host archive checksum to the host and authenticates
an isolated restore. YAML, custom integration files, themes and the three
main configuration registries must match the starting snapshot. Podman or
Docker runs the official matching Core version with networking disabled in
the isolated copy. `lehigh-deploy-validate` opens the age password envelope and
records the validated inputs in the external Lehigh `deployments` directory.
`deploy` rechecks the receipt and archive checksum and uses the dedicated SSH
key for activation.

The target transaction rechecks the version and dependencies under its lock,
stages the candidate, and runs Supervisor's `ha core check` before restarting.
Supervisor checks its live `/config` tree, so the isolated Core validation
precedes the file updates. The baseline checks Supervisor's Core stats and
Core's authenticated HTTP boundary. A rejected check restores the managed
files before restart. A failure during restart restores those files and
attempts to recover the earlier Core configuration. A rollback conflict
retains the recovery copy on the host. A repeat with identical files skips
the backup, validation and restart. [Home Assistant configuration checker](https://www.home-assistant.io/docs/tools/check_config/)

#### Check Lehigh rollback after a failed deployment

Start with the outcome printed by the failed apply.

- **`Lehigh deployment failed and restored the managed files`** means the
  transaction restored the prior package and bootstrap where it made changes.
  If it had attempted a Core restart, it also passed Supervisor's check on the
  restored configuration, restarted Core and waited for the health check.
  The apply still failed.
- **`Lehigh rollback needs intervention`** means the host retained a recovery
  directory. On the verified Lehigh host, use the dedicated SSH path described
  in [Access paths](#access-paths) to inspect
  `/homeassistant/.smarthome-deploy.*` (`/config/.smarthome-deploy.*` through
  the compatibility link). It blocks another activation with
  `A previous Lehigh deployment requires recovery`. Preserve the directory and
  compare any retained `config-old` and `package-old` with the active
  `configuration.yaml` and `packages/smarthome.yaml`. A conflict can mean
  someone changed a file during the transaction. Keep those edits available
  for comparison and use the protected baseline backup for any original that
  has already been moved back. If the connection dropped before you saw the outcome, check for this
  directory before retrying.

On that same host, confirm `ha core check` passes and `ha core stats --raw-json`
reports `"result": "ok"`. An unauthenticated request to Core's own
`http://homeassistant:<port>/api/`, using the port from
`ha core info --raw-json`, should return **HTTP 401**. Compare the active
package and named include with the intended recovered configuration, including
absence if a first install was rolled back. Verify the affected entities and
automations are available and behave as expected. If intervention is required,
resolve the file or Core failure and verify these checks before clearing the
recovery directory and retrying.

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

Cabin write enablement and each concrete mutation, including any temporary WAN
block and rollback, require the explicit approval process. Safari is the
verified Lehigh access path. A separate Lehigh MCP registration remains optional
unless the work specifically requires API access.

## Cabin commissioning handoff

Sign in to the Lehigh Home Assistant web interface as `smartcabin`. The
dedicated SSH user is `root`.

On December 6, 2026, the Mac verified `en0` on `192.168.8.0/24` and
`192.168.8.1` as its default gateway, DHCP server and DNS resolver. Public
DNS worked over UDP and TCP. The Lehigh resolver returned `NXDOMAIN` for
`hass.home.arpa` and `wiki.home.arpa` over both transports, so the Newark HA
profile stopped at hostname verification. That check preceded the December 7
forwarding change. [Lehigh DNS pilot](sites-validation.md#lehigh-dns-pilot)

Safari reached the Lehigh client inventory through UniFi Site Manager. The
cabin DNS name `homeassistant.cabindomain` points to a wired client on gateway
LAN port 2 that UniFi labels `Hardkernel Odroid C2`. The Mac matched the
client's Ethernet address and received its Home Assistant service advertisement
on the cabin LAN. The Observer reported a connected, healthy, supported
Supervisor, which identifies the supported Home Assistant OS installation.
Ryan confirmed the Lenovo's Ethernet cable terminates at gateway LAN port 2.
Home Assistant responded over the advertised HTTP port 80. The registry
records the verified cabin endpoint. Ryan enrolled the dedicated Lehigh key
in the official Terminal & SSH app and approved enabling TCP port 22. The Mac
authenticated with that key and verified Home Assistant OS 18.4 on
`generic-x86-64`. Any reservation or DNS change needs concrete approval under
the UniFi policy.

Geeni, iHome and Alexa serve Lehigh only.
[December 6 cabin inventory and voice checks](sites-validation.md#lehigh-geeni-and-alexa-inventory)

The [outdoor plug pilot](sites-validation.md#flowdec6-local-control-and-first-package-deployment)
verified both sockets over the LAN and through the separate cabin HomeKit
bridge. Apple Home worked with the tested devices denied Internet. Siri worked
online and failed to resolve the outlet names during the offline test.
`smarthome-02t` tracks the offline Siri follow-up. For existing-device
migration, see `smarthome-90w` and the private crosswalk at
`sites/_shared/migration/geeni-alexa/crosswalk.md` in the external smarthome
state tree. The device waves are closed within the accepted
[Lehigh WAN test scope](sites-validation.md#lehigh-device-only-wan-test).
The [Assist commissioning sequence](#lehigh-assist) covers local voice
and timer tests.

### Lehigh HVAC

Home Assistant manages LG ThinQ and Google Nest through UI entries. The
Cabin Nest (`climate.cabin_cabin`) supports Heat and Off. The four LG units
are assigned to Office, Guest Room, Living Room and Bedroom. The integrations
use their respective vendor clouds. Physical control was verified at the
Nest wall thermostat and the living-room LG remote. Resolve which equipment
serves each zone before creating shared HVAC schedules or automations.
[December 7 HVAC field verification](sites-validation.md#lehigh-hvac-field-acceptance)

For Nest maintenance, use the cabin-only Google grant, OAuth application
credential and Lehigh Pub/Sub topic and subscription. If state reads work but
updates stop, check delivery on that subscription. For ThinQ reauthorization,
review the account's device scope before replacing the token. Use the
[Lehigh recovery procedure](#lehigh-configuration-and-recovery) to protect
existing UI entries and pairing before maintenance. For restore-point names
and rollback evidence, see the HVAC field record under `sites/lehigh/inventory`
in the external smarthome state tree.

#### Cabin Nest in Apple Home

The paired **Lehigh Cabin Bridge** exports `climate.cabin_cabin` as a
Thermostat through the explicit allowlist and `type: thermostat` in
`sites/lehigh/home-assistant/packages/smarthome.yaml`. The
[December 7 deployment check](sites-validation.md#cabin-nest-homekit-deployment)
verified the bridge identity, pairing and accessory IDs. Use the
[guarded package deployment](#deploy-the-lehigh-package) for changes.

Verify one thermostat in the intended Apple Home room, then check the current
and target temperatures and make a reversible Apple Home setpoint change.
Confirm the target in Home Assistant and at the thermostat or in Google Home,
restore it, and verify that the restored value reaches Apple Home. Apple Home
uses the local bridge and Home Assistant still uses Google Device Access for
Nest control. To roll back the exposure, remove the Nest allowlist entry and
its `entity_config` entry through the same deployment workflow.
[Home Assistant HomeKit Bridge](https://www.home-assistant.io/integrations/homekit/#climate-accessory-type)

#### LG units in Apple Home

The paired **Lehigh Cabin Bridge** exports **Living Room LG**, **Office LG**,
**Guest Room LG**, and **Bedroom LG** through its explicit entity allowlist.
The four units use the Heater Cooler accessory type for mode, temperature,
fan speed and swing control. Apple Home connects to the local bridge. Home
Assistant sends commands through the LG ThinQ cloud. The
[December 7 rollout](sites-validation.md#remaining-lehigh-lg-homekit-rollout)
used Living Room as the representative Apple Home control test.

Pilot changes with **Living Room LG**. Check that its tile shows the current
temperature, mode and target. Test one reversible adjustment and verify the
readback in Home Assistant and on the unit or in ThinQ. Restore the original
target. For rollback, remove the affected LG allowlist and `entity_config`
entries through the [guarded package deployment](#deploy-the-lehigh-package).

### Lehigh Assist

Commission local Assist for cabin light control and kitchen timers. Paid
Alexa linking to Home Assistant is deferred (`smarthome-e0k`). Keep existing
Alexa skills, routines and vendor links in service. Review legacy cleanup
separately after accepting replacements (`smarthome-03r`). Use the built-in Home
Assistant conversation agent, local Speech-to-Phrase and Piper for the initial
English pipeline. Evaluate local Whisper if named timers or required phrases
fail with Speech-to-Phrase. The cabin's Core 2026.10.4 supports voice timers on
a compatible satellite. The dashboard timer list in Core 2026.12 is optional.
[Local Assist setup](https://www.home-assistant.io/voice_control/voice_remote_local_assistant/) ·
[Voice timer commands](https://www.home-assistant.io/voice_control/builtin_sentences/#timers) ·
[Core 2026.12 timer changes](https://www.home-assistant.io/blog/2026/12/02/release-202612/#your-voice-timers-now-in-home-assistant)

1. Assign one timer-capable voice satellite to the Kitchen and select
   **Lehigh Local**. Home Assistant Voice Preview Edition can be onboarded
   from a browser over the Lenovo's Bluetooth adapter. If rebuilding the
   pipeline, take a fresh configuration backup, start the Speech-to-Phrase
   and Piper apps, add both Wyoming integrations, and select them in a
   dedicated pipeline with the built-in Home Assistant conversation agent.
   [Satellite onboarding](https://voice-pe.home-assistant.io/)
2. Review Assist's automatic exposure setting and current exposures before
   adding the first verified lighting load. Expose reviewed lights and scripts
   individually. Exclude the strip master, non-lighting outlets, appliance and
   speaker power feeds, smart-bulb power feeds and duplicate cloud entities.
   Review the two legacy routine phrases and their intended light targets
   before creating any replacement automation.
   [Assist entity exposure](https://www.home-assistant.io/voice_control/voice_remote_expose_devices/)
3. From the Kitchen satellite, turn one verified light on and off, then check
   reviewed Kitchen Lights group. Start a short timer, ask for its status
   and verify the audible expiry. Start another and cancel it. Repeat with
   WAN unavailable for the tested path and the cabin LAN intact during an
   approved test window. Record the physical light and timer results.
   Test Apple Home and Siri against the separate cabin bridge.
4. If the voice trial fails, restore the previous Assist exposure settings
   and remove any pipeline, integration, app or satellite added solely for
   the trial. Follow the
   [Lehigh recovery procedure](#lehigh-configuration-and-recovery) if a
   configuration restore is needed.

## Offline verification

`just sites-test` checks defaults, per-site isolation, DNS mismatch rejection,
uncommissioned-host refusal and the real Just command guards without contacting
a controller. The UniFi launcher tests use synthetic credentials and an inert
package runner. Run the normal `just test` and `just wiki-check` before release,
plus the separate HA, UniFi, DNS and Plex suites. See the
[test plan and validation record](sites-validation.md) for exact scope and
remaining live checks.
