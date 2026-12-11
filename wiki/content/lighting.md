# Lighting and automation

The lighting model, [device catalog](wiki-reference:devices), scene commands
and Z-Wave maintenance in this guide apply to Newark. Choose the right
[Home Assistant site](index.md#home-assistant-by-site). At the cabin, follow
[Lehigh device setup](../../docs/operations/lehigh-device-setup.md) to pair
and test a light or outlet.

Room controls select desired lighting states. The repository’s TypeScript model generates Home Assistant scenes, automation triggers, and the scripts that apply them.

## Everyday use

Use the room controls in the dashboard or normal wall switches. The [generated control map](wiki-reference:controls) lists configured switch gestures and their scenes; [scene details](wiki-reference:scenes) show the effective targets and desired states. Room requests can coexist when they control different targets. For overlapping targets the newest request wins; whole-home all-off overrides every scope.

Operational automation must call `script.fast_scene_<scene_id>`. Native `scene.turn_on` bypasses the repository’s dispatch protections.

Lighting commands request an immediate change: generated dimmable-light scenes explicitly use zero-second transitions, and the Home Assistant default light profile applies the same setting to manual on/off, toggle, and brightness/color controls. The profile sets no color or brightness of its own. Device parameters use instant operation where supported, otherwise the fastest documented rate. Some dimmer hardware still fades at its minimum setting; the Minoston desk-lamp plug has an observed fade of about one second. Radio queue spacing is separate from fading and remains necessary for reliable Z-Wave delivery.

**High** is bright task lighting, **Medium** is relaxed evening lighting, and **Low** is dim navigation. Tunable bulbs explicitly use 2700 K so a previous color does not carry into a preset. RGBW strips use only their installed white channel; fixed-white lamps retain their hardware color temperature. The Flamingo bulb supports brightness only.

Most Medium dimmers use 35%. Living Room Medium is tuned for TV: floor lamp 15%, entry nook 10%, and above-TV and behind-TV white strips 20%; curtains, windowsills and the other living-room lights are off. It turns off the dining-table light, kitchen hanging light, and dining nook. Kitchen Medium uses its upper/lower strips and dining nook at 35%, with the full-output ring, hanging and dining-table fixtures off. Office Medium leaves the piano task light off; Bathroom Medium leaves the above-sauna bulb off.

Every Low preset explicitly sets all of its room's scene-controlled lights, so selecting Low after High cannot leave omitted lights bright. Living Room Low uses the floor lamp and entry nook at 5%; Office uses the side table at 8%; Bathroom uses only the lower Edison bulb at 8%; Kitchen uses the lower strip and dining nook at 8%; Maker Room uses only the undershelf strip at 8%; Bedroom uses sconces at 8%; Patio uses its sconces at 8%; Guest Bathroom uses its sconce at 8%. Existing exclusions still suppress traffic to defective devices, including the guest-bath overhead. These percentages are starting settings, not measured illumination; physical low-end dimming varies by fixture.

The Closet uses a MOES Zigbee relay. Its bottom button controls the fixture. High, Medium, and Low all turn on the same fixed output. The presence sensor turns it on when you enter and the light is off, then turns it off after 37.5 seconds of continuous absence. Closet Off and All Off also turn off the fixture. The other two channels are outside the lighting presets.

### LED wall brightness and power

Living Room High, Medium, Low, and Off set LED wall master brightness to 100%,
50%, 10%, and zero, respectively, keeping the selected animation. The three
nonzero presets resume playback if stopped. Living Room Off preserves
playback at zero output. All Off requests zero brightness and also switches
off the wall's power outlet. Living Room High switches the outlet back on.
The wall brightness action runs once per request and checks the latest wall
intent before sending. Other room targets can still converge.

If the wall stays dark after a room preset, check the outlet, selected
animation and observed master brightness separately. A live playback state
at zero brightness is expected after Living Room Off. The dashboard's
[animation pickers](dashboard.md#led-wall-animation-pickers) use a separate
guarded request to select their animation and bring it to full brightness.

## Siri and Apple Home

Apple Home uses the shared physical room names and short fixture names, including
Patio, Upper Cabinets, Floor Lamp and Curtain Lights. Only reviewed fixtures and
public preset scripts are exported. RGBW white-channel diagnostics, duplicate Hue
groups, controller LEDs, protected supplies and intentionally excluded hardware
stay outside the bridge's explicit allowlist. The piano and dining lamps display
as lights.

Native Home scenes use **<Room> Bright**, **Medium**, **Dim** and **Off**. The Closet
has **On** and **Off** only. **House Lights Out** is whole-home all-off, and **LED Wall
Ten Percent** sets the wall's existing brightness preset. Each scene turns on one
matching **Apply <preset>** trigger, which calls the reliable scene wrapper. The
trigger switches stay out of Home View and are not persistent lighting-mode
indicators. Room scenes appear in their rooms; automatic scene suggestions are
hidden, and House Lights Out is the main-view shortcut. Existing Kitchen presets
also reach Dining Room fixtures.

“Set the Office Bright scene” requests the curated preset. Ordinary requests such
as “turn off the office lights” act directly on exposed fixtures and do not select
the dispatcher's Office Off preset automatically. Siri/Home metadata and Assist
aliases are separate. A working Home hub is required for Home to accept metadata
changes; Bedroom Apple TV became the active hub after Ryan assigned it to this Home
on November 19, 2026. Unavailable individual fixtures still require their own checks.

The [HomeKit runbook](../../docs/operations/homekit.md) covers the catalog,
pairing-preserving reconciliation, native scene definitions, hub checks and recovery.

## Pebble Index 01 voice control

The ring sends a spoken request through the Pebble iPhone app to Home Assistant's
MCP server. A Home MCP sandbox assigned to double-click-and-hold keeps ordinary
hold-and-talk available for notes. Pebble's MCP agent uses its cloud model; the
phone reaches Newark Home Assistant at
`{{ha.newark.url}}/api/mcp/assist` using Streamable HTTP. Use this
address on the trusted Newark or Lehigh LAN.

Assist exposes named `fast_scene` lighting scripts, including the room
presets and all-off. Spoken names are short: "Living room bright," "Living room
medium," "Living room dim," "Living room off," and "All lights off." High maps to
bright and low maps to dim. Each script describes only its own preset and provides
matching example phrases. Voice requests omit the physical-switch origin. The
internal entity IDs remain stable, and the older "Fast Scene" names remain voice
aliases in the live entity registry.
Existing Assist exposures are preserved. Restricting direct lighting controls to
the reliable scene scripts remains pending approval because Assist exposure is
shared with other voice clients. Prefer the named room preset when speaking. Internal
dispatcher scripts are not exposed. Alexa and Google Assistant exposure settings
are separate.

The MCP integration serves only the Assist API. Pebble uses a dedicated local-only,
non-administrator account and a token valid for 90 days. The token is stored in a
Git-ignored, owner-readable file
at the repository root; it is never included in the wiki. Configure the Pebble
app with that file's complete Authorization value. On December 8, 2026, an
unauthenticated request from Lehigh reached the Assist endpoint and received
HTTP 401. A signed-in request from the Pebble app remains to be verified.

MCP configuration, tokens, and Assist exposure are live Home Assistant settings;
regenerating YAML does not recreate them. The generated script descriptions do
persist in the repository. See the [Pebble MCP guide](https://developer.repebble.com/index-01/mcp/)
for the phone settings.

If a command creates a note, check the recording details in Pebble to distinguish
the transcription from the action taken. In Ring Button settings, verify that
double-click-and-hold uses the Home MCP sandbox. That group should use the Default
cloud model and contain the Home Assistant server with the Assist prompt enabled.
A group dedicated to Home Assistant does not need note-taking tools. Changing
Home Assistant names cannot repair a recording routed to another group or an
unavailable MCP connection. The app caches tool metadata, so allow it to refresh
after a server-side naming change before testing again.

## Why a scene can take time

Dashboard requests and physical scene gestures reach the same
`script.fast_scene_<scene_id>` wrapper. Central Scene automations pass the
origin entity, so the first pass omits the local load that the paddle just
changed and the Z-Wave gate observes a 900 ms radio quiet window. The
convergence pass can still correct that load.

![Dashboard and wall gestures start the fast-scene wrapper. Home Assistant records intent, filters targets, dispatches both branches in parallel and checks remaining mismatches after two seconds.](wiki-diagram:fast-scene-dispatch)

The wrapper records intent for the scopes affected by the preset. Each scope
groups targets by the scene families that control them. The latest request
takes over work still pending for shared scopes, while disjoint work can
continue. All Off writes every scope and supersedes older unsent room work.
An action already in flight can finish. If Kitchen High and Living Room
Medium overlap at the dining nook, the newer scene owns that shared scope.
The [generated scene details](wiki-reference:scenes) show which presets
actually share a target.

The room dispatcher filters unhealthy targets and checks the requested state.
It starts non-Z-Wave work alongside Z-Wave work. A single global queue
rechecks intent before each Z-Wave submission and spaces actual submissions
by 500 ms. Two seconds after the initial dispatch returns, the dispatcher
checks again and sends remaining mismatches while their intent is current.
The runbook records the narrow forced-on exception for the Living Room
curtain strip. [Dispatch and concurrency rules](../../docs/operations/zwave-scene-ops.md#scene-dispatch-and-concurrency-contract)

### Trace a missed or interrupted scene

1. Verify that the intended wrapper ran. Compare a physical gesture with the
   [control map](wiki-reference:controls), or check the dashboard's
   [effective route](dashboard.md#find-the-effective-scene-route). In the
   Home Assistant trace, check `origin_entity_id` for switch presses.
2. Compare the request time and affected scope with any newer preset or All
   Off. A stale token explains work that stopped before sending. A local
   load omitted on the first pass can still change during convergence.
3. Check the **Scene skipped unhealthy targets** notification for the scene ID,
   affected entities and timestamp. It records unhealthy targets found on the
   initial pass and is replaced by a later skip notification. Compare the
   [device catalog](wiki-reference:devices), entity state and Z-Wave node health.
   A device excluded by the registry is absent from the scene targets. Use the
   [Z-Wave troubleshooting workflow](../../docs/operations/zwave-scene-ops.md#standard-workflow)
   for device and radio evidence.
4. Check the script trace for service errors and wait for
   `script.fast_scene_dispatch` to return to `off` before comparing the
   resulting device states. The [scene exerciser](../../docs/operations/zwave-scene-ops.md#scene-dispatch-and-concurrency-contract)
   records target timings and flags targets that drop out during a run. Follow
   that runbook for an approved replay.

The October 13 investigation reproduced a driver defect that affects otherwise responsive lights: Z-Wave JS 15.31.1 rejects valid fragment-completion replies after a security session renews, retries a command the light has already accepted, and eventually times out. That unnecessary wait delays other lights in the shared queue. A repository-owned compatibility plugin restores the missing protocol exception while preserving security checks on lighting commands. It survives restarts, is limited to the verified driver version, and must be reviewed when Z-Wave JS updates. See the runbook for evidence, deployment, rollback, and live test results. The USB hub has not been established as a cause.

A second measured problem was repeated use of failing radio rates and indirect paths. On October 13, 26 route preferences were individually tested, mostly using 40 kbit/s. One light's transmission fell from 2,430 ms to 10 ms with that change. In that day's final living-room test, all available targets reported the requested state within 4.9 seconds and confirmation finished within eight seconds, with no radio errors during the test; Ryan confirmed the restored lighting looked right. The dead desk lamps were skipped, and two Z-Wave devices were offline at that check.

On October 16, the desk-lamp Minoston plug was reset and securely paired again. Its first pairing attempt stalled on a slow route; a direct 40 kbit/s route answered a ping in 28 ms and allowed secure setup to complete. The plug is now node 44, retains its original desk-lamp controls, and adds a 27th verified route preference. Ryan confirmed the on/off/on test physically worked; the plug still takes about one second to fade. Working local buttons alone had not meant its radio connection was healthy. See the Z-Wave runbook for the recovery evidence.

Installed RGBW strips use aggregate endpoint 1 once. Separate white endpoint entities are diagnostic and may report on without lighting the strips. Multicast remains disabled. Outlets that power smart bulbs must not be turned off by scenes.

## Configuration and troubleshooting

The Sonoff USB dongle currently serves Zigbee only. Thread and Matter are parked until an actual device needs them; their configuration and credentials are saved, so enabling them later requires no radio flash or Zigbee re-pairing. The October 16 migration retained all eight Zigbee pairings and 117 entities. The [Sonoff Zigbee and Thread runbook](../../docs/operations/sonoff-zigbee-thread.md) explains enabling the services, syncing credentials to a phone, adding the first accessory, and recovering from backups. It also records the restore bug workaround and the separate SOPS recovery supplement.

The device registry owns logical names and entity mappings. Scene definitions own desired states; automation definitions connect triggers to those scenes. Generated scripts are deployment output, not a second source of truth.

Read the [generated device table](wiki-reference:devices) before assuming a missing light is a new fault: temporarily removed and scene-excluded devices are intentional configuration. Do not clear those markers without the required repair evidence.

Begin with `just ha-state <entity_id>` and the documented inventory/health commands. Record which targets changed and which did not. Never expand a command across diagnostic endpoints or remove a Z-Wave node simply to retry a scene.

The [Z-Wave runbook](../../docs/operations/zwave-scene-ops.md) explains evidence collection, radio pacing, device exceptions, and repair boundaries. The [generator guide](../../new-hass-configs/config-generator/README.md) explains editing and generation. Home Assistant configuration backups and the repository model are both needed for recovery; regenerating YAML does not restore the Z-Wave controller’s network.
