# Google Nest integration

This document records Newark's Google Nest integration. Home Assistant's UI
manages the integration and stores its runtime configuration under `.storage`.
The cabin uses a separate [Lehigh Nest integration](sites.md#lehigh-hvac).

## Current topology

The integration was rebuilt and verified on 2026-08-27.

| Component | Current value |
| --- | --- |
| Home Assistant entry | `300 Newark` |
| Google Cloud project | `newark-hass-integration` |
| OAuth client name | `Home Assistant Nest` |
| Device Access project | `hass-integration-300-ewr` (`7fb41b07-c100-49b6-b3a8-752d8b4ff97f`) |
| Pub/Sub topic | `projects/newark-hass-integration/topics/home-assistant-nest` |
| Pub/Sub subscription | `projects/newark-hass-integration/subscriptions/home-assistant-nest-sub` |

The OAuth client secret, Google refresh token, and Home Assistant application credential must remain in their respective secret stores. Do not copy them into this repository or diagnostic output.

Google Device Access is authorized for the four thermostats and their home/room metadata. The Pub/Sub topic and subscription provide event-driven updates to Home Assistant.

## Home Assistant entities

The devices are assigned to matching Home Assistant areas. Entity IDs were normalized after setup so automations and dashboards do not inherit the duplicated room names generated during initial discovery.

| Area | Climate entity | Temperature | Humidity | Fan timer timeout |
| --- | --- | --- | --- | --- |
| Bedroom | `climate.bedroom` | `sensor.bedroom_temperature` | `sensor.bedroom_humidity` | `sensor.bedroom_fan_timer_timeout` |
| Living Room | `climate.living_room` | `sensor.living_room_temperature` | `sensor.living_room_humidity` | `sensor.living_room_fan_timer_timeout` |
| Office | `climate.office` | `sensor.office_temperature` | `sensor.office_humidity` | `sensor.office_fan_timer_timeout` |
| Kitchen | `climate.kitchen` | `sensor.kitchen_temperature` | `sensor.kitchen_humidity` | `sensor.kitchen_fan_timer_timeout` |

The climate entities support heat, cool, heat/cool, off, fan on/off, and Eco preset control. The Living Room Nest's `hvac_action` attribute starts the external ESPHome heat-pump fans. After a heat call, each cabinet's temperature determines how long its fans keep running. See [`esphome-fancontrollers.md`](esphome-fancontrollers.md).

## Heating schedules and auxiliary heat

`new-hass-configs/packages/nest_heating_schedules.yaml` defines four independent automations: `automation.living_room_heating_schedule`, `automation.bedroom_heating_schedule`, `automation.kitchen_heating_schedule`, and `automation.office_heating_schedule`. Each sets its corresponding thermostat to 73 °F at 08:00 and 60 °F at 22:00 in Home Assistant's `America/New_York` timezone, every day. The 60 °F overnight trial began November 19, 2026; the initial overnight target was 72 °F.

Only the two time triggers can apply a scheduled target. Local, Nest-app and Home Assistant temperature edits persist until the next enabled 08:00 or 22:00 event; for example, a 75 °F adjustment at noon remains in place until the 22:00 change to 60 °F. Native Nest programs can still change the target independently. Heat mode and a non-Eco preset are required at the scheduled time, and matching targets skip the API call. Off, cooling, Eco and unavailable states skip that event with no catch-up. Startup, reconnection, return to Heat mode, preset changes and re-enabling never apply a target between scheduled times. Pause **Scheduled changes** for a hold that should extend past the next event. Each room has its own pause control, and no initial enabled state is forced.

**November 28, 2026 deployment hold:** all four live schedule automations were turned off and verified stopped. The time-trigger-only revision and dashboard wording are prepared locally for a later deployment. This change does not deploy, reload, restart or re-enable anything on Home Assistant. Deployment and resuming schedules require a separate action after the hold.

**Living Room Climate → Room schedules** contains four thermostats and schedule switches. The Heating view retains the living-room graphs and schedule control. Dashboard sources are in `new-hass-configs/dashboards/`; publish through `just --justfile new-hass-configs/Justfile living-room-dashboard`. The [wiki climate guide](../../wiki/content/integrations.md#nest-heating-schedules) includes the combined configuration/dashboard deployment command and comfort/energy methodology.

Native Nest settings were inspected on November 19, 2026. Living Room, Bedroom, and Kitchen report electric auxiliary heat wired to W1. Living Room Heat Pump Balance was changed from Balanced to **Max savings**; Bedroom and Kitchen report Balanced. Office reports a heat pump without an AUX wire/stage and has no Heat Pump Balance option. These are Nest-owned settings, outside the SDM API and Git deployment. The [wiki auxiliary-heat explanation](../../wiki/content/integrations.md#auxiliary-heat-and-heat-pump-balance) records the dated inventory and evidence connecting Sense's Mystery Heat to living-room recovery. The circuit mapping remains an inference.

## Verification

Use the repository-owned Home Assistant client rather than reading secrets from `.storage`:

```sh
just ha-state climate.bedroom
just ha-state climate.living_room
just ha-state climate.office
just ha-state climate.kitchen
```

Refresh the ignored local registry snapshots after device or entity changes:

```sh
just ha-inventory
```

Healthy climate entities should be available and include current temperature, humidity, target temperature, HVAC action, fan mode, and preset mode.

## Newark Home Assistant recovery

Git and the Newark deploy workflow rebuild `configuration.yaml`, packages,
manual automations, and the generated scripts, scenes, automations and helpers.
Home Assistant owns the live UI automations and `.storage` accounts,
application credentials, integration entries, device and entity registries,
and HomeKit pairing and accessory IDs. Recover the controller's SSH identity
and YAML secrets from SOPS. Recover the Nest application credential and
refresh grant from the native archive. [Site ownership table](sites.md#lehigh-configuration-and-recovery) ·
[Home Assistant credential recovery](household-identity.md#home-assistant-credential-recovery)

1. Verify `SITE=newark`, `hass.home.arpa`, and the dedicated Newark SSH key.
   Before editing an integration or bridge, create a protected native partial
   backup at the local Supervisor location. Select only Home Assistant and
   exclude the active recorder database. Copy the archive into
   `tree/sites/newark/backups` under the external smarthome state directory
   and compare its SHA-256 with the Supervisor original. Match the archive
   filename stem to its verification receipt and to the password's `.age`
   envelope under `tree/sites/newark/recovery/native-backup-keys`. Use the
   separate workstation recovery master to open the envelope directly into
   the verifier and check the receipt's archive hash before recovery.
   [Supervisor backup API](https://contributors.home-assistant.io/apps/supervisor-api/backups/#post-backupsnewpartial)
2. Authenticate the Home Assistant payload with SecureTar. Restore and
   inspect the required YAML and native state in an owner-only temporary
   filesystem with networking disabled. Verify the Nest entry links to its
   application credential, the expected thermostats link to their device
   entries, and the paired HomeKit bridge retains its identity and accessory
   allocations. Keep credential values and pairing data out of logs. Keep
   the verified encrypted archive and password envelope in their separate
   locations. Use the [add-on state backup workflow](addon-state-backups.md)
   when the recovery scope includes apps or shared folders.
3. For loss of HA-owned state, stage the native partial restore on an isolated
   HAOS installation with compatible Core and enough space. Select Home
   Assistant only. A native restore replaces Core configuration and restarts
   Core. Verify the restored Nest and HomeKit entries and the bridge's
   pairing state before reconnecting the recovered Newark installation.
   If Google has revoked the grant, open the existing Nest entry under
   **Settings → Devices & services → Nest** and follow its reauthentication
   prompt. Use the same Newark OAuth client and production consent screen,
   the existing Newark Device Access project, and its documented Pub/Sub
   topic and subscription. Confirm the four thermostat entities are available
   and Home Assistant receives one expected state update. If reads work and
   updates stop, check the Newark subscription and use the entry's
   **Reconfigure** flow if the subscription needs repair.
   Use the [HomeKit recovery procedure](homekit.md#recovery) for changes to
   the live bridge's export selection. [Home Assistant restore documentation](https://www.home-assistant.io/common-tasks/general/backups/#restoring-a-backup) ·
   [Nest authentication and subscription troubleshooting](https://www.home-assistant.io/integrations/nest/#troubleshooting)

The December 9, 2026 drill verified backup `50c9a5e5` from Core 2026.11.2.
The Mac's 45,598,720-byte encrypted copy matched the Supervisor SHA-256.
The separate age password envelope opened, SecureTar authenticated the HA
payload, and an incorrect password was rejected. A network-disabled container
restored 21 files into RAM and matched them to the live source hashes.
Validation covered the YAML, account data, populated area/device/entity
registries, Nest application credential and integration entry, all four
thermostats, and the existing HomeKit entries and paired bridge. The active
recorder database and its sidecars were absent. The native archive also
holds separately encrypted Supervisor metadata and a legacy recorder repair
file inside the encrypted HA payload. The isolated check restored neither.
Core returned HTTP 200 before and after capture. The isolated check ran only
the file verifier and had no device access. The private archive and receipt
share the stem `newark-ha-config-20261209T202137Z`.

## Maintenance

- Reauthorize from **Settings → Devices & services → Nest** if Google revokes the grant or Home Assistant reports an authentication issue.
- Rotate the Home Assistant application credential if the OAuth client secret changes. Update the Device Access project to reference the same OAuth client before reauthorizing.
- If live updates stop but entity reads still work, verify that the Device Access project still publishes to the topic above and that the subscription still exists.
- Keep the OAuth redirect URI set to `https://my.home-assistant.io/redirect/oauth`.
- Preserve the concise entity IDs in this document if the integration is removed and re-added.

Official references: [Home Assistant Nest integration](https://www.home-assistant.io/integrations/nest/), [Google Device Access authorization](https://developers.google.com/nest/device-access/authorize), and [Google Device Access events](https://developers.google.com/nest/device-access/subscribe-to-events).
