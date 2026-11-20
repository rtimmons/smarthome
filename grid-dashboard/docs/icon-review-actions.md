# Action-based dashboard review

The reviewed revised view is served at `/2/`. The default route and `/ui/` serve
the original emoji view. View-specific API prefixes reuse the same service
routers; route, ingress, asset isolation, and browser checks cover the split.

This revision supersedes the earlier comparison with legacy emoji. A user-supplied
phone screenshot showed that recognizable objects alone did not make the actions
clear, especially over artwork containing bright detail and text.

A separate reviewer traced every press and double-press through the configuration,
controllers, and service implementations. Read-only printer metadata confirmed that
the former calendar shortcut prints a Best By label two weeks ahead; the previous
planner description was wrong. No printer or household control was operated during
the audit or preview verification.

| Action | Current presentation |
| --- | --- |
| Select a room | Room picture in a paired navigation surface, with selection accent |
| Group all to that room | Existing double-press, described in accessible labeling |
| Add/remove a room from playback group | Stateful link-plus / broken-link-minus |
| Unavailable or stale group state | Question mark, with grouping unavailable |
| Bright / Medium / Off scenes | Bulb intensity and slashed-bulb pictures |
| All lights off | Existing double-press on Off, in accessible labeling |
| Raise/lower group volume | Speaker-plus / speaker-minus |
| Set group to volume 10 | Existing double-press on volume-down, in accessible labeling |
| Match speaker volumes | Aligned faders |
| Play a saved favorite | Shared play cue and distinct source motif |
| Apply TV audio/grouping preset | Television with speaker, only in supported rooms |
| Toggle play/pause / pause / next | Combined toggle and conventional transport symbols |
| Print saved Best By label | Printer issuing a label |
| Start a wall animation | Rainbow, sparkles, or falling blocks |
| Reload dashboard | Refresh arrow |
| Refresh playback status | Existing metadata footer |
| Temperature | Noninteractive display |

The orphaned blind-controller route is not mounted by the current server, so its
controls are hidden and cannot dispatch. TV presets are exposed only for Bedroom,
Living Room, and Office, matching the Sonos definitions. Phone layout removes the
unused covering row. This work does not reconnect blind hardware or add TV presets.

The generated room/lighting PNGs remain. Exact action symbols use code-native SVG
in the same ivory/teal palette and rounded geometry. New bitmap action drafts were
rejected for haze. SVGs are authored independently by
`tools/generate-control-icons.cjs`; they do not trace or edit raster artwork.
Transport and refresh use plain symbols, and rainbow/sparkle emoji retain their
literal animation meanings. No visible labels, gradients, glows, or extra
decorative imagery were added.

The background stays opaque even when synthetic media metadata supplies bright,
text-heavy artwork. Controls use quiet grouped surfaces; room selection and
playback membership have different accents. Favorite motifs distinguish learned
shortcuts; their exact station identities are not claimed to be self-evident to
an unfamiliar viewer. Their play cue and accessible names identify the action.

Preview verification covers Chromium and WebKit at 1024 × 768, 1024 × 694,
390 × 844, 393 × 724, and 320 × 568, with bright synthetic artwork, join/leave/
unknown states, pending/error rings, failed SVG loads, and every room's supported
controls. It checks actual dispatched actions for visible controls and forwards
no device actions. This is independent AI review and browser testing, not human
usability data or physical iOS 12 verification.

Final independent verdict: approved for deployment. The reviewer inspected source,
the browser report, and tablet, phone, 320-pixel phone, toolbar, unknown-group, and
pending/error renders. They found that the candidate communicates the dispatched
actions and is substantially easier to parse than the supplied screenshot, with
no remaining blocker. A requested correction put the double-press descriptions
in actual accessible labels as well as hover titles before approval.
