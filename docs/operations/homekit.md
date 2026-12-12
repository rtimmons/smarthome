# Apple Home and Siri

Newark's paired Home Assistant bridge exports household fixtures and public
scene-wrapper scripts. The source catalog also defines the three Nest thermostat
exports for the staged rollout below. Home Assistant's UI owns this bridge.
The repository owns its desired export list and naming contract. Apple Home owns
its cached accessory names, room assignments, Display As choices and native scenes.
The separate, YAML-managed Lehigh bridge uses the
[Lehigh package workflow](sites.md#deploy-the-lehigh-package). See the
[Cabin Nest follow-up](sites.md#cabin-nest-in-apple-home) for its planned
thermostat exposure.

## Everyday controls

Assign each fixture to its physical room using the names in `home-model/rooms.json`.
Use short fixture names within the room: **Upper Cabinets**, **Floor Lamp** or
**Curtain Lights**. The full request identifies the room when needed, for example
“Turn off the kitchen upper cabinets.” The piano and dining lamps display as
lights even though their HA entities are switches.

Room presets use **Bright**, **Medium**, **Dim** and **Off**. The fixed-output Closet
has **On** and **Off** only. Patio uses the stable `outdoor` scene family. Dining
Room fixtures retain their physical placement; existing Kitchen presets also reach
the dining nook. This cleanup does not invent a separate Dining Room scene family.
**House Lights Out** activates the whole-home all-off wrapper. **LED Wall Ten
Percent** activates the existing wall brightness wrapper.

Use “Set the Office Bright scene” to request the curated preset. Ordinary room
on/off and brightness requests act directly on exposed fixtures; they do not
implicitly invoke the scene dispatcher. A future logical room-light interface
would need separately defined brightness/state semantics and dispatch behavior.

## Preset implementation

HomeKit Bridge represents HA scripts as activate-only switch accessories. Export
only the named `script.fast_scene_<scene_id>` wrappers, never native HA scene
entities or internal dispatchers. The script IDs and Assist names stay intact.

For each cataloged preset:

1. Rename its Apple Home trigger to **Apply <preset>** and assign it to the
   corresponding room. The whole-home trigger is kept in Living Room.
2. Keep the trigger's Display As setting at **Switch** and turn **Add to Home View**
   off. Hiding a tile does not remove Siri access, so the **Apply** prefix keeps
   trigger names distinct from native scene names.
3. Create a native Apple Home scene called **<preset>** containing exactly that
   trigger, set to **Turn On**. Include no individual bulb states.
4. Keep room scenes out of Home View so they appear in their room without filling
   the main view. Turn off **Show Suggested Scenes** in Home Settings (or **Hide
   Suggested Scenes** in a suggested scene's context menu) so Home does not add
   recommendations beside the chosen shortcut. **House Lights Out** is the
   main-view shortcut.

The trigger resets automatically; its switch state does not represent a persistent
lighting mode or prove that every physical light reached the requested state.
The wrapper retains RF pacing, health filtering, target-scope intent and convergence.
Do not duplicate those behaviors in Home automations or scene bulb snapshots.

## Reconcile and verify

1. Edit `home-model/homekit-catalog.json`. Its explicit fixture, preset and
   thermostat lists select exports. Physical and preset areas come from
   `device-catalog.json`, and room names come from `rooms.json`.
   Shared preset labels in `scene-presets.ts` also supply HA
   script voice metadata; existing Assist aliases remain unchanged. Only the
   three existing special Apple names need `presetNames` overrides. Missing or
   unconfirmed placements, diagnostic patterns, protected supplies, missing scene
   wrappers, ambiguous names and bridge capacity violations fail validation.
2. Run `just homekit-audit` and review the names, unavailable fixtures and export
   plan. Run the HA configuration tests and TypeScript build for source changes.
3. In an approved window, run `just homekit-apply` to update the existing bridge
   in place. Use the explicit stages below for thermostat changes. It saves the
   original bridge options, pairing state, accessory/characteristic allocations and
   name changes under ignored `build/homekit-cleanup/`, with directory mode 0700 and
   file mode 0600. These snapshots contain credentials and must never enter Git,
   wiki sources or chat.
4. Verify the complete catalog in Apple Home: room names, each fixture's name and
   category, **Apply** trigger names and visibility, and one **Turn On** action per
   native scene. The CLI does not read Apple's Home database and cannot certify
   this step. Rebuilding HA YAML does not reproduce Apple-owned metadata.
5. Review the lighting and dashboard wiki components and publish the documentation.

The CLI verifies the same bridge entry, data and pairing identity, exact explicit
filter, bridged device triggers, HA name readback and each resolved retained
accessory ID. Domain includes remain empty so new entities cannot silently appear.
A timeout or incomplete HTTP response requires readback before retrying. The
options-flow completion response omits the saved options data.

Both Newark bridge configurations are UI-created. Adding `homekit:` YAML would create
another instance. Never reset/unpair the existing bridge, change its port/identity,
delete its state files, or rename entity IDs as a naming migration. The unused
unpaired companion bridge is outside this reconciliation's mutation scope.

The existing lighting catalog resolves to 38 fixtures and 36 presets, for 74
exported entities. The Dim scripts for Patio and Guest Bathroom use explicit
placements in the shared device catalog.

## Newark thermostat rollout

The permanent source catalog adds Kitchen, Bedroom and Office only. The thermostat
list uses the reviewed Nest device areas and keeps each `climate.*` entity ID,
HA name and aliases. Living Room stays excluded while its Nest is offline. Do not
include the climate domain or add separate Nest sensor tiles for this rollout.

1. Get approval for the existing bridge's options update, the reversible setpoint
   trials and any Apple Home metadata edits. Take a fresh protected Newark HA-only
   backup and verify it with the matching Core release. Record the previous climate
   selection and types, bridge entry, pairing identity, accessory IDs, thermostat
   modes and targets. Treat the saved bridge evidence as credential-bearing.
   [Newark HA recovery](nest-integration.md#newark-home-assistant-recovery)
2. Run `just homekit-audit --thermostats=kitchen` before the pilot. Confirm the
   existing 74 fixture and wrapper exports and every retained allocation. Review
   effective Nest areas, missing or unavailable entities, unexpected climate
   exports and saved type drift before applying. If existing exports or the bridge
   identity differ from the recorded baseline, stop and review the difference.
3. Run `just homekit-apply --thermostats=kitchen` in the approved window. It selects
   the Kitchen entity and the original 74 and verifies the saved **Thermostat**
   type and accessory IDs. Repeat the audit with the same flag and look for 75
   exports with the original 74 and pairing intact. In Apple Home, assign the one
   Kitchen tile to **Kitchen**, name it **Thermostat**, and confirm there is no
   duplicate tile. Verify the reading against independent HA state. Change the
   target within the approved range, check the same entity's HA readback and the
   other rooms' unchanged targets, and restore the original target with another
   readback. Preserve existing HVAC modes and schedules.
4. After the Kitchen pilot passes, repeat with `--thermostats=all` to add Bedroom
   and Office. Confirm 77 exports, including the pilot's retained accessory ID,
   and one **Thermostat** tile in each matching room. Verify each addition's reading
   and reversible single-room setpoint change separately. Record outcomes and
   restored targets. Spoken verification is a separate household check.

HA Core 2026.12.1 supplies a climate form between entity selection and bridged
device triggers. The reconciler checks the form's entity IDs and submitted type,
then verifies the stored type for every selected thermostat. Unfamiliar form
fields abort before saving the options. An explicit thermostat stage preserves
the fixture and preset filter and makes no HA name or alias edits. Without a
stage, audit shows the permanent target and apply refuses a thermostat selection
or type change. The legacy `--fixtures-only` option cannot be combined with a
thermostat stage or remove an active thermostat selection.
[Home Assistant Core 2026.12.1 options flow](https://github.com/home-assistant/core/blob/2026.12.1/homeassistant/components/homekit/config_flow.py)

The source catalog and offline fixtures establish the intended selection. The
live bridge state, Apple Home tiles and reversible setpoint outcomes require the
approved checks above.

## Hub and availability checks

On November 19, 2026, Apple Home reported its Living Room hub as unresponsive and
rejected a rename and creation of Bedroom. Ryan assigned the online Bedroom Apple
TV to the newly created Bedroom in **My Home**. Home then reported **Bedroom Apple
TV** as **Active Home Hub**, and room/name edits succeeded. Preserve that assignment.
Relaunching the Mac Home app refreshed its stale main view and removed the old hub
warning. Room views already showed the new metadata before the main view refreshed.

If edits fail again, check **Home Settings → Home Hubs & Bridges** first. An online
Apple TV is eligible after its **Settings → AirPlay and Apple Home → Room** points
to this Home and its default user is the Home's owner. Do not reset the Home or
bridge to work around an unavailable hub. The older Living Room Apple TV's own
No Response status is separate from whether Bedroom is the active hub.

Fixture availability is also separate. Compare the specific HA entity with Apple
Home before diagnosing a bridge problem. This cleanup retains known unavailable
fixtures and existing device/scene exclusions; a naming change is not a repair or
a continuous availability check. UniFi inspection is read-only unless Ryan approves
a concrete network change under `network-infra/unifi-mcp/POLICY.md`.

## Recovery

For the thermostat rollout, read the saved pre-stage options and confirm the
current selection with `just homekit-audit` before cleanup. With recovery approval,
use `just homekit-apply --thermostats=none` to restore the original 74 exports, or
`--thermostats=kitchen` to return from the three-room stage to the pilot. Use the
same audit flag to verify the filter, saved types for retained thermostats and
prior pairing/accessory IDs. A removed thermostat may retain an inactive type
preference in HA. Verify tile removal and any restored HA targets in Apple Home
and with independent HA readback. Restore user metadata for still-exported
accessories in Apple Home.

Use the saved `entity-name-plan.json` to restore each HA registry name and aliases
through its supported entity-registry update API. Restore the previous export
selection through the same bridge's normal options flow. Keep retained entity IDs
and the bridge entry unchanged. Apple Home names and rooms can be edited back in
the Home app; cataloged scene definitions make their intended actions reviewable.
Pairing state files are emergency recovery evidence, not the normal rollback path:
do not overwrite a running integration's storage or discard newer pairings.

Sources: [HomeKit Bridge](https://www.home-assistant.io/integrations/homekit/),
[organizing Apple Home](https://support.apple.com/en-us/126180),
[Siri control](https://support.apple.com/en-us/105027), and
[Home hubs](https://support.apple.com/en-gb/102557).
