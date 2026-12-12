# Shared home rooms

`rooms.json` is the source for physical area names and dashboard room controls.
Area IDs and room IDs are stable identifiers; display names are not identifiers.
The `rooms` array preserves tile and Sonos allowlist order. `groupAllOrder`
preserves the existing join-all dispatch order independently of the layouts.

Each dashboard room explicitly selects its Sonos entity, lighting scene family,
temperature source, and icon. Patio is the fixed speaker formerly called Move;
its Sonos, Home Assistant, dashboard and area display names now agree. The stable
room ID `move`, entity ID `media_player.move`, and `outdoor` area ID and lighting
scene family remain. `previousNames` migrates saved dashboard selections on reload.
Any future intentional fixed-speaker/area name difference must include an
`areaNameException` explanation, which also appears in the generated wiki.
Dining Room and Maker Room are physical areas without dashboard tiles. Extra
areas never expand the Sonos allowlist or lighting targets automatically.

## Change and validate

1. Edit `rooms.json`.
2. Run `just rooms-generate` to refresh the checked-in browser/server catalog and
   typed Sonos map. Generated files are included in the normal add-on packages.
3. Run `just test grid-dashboard` and `just test sonos-api`. Both suites reject
   stale generated catalogs; existing scene-contract tests validate lighting routes.
4. Update and review the dashboard/audio guides, then deploy the affected add-ons.

`just rooms-check` verifies generated files without rewriting them. Area names
are reconciled explicitly, not during add-on startup or every Sonos rename.

## Live area maintenance

`just rooms-verify` compares each Sonos speaker's read-only device-description
room name with its Home Assistant player/device names and assigned area.
`--record-verification` saves only those names, areas and outcomes for the
generated wiki. Sleeping/offline speakers are explicitly unverified; mismatches
fail the check. Changes to either room or device catalog mark the receipt stale.
This does not rename speakers, change groups or start the retired node service.

`just rooms-audit` reads the registries through the repository HA client and
checks known legacy area IDs against all device/entity assignments (including
disabled entities), stored UI configuration, and YAML/template text. It emits
only reference filenames, not their contents. It uses the repository SSH key
and the SSH environment's standard file-search tools for the reference scan.

`just rooms-apply` updates known display names and merges historical voice
aliases, preserving area IDs and existing metadata. It refuses unknown name
changes or unexpected fixed-speaker assignments. It does not change playback,
entity IDs, geographic zones, lighting scenes, or assign portable speakers.

`just rooms-apply --remove-empty-legacy` also deletes explicitly enumerated,
empty, unreferenced legacy areas. Areas with any detected references are
retained for manual review; missing areas are not recreated. Private before/after
area metadata and the plan are saved under ignored `build/room-alignment/`.
To undo a rename, use the HA area editor/API with the saved original name and
aliases. Deleted empty areas can be recreated from the saved metadata if needed.

The reference scan is conservative textual checking, not a proof about arbitrary
external clients or dynamically computed templates. It only removes the known
legacy areas; additional physical spaces remain outside cleanup scope.

## Devices and entity placement

`device-catalog.json` is the reviewed placement catalog. Each device uses a stable
anchor entity and inherits its assigned area to every attached entity, including
disabled diagnostics. `relatedEntityIds` connects additional logical lighting
entities to that same device. `entities` lists standalone controls/helpers with
explicit areas. Portable, shared, unconfirmed, temporarily removed and retired
entries remain distinct. No live name-prefix guessing occurs during reconciliation.

`just areas-audit` compares all registered entities to this catalog. It reports
unknown entities and flags unexpected associations or explicit area overrides
on a cataloged entity or child device. Home Assistant 2026.12 places some ZHA
endpoints on child devices. The placement audit groups them under their physical
parent, and the HomeKit audit uses the area inherited from that parent. The two
entity-less HomeKit bridge devices remain unassigned shared infrastructure.

`just areas-apply --record-verification` applies only area metadata, saves private
before/after registries and the exact plan in ignored `build/room-alignment/`, then
records sanitized counts and a catalog digest in `area-verification.json`. Audit
with `--record-verification` can refresh the receipt without writing to HA if the
catalog already matches. An outdated digest is shown explicitly in the wiki.
Unconfirmed records are never assigned; absent hardware is not recreated, and
retired records are audit-only, never an automatic deletion instruction.

Logical lighting area fields in `devices.ts` and the hardware product catalog's
`knownRepoReferences[].area` must match this catalog. Tests check those contracts.
Neither area fields nor this maintenance command affect scene targets, entity IDs,
availability, disable/exposure settings, playback groups or power protections.

## Apple Home and Siri

`homekit-catalog.json` (schema 3) lists exported fixtures with their short Apple
Home names and optional Display As choice, an explicit `presetSceneIds`
allowlist, and the reviewed Kitchen, Bedroom and Office Nest thermostats.
Fixture, thermostat and script areas come from `device-catalog.json`. Room names
come from `rooms.json`. Missing or unconfirmed placements fail validation. Keep
the Living Room Nest excluded until its separate recovery and review.

Preset names combine the reviewed area name with the shared Bright/Medium/Dim/Off
labels in `scene-presets.ts`. The same labels generate HA script voice metadata.
Only three existing Apple Home name exceptions remain in `presetNames`: Closet
On, House Lights Out and LED Wall Ten Percent. Existing Assist aliases, including
Outdoor and Closet bright, stay intact. New discoveries and new scene wrappers
are private until explicitly added to the export allowlist.

The catalog excludes RGBW diagnostic channels, Hue group duplicates, controller
LEDs, protected supplies, temporarily removed hardware and intentionally excluded
devices. Temporary unavailability alone does not retire a reviewed fixture.

`just homekit-audit` compares the catalog with the existing paired UI-owned bridge.
`just homekit-apply` uses its supported options flow and reconciles HA fixture
display names, preserving previous names as aliases. It never changes entity IDs,
bridge identity/port, pairing keys or paired clients. It resolves retained accessory
IDs using the registry's platform/domain/unique ID, including migration fallbacks,
and verifies those allocations after applying. Private recovery snapshots go to
ignored, owner-readable `build/homekit-cleanup/`. The thermostat rollout uses
`--thermostats=kitchen` for the pilot and `--thermostats=all` for the permanent
export. These stages preserve the existing fixture and preset selection and leave
HA names and aliases alone. Audit reports the selected entities and saved types.
An approved rollback can select `--thermostats=none`. The independent
`--fixtures-only` option omits preset scripts and refuses to remove exported
thermostats. Follow the [thermostat rollout](../docs/operations/homekit.md#newark-thermostat-rollout).

Apple Home caches names and owns its room assignments and scenes. Those require
separate Home-app reconciliation and verification; a successful bridge audit does
not claim to have changed or verified them. Fixture names are short within a room.
Switch-powered lamps use Home's **Display As → Light**. Public scripts appear as
action switches called **Apply <preset>**, hidden from Home View, and native Home
scenes called **<preset>** turn on exactly one matching trigger. Scene names and
trigger names are deliberately distinct. Scripts retain their existing Assist
names and stable IDs. See the [HomeKit runbook](../docs/operations/homekit.md).

The generated wiki room catalog is the human review surface: physical devices,
dashboard controls, cross-room presets, standalone helpers, unresolved locations,
retirements and dated verification totals. To roll back metadata, apply the saved
plan's `from` values through HA's device/entity editor and correct the catalog.
