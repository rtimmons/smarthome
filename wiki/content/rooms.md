# Rooms and device locations

Start with the [Newark room catalog](wiki-reference:rooms). It shows each physical device's area, its identifying entity, the dashboard's speaker/lighting/temperature mapping, and presets that reach across room boundaries. Expand a room's controls and helpers to find its scripts, scenes, automations and intent helpers. Wiki search also finds exact entity IDs. The [lighting catalog](wiki-reference:devices) adds logical names, hardware models and power protections.

## How room assignments work

Home Assistant **areas** describe physical rooms. Fixed Sonos rooms and dashboard selections use the same names, including Patio. Home Assistant geographic zones remain location/geofencing concepts; playback groups remain temporary audio groupings.

Apple Home uses these physical room names too. Its room assignments and cached
accessory names are separate Apple-owned metadata; HA area reconciliation does not
write them. `home-model/homekit-catalog.json` records the reviewed fixture names and
explicit export list. Fixture and preset areas come from the device catalog;
preset labels are shared with the HA script generator. The
[HomeKit runbook](../../docs/operations/homekit.md) explains the separate Home-app
verification and native preset scenes.

The [generated name comparison](wiki-reference:rooms#speaker-names) shows what Sonos speakers reported beside their Home Assistant player/device names and physical areas. Refresh it with `just rooms-verify --record-verification`. Offline speakers remain explicitly unverified; a new wiki build alone does not claim a fresh live check.

Set the area on the physical device so its entities and any ZHA child devices
inherit it. Lights, fans, sensors, switches, diagnostics and disabled endpoints
stay together. Controls without a device, such as room-specific scene scripts,
receive an explicit entity area. The [scene catalog](wiki-reference:scenes)
and HomeKit export list define which controls are available from those surfaces.

### Follow an entity's area

A set entity area takes precedence. With the entity area blank, use the
associated device's area, which may be set on a ZHA child device. If that is
blank too, use its physical parent's area.

![The effective area comes from the first assigned area on the entity, its device or the physical parent. The entity stays unassigned when all three are blank.](wiki-diagram:entity-area-inheritance)

Home Assistant 2026.12 put some ZHA endpoints on separate child devices. A
blank child area can mean the endpoint correctly inherits from its parent.
If the child has an explicit area, the effective lookup uses it, and
`just areas-audit` stops a cataloged placement at **Review child device
area override**. Explicit entity overrides on cataloged devices also stop
the audit. Check the physical parent and the explicit value before changing
either. See the [device placement workflow](../../home-model/README.md#devices-and-entity-placement).

`just homekit-audit` checks the resulting effective fixture area and the
existing Newark bridge. If the area agrees with the catalog but Apple Home
shows a different room, check the accessory's room in Apple Home. The dated
registry receipt and bridge audit verify their own metadata. Apple Home's
room assignments and cached names require a separate check in the app.
[HomeKit reconciliation and verification](../../docs/operations/homekit.md#reconcile-and-verify)

The Dining Room nook stays in **Dining Room**, as confirmed by Ryan on October 16, 2026. Kitchen presets also control it; those are separate facts. Dining Room and Maker Room keep their physical areas even though they have no dashboard tile. The Maker Room Roam belongs to Maker Room but remains outside the dashboard playback/join-all allowlist.

The Move speaker is permanently assigned to **Patio**, as confirmed by Ryan on October 17, 2026. Ryan subsequently renamed the speaker Patio as well; Sonos, Home Assistant, the dashboard and the physical area now all use Patio. Its stable entity ID remains `media_player.move`, and saved Move dashboard selections become Patio on reload. Patio replaces the former Outdoor area, including its lights. The stable area ID and lighting scene family remain `outdoor`, so existing controls continue to work; the Patio selection still shows outdoor weather. Shared infrastructure and whole-home controls remain intentionally unassigned. Unidentified Sense loads remain **location unconfirmed**, per Ryan's instruction. The five named kitchen appliances are assigned to Kitchen. Both retired SHIELD players were removed; Bedroom Chromecast remains.

The unused legacy scenes `scene.scene_001_keypressed2x` and `scene.scene_002_keypressed2x` were removed after Ryan confirmed their retirement on October 16, 2026. They were orphaned registry entries with no remaining configured scene definitions. The catalog records them under Retired. The temporarily removed Outdoor cafe lights keep their desired Patio placement; assigning areas does not restore retired hardware or clear scene exclusions.

## Confirm or correct a location

1. Open a room in the [catalog](wiki-reference:rooms) and find the device's anchor entity.
2. In Home Assistant, open **Settings → Devices & services → Entities**, search that entity ID, then open its device. Confirm the device's area and check that its entities inherit it. Under **Settings → Areas, labels & zones**, browse the corresponding area's members.
3. If a physical location is wrong, update the device entry in `home-model/device-catalog.json`. Keep logical lighting areas in `devices.ts` and known hardware references in the product catalog consistent; tests check that agreement. Update `home-model/rooms.json` only when the dashboard's control mapping changes.
4. Run `just areas-audit` to see proposed metadata changes, then `just areas-apply --record-verification`. Review unknown entities, unexpected associations, and explicit area overrides on entities or child devices. These commands do not guess locations from names or remove retired devices automatically.
5. Review the affected wiki components and publish with `just wiki-deploy`.

The catalog separates desired placement from the **dated registry verification**. Verification totals include disabled entities; they do not prove that a device is online or physically in the stated room. A catalog change makes the previous verification visibly stale until checked again.

Room tables, dashboard mappings, device placements, cross-room presets, helper lists, hardware references, retirement records and verification comparisons are generated on every wiki build from their repository sources. The prose explains policy and confirmation decisions; it does not duplicate the full mapping. Normal successful deployments publish the wiki automatically; use `just wiki-deploy` for documentation-only updates.

Before any assignment batch, the tool saves private registry metadata and its plan under ignored `build/room-alignment/`. To undo a placement, use that plan's `from` area in Home Assistant's device/entity editor; a null value means unassigned. Reconcile the catalog to the correction before running the tool again. No restart or configuration deployment is needed for registry area edits.

## Reconnect a Lehigh light after its address changes

The cabin has separate Home Assistant configuration. The Tuya Local entries
and existing HomeKit pairing live in that installation. Apple Home owns its
room and accessory display metadata. The repository's Lehigh package owns the
bridge export list, lighting groups and targeted reload automation.
[Lehigh device setup](../../docs/operations/lehigh-device-setup.md)

The sixteen Tuya Local bulbs use `Auto` host discovery by device ID. After
one of those bulbs leaves an on/off state for two minutes, a queued
automation rechecks that it is still unavailable or unknown, then reloads
only its own integration entry. The next automatic reload requires a return
to a valid state and another sustained interruption.

![An unavailable Lehigh bulb gets one targeted reload after two minutes. If it remains offline, verify the stable device ID at its current address before changing its existing entry.](wiki-diagram:lehigh-bulb-reconnect)

If it stays offline, close Smart Life and Geeni, check power and LAN
reachability, and compare the discovered device ID with the existing Tuya
Local entry. An old address may now answer for another bulb. Use the
existing entry's **Configure** options when an address correction is
needed. Confirm that the original entity controls the physical bulb, then
check the existing accessory in Apple Home. The [cabin troubleshooting guide](../../docs/operations/lehigh-device-setup.md#troubleshooting) covers
the reload and address checks. Follow its [recovery steps](../../docs/operations/lehigh-device-setup.md#recover-an-existing-device)
if the existing app binding or key needs repair.

On December 7, 2026, LAN discovery matched all sixteen original bulb
identities at new addresses and recovery retained the existing HomeKit
pairing and accessory IDs. The gateway history did not establish the cause
of the address changes. A short power cut on December 8 left Home Assistant
reporting availability, so the reload did not run. See the [address recovery](../../docs/operations/sites-validation.md#lehigh-tuya-address-recovery)
and [power-cut observations](../../docs/operations/sites-validation.md#lehigh-bulb-startup-validation).
