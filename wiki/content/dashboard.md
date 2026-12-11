# Dashboard and controls

The dashboard controls Newark, even when you open it from Lehigh.
Choose [Home Assistant by site](index.md#home-assistant-by-site) for the
cabin controls. Newark's area and HomeKit tools reject the cabin site.

Use [the HTTPS dashboard](https://grid-dashboard.home.rytim.com/) for browser access with Ryan’s Authelia MFA. Existing LAN URLs and HA ingress remain for kiosks. Printer shortcuts from this HTTPS page use the protected printer entrance.

The default route keeps the original emoji dashboard and artwork background. The
[revised action-based dashboard](https://grid-dashboard.home.rytim.com/2/) is at
`/2` (normalized to `/2/`); it uses generated room pictures, explicit control
symbols, and a solid background. `/ui/` remains an alias for the original view.
Both views share the same services and saved room selection.

The [room and device catalog](wiki-reference:rooms) shows physical areas, Sonos players, lighting families and temperature sources together. See [Rooms and device locations](rooms.md) to confirm assignments and understand cross-room presets.

The Grid Dashboard controls Newark room lighting, Sonos shortcuts, and the LED Grid Wall. Open it from Newark Home Assistant’s sidebar so Home Assistant manages the session.

On the Newark trusted LAN, you can also open
[grid-dashboard.home.arpa](http://grid-dashboard.home.arpa/). The HTTP proxy
keeps that address in the browser and forwards to the existing dashboard.
[Direct host-and-port access](http://hass.home.arpa:3000/) remains available
for recovery. See [network access](network.md#named-web-services).

## What happens when you press a control

The browser sends lighting requests through the Grid Dashboard server to
Home Assistant. Sonos requests go through the separate Sonos API.

### Find the effective scene route

Both dashboard layouts get the scene family for the selected room from
`lightingSceneRoom` in `home-model/rooms.json`. For example, Patio Medium
posts to `/scenes/scene_outdoor_medium`, and the authenticated add-on path
starts `script.fast_scene_outdoor_medium` through the Home Assistant Core API.
The server coalesces identical scene requests within one second. A double press
of Off sends the whole-home `all_off` request and cancels the pending room Off.

For a missed press, match the selected room to the script in the [room and device catalog](wiki-reference:rooms), then check that script's `last_triggered`
and trace in Home Assistant. If the script ran, use [Lighting scene troubleshooting](lighting.md#trace-a-missed-or-interrupted-scene) to inspect its
targets and newer requests. During development, `just rooms-check` checks the
generated room mapping. The dashboard test checks every room's High, Medium and
Off wrappers by calling the production scene generator directly from the scene
registry. See the [dashboard routing contract](../../docs/operations/zwave-scene-ops.md#grid-dashboard-lighting-contract).

### LED wall animation pickers

The Rainbow, Sparkle, and Tetris buttons in Living Room and Kitchen use the
wall's guarded automation API at `http://ledgridwall5.home.arpa:5000`.
Each press selects the animation and, after a matching controller
acknowledgement and Composer update, requests 100% master brightness.
The dashboard reads wall status again before sending brightness. It proceeds
only while the server and controller sessions and the wall and Composer
revisions still match the result of the first command.

![The dashboard requests playback and waits for the matching acknowledgement. It sends brightness only when fresh wall status still matches, then waits for a second acknowledgement.](wiki-diagram:led-wall-picker)

If the animation starts but stays dim, check the dashboard error and read
`/api/v1/automation/status` on the wall's configured origin. Stale status,
an intervening change, a different command receipt or a Composer conflict
stops the follow-up. The router polls the exact request and command
IDs and expects the next controller revision in the same session. It sends
each write once. Check the observed animation and brightness before sending
a new request. See [Lighting presets and wall power](lighting.md#led-wall-brightness-and-power) for the Home Assistant controls.

The dashboard, Sonos API, and Home Assistant use the same names for fixed rooms: Bathroom, Closet, Bedroom, Patio, Kitchen, Living Room, Guest Bathroom, and Office. Home Assistant calls physical rooms **areas**; its geographic zones and Sonos playback groups have separate purposes. The old Main Bathroom and Main Closet names remain voice aliases.

The speaker formerly called Move is permanently assigned to **Patio** and now uses Patio as its Sonos, Home Assistant and dashboard name. Saved Move dashboard selections become Patio on reload. Patio replaces the former Outdoor area, including its lights; the stable `outdoor` area ID and lighting routes remain, and the Patio selection still shows outdoor weather. Dining Room and Maker Room remain valid Home Assistant areas without dashboard selections. Grouping speakers for playback never changes their physical areas.

The shared definition in `home-model/rooms.json` connects each selection to its area, Sonos player, lighting scene family, temperature source, and icon. Both dashboard layouts and the Sonos allowlist are built from it. Lighting still uses the generated fast-scene scripts, including their pacing, device exclusions, and smart-light power protections; area membership does not automatically expand scene targets.

## Recognizing the revised controls at /2

Room pictures share rounded ivory and teal silhouettes: bathtub for Bathroom, hanger for Closet, bed for Bedroom, patio umbrella for Patio, saucepan for Kitchen, sofa for Living Room, toilet for Guest Bathroom, and briefcase for Office. Their paired surfaces distinguish room selection from speaker grouping. Link-plus adds a room to the selected playback group; broken-link-minus removes or isolates it. The selected room has a separate accent from group membership. Double-press a room picture to group all speakers with that room.

The lighting buttons use a bulb with rays for Bright, a partially filled bulb for Medium, and a slashed bulb for Off. Medium is the configured scene, not an exact percentage or the separate Dim scene. Double-press Off for all lights off. Speaker-plus/minus change group volume; aligned sliders match members to the selected room's volume. Double-press volume-down to set the group to 10. The combined play/pause symbol toggles playback; the separate pause and next symbols keep their literal actions. Favorite pictures share a play cue and distinct source mnemonics; those identities remain learned shortcuts. Rainbow, sparkles, and falling blocks start their corresponding wall animations.

The television/audio picture applies a TV source and its saved speaker grouping. It appears only in Bedroom, Living Room, and Office, where the Sonos service defines the preset; the Living Room preset also pauses other rooms. Blind controls are hidden because the current server has no route for the legacy controller. Reconnecting blinds requires a verified backend and restored layout, not just new artwork.

The printer picture opens the saved Best By label preset, dated two weeks ahead, with its existing print countdown. It does not open a calendar or planner. The footer refresh arrow reloads the dashboard; the banner refreshes playback status. Temperature remains a display. There are no decorative music-note buttons or visible control labels.

Generated room/lighting PNGs and precise action SVGs share one palette and rounded geometry. A solid background keeps media artwork and its text out of the controls; the existing metadata stays in a subdued footer. Failed image loads retain a fallback. Both formats are local and render in the compatibility browser checks. Reload an open dashboard after an update. The repository records provenance in `grid-dashboard/docs/icon-artwork.json` and the action-based review in `grid-dashboard/docs/icon-review-actions.md`.

## Daily use and troubleshooting

Choose the intended room before changing a scene or music group. If the whole dashboard is unavailable, check Home Assistant access and the add-on first. If only music fails, inspect Sonos API health. If only the wall fails, check its power and confirm that the add-on can reach `/api/v1/automation/status` on the wall origin configured by `ledgrid_base_url`.

In the Closet, the bright and dim buttons both turn on the relay at its fixed output. Off and the whole-home All Off shortcut turn it off.

Avoid repeated scene presses as a generic repair: the scene engine already paces Z-Wave traffic and reconciles overlapping intent. If a control works in Home Assistant but fails in the dashboard, preserve that comparison for the maintainer.

## Configuration and recovery

UI and server sources live under `grid-dashboard/ExpressServer`; add-on network and dependency declarations live in its manifest. Home Assistant room scenes use the native wall integration and the repository package's compatibility and fast-scene scripts. Keep that package when deploying. The dashboard animation pickers have their own wall connection. Living room scene behavior is described in the [lighting guide](lighting.md). Deploy through the root recipes, and use the [maintenance guide](maintenance.md) for validation and recovery.

After editing the shared room definition, run `just rooms-generate`, test both Grid Dashboard and Sonos API, and deploy both services. `just rooms-check` detects stale generated definitions. `just rooms-audit` compares live area names and fixed-speaker assignments and checks known legacy areas for members and references. `just rooms-apply` aligns known names and preserves existing IDs and aliases. Its optional `--remove-empty-legacy` flag removes only explicitly listed legacy areas that have no devices, no entities (including disabled ones), and no detected stored configuration references. It saves private area recovery metadata before changes. These are explicit maintenance operations; there is no automatic name synchronization from Sonos.

See [lighting](lighting.md), [audio](audio.md), and the [dashboard contributor guide](../../grid-dashboard/AGENTS.md).
