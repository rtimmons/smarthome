# Z-Wave Scene Operations

Reference workflow for diagnosing and fixing slow Home Assistant scenes that are dominated by Z-Wave devices.

## Goals

- Keep scene activation bounded and latest-intent so one slow node or stale room request does not block newer lighting input or flood the controller.
- Normalize Z-Wave ramp and transition parameters to instant or fastest-safe values.
- Capture timestamped local audit snapshots for future comparison.
- Check device registry correctness before assuming the network is the only problem.

## Primary Commands

`just ha-call` waits up to 60 seconds for a blocking service response. An HTTP
timeout does not cancel the service in Core or establish that a target failed.
On 2026-10-22, Bathroom Off spent 29 seconds in ZHA's grouped light-off action
and completed after 31 seconds; the previous ten-second client limit reported
failure prematurely. Check the script trace, dispatcher idle state, and direct
device state before retrying an accepted operation.

For the bathroom Sengled bulbs, coordinator-side RSSI/LQI is not the parent-link
measurement. The refreshed topology on 2026-10-22 listed Edison-bottom as a child
of vanity-right with LQI 255; its route records confirmed vanity-right then
vanity-left as relays. Edison-top was a child of above-sauna. These observations
do not establish the cause of earlier unavailable periods or prove that an
intermittent device fault is repaired.

From a Bash shell at the repository root, load the pinned Node runtime and run the relevant command.

```bash
source talos/scripts/nvm_use.sh
just zwave-diagnose
just zwave-inventory
just zwave-apply-instant-ramps
just zwave-verify-instant-ramps
```

To invoke the component recipes directly, enter `new-hass-configs` from the same Bash shell.

```bash
cd new-hass-configs
just zwave-diagnose --scene living_room_high --scene all_off
just zwave-inventory
just zwave-apply-instant-ramps
just zwave-verify-instant-ramps
```

`just zwave-inventory` writes a timestamped snapshot under `new-hass-configs/inventory_snapshots/zwave-scene-audits/`.

Check the Newark profile with `SITE=newark just --no-dotenv site-info`.
The direct SSH path uses `hass.home.arpa` and the dedicated Newark identity.

```bash
SITE=newark bash tools/sites/run verify-ha-dns &&
  ssh -i .ssh/id_ed25519_codex_smarthome -o IdentitiesOnly=yes \
    -o IdentityAgent=none -o BatchMode=yes root@hass.home.arpa
```

If the Codex sandbox cannot resolve the hostname, retry the same hostname
and identity once outside it. Stop on a foreign address or a second resolution
failure. If authentication fails, ask Ryan to rerun the human-only
`SITE=newark just ha-ssh-key-copy`.
[Site targets and identities](sites.md#home-assistant-and-deployment)

## Standard Workflow

1. Run `just zwave-inventory` to capture the current network, scene, and registry state.
2. Review `inventory-report.json` for:
   - `scene_parallelism_findings`
   - `scene_availability_findings`
   - `unhealthy_zwave_nodes`
   - `entity_audit_findings`
   - `suspicious_log_summary.nodeCounts`
   - `network_health`: combines current status with errors in the captured log window, flags alive nodes with errors and cached on/off loads on unhealthy nodes, and records the log's timestamp bounds. `no_fault_observed` is not an active reachability or physical-output test; missing status is reported separately. The same data is saved as `network-health.json`.
3. If `live_ramp_plan` is non-empty, run `just zwave-apply-instant-ramps` and then `just zwave-verify-instant-ramps`.
4. If scenes still lag, inspect the generated fast scene calls. The GE 46203 and on/off-only Minoston MP22ZD fixtures expose Switch Multilevel CC38, not Binary Switch CC37. They use isolated `zwave_js.set_value` calls with `wait_for_result: false` and an explicit zero-second transition.
5. If a target entity is `unavailable` or its node-status sensor is `dead`, treat the underlying fault as a device/platform issue. The generated dispatcher skips it so the fault does not block healthy targets, but that resilience is not a substitute for repairing or removing the node.

## Immediate Lighting Transitions

Generated scenes request `transition: 0` for every dimmable light, including Hue and ZHA devices. Compatible Z-Wave dimmers retain their isolated CC38 command with `transitionDuration: 0s`. The guarded LED wall uses its existing immediate master-brightness command. The root `new-hass-configs/light_profiles.csv` sets only the default transition to zero for Home Assistant light on/off, toggle, and brightness/color controls; blank color and brightness columns preserve the requested or remembered values. Explicit transition data in a future service call would override that default. See [Home Assistant light profiles](https://www.home-assistant.io/integrations/light/#default-turn-on-values).

The supported deployment and configuration-check filters explicitly include the root profile file. Deploy through the normal Home Assistant configuration workflow so Core loads the profile after restart. This default does not change native Hue-app controls or commands sent directly to a device outside Home Assistant.

Installed Zooz ZEN31 and Fibaro FGRGBW-442 controllers support zero for both local and Z-Wave transition parameters 151/152. GE/Jasco 46203 dimmers expose parameter 6's fastest `Dim Quickly` setting, value 0; that label is not a guarantee of a physically instantaneous transition. Minoston MP22ZD parameters 9/10 have a supported minimum of 1, not 0. Never write an unsupported zero or disable useful dimming to claim the fade has been removed; node 44 was observed fading for about one second even with parameter 10 set to 1 and a zero-second command. The ramp planner chooses the supported minimum rather than assuming the factory default is fastest.

Verify current parameters with fresh device reports where reachable. Cached minimum values and an empty pending-change plan do not prove an offline or non-reporting device was queried. Preserve offline-device configuration and existing scene exclusions. The global 500 ms command spacing, Central Scene quiet window, and mismatch-only convergence are delivery safeguards, not fades; removing them previously caused radio failures.

## Desk-Lamp Plug Recovery: 2026-10-16

The desk-lamp adapter is a **Minoston MP22ZD V1.0**, firmware **1.0.1**. Its former node **4** was dead and last reported radio contact on September 16 at 20:42 EDT. Local button presses still controlled the load, but a power cycle and isolated ping did not restore communication. Local operation therefore did not establish radio health.

After factory reset (two quick taps, then hold the third press for at least ten seconds until one confirmation flash), the plug joined as node **43**, but S2 bootstrapping timed out before the requested security classes arrived. Its reported round-trip time was about 12 seconds through repeaters 5 and 14. A temporary direct **40 kbit/s** preference produced a successful **28 ms** ping, with a 10 ms RF transmission on channel 1. The trial preference was removed afterward. The controller still measured approximately -71 dBm on channel 0 and -106 dBm on channels 1/2.

Node 43 was cleanly excluded. The next completed inclusion applied the proven direct 40 kbit/s preference before return-route setup and S2 bootstrapping. The plug joined as node **44**, completed its interview with **S2 Authenticated**, and matched the original device's full DSK. The temporary setup wrapper restored the driver's normal method after its single use; no persistent driver patch was added for this repair. Reset alone had not been sufficient for secure setup, and this comparison does not establish the cause of the original September outage.

Node 44 retains the direct preference in `new-hass-configs/zwave-route-preferences.json`. The original `light.light_living_desklamps` entity and diagnostic names were restored, together with its Living Room assignment and parameter 10 value **1** (the reset default was 4). The old node 4 was removed with one failed-node removal request after saving a controller backup; no add-on restart was needed. Keep the existing scene entity ID rather than changing scenes to a newly generated plug name.

The final on/off/on exercise received fresh levels **99 / 0 / 99**, with no dropped commands or response timeouts and a final reported round-trip time of **27.7 ms**. Ryan confirmed that the lamps physically followed the sequence and finished on. The plug still takes approximately one second to fade even when sent a zero-second transition; an early off poll returned an intermediate level before the final zero report. Allow that fade to finish when verifying physical output.

The final 18:58 inventory had zero entity drift, no pending ramp changes, and a healthy desk-lamp node. Unrelated nodes 9, 10, and 28 remained dead. All 27 declared route preferences matched the controller, and the four route-management tests passed. Runtime logging was returned to persistent info after the repair.

Private controller backups exist before repair and after secure inclusion. The initial inventory, route trial, registry mappings, and on/off/on verification are under `new-hass-configs/inventory_snapshots/zwave-scene-audits/20261016-175048/`; the final inventory is under `20261016-185813/` in the same audit directory.

## Failed-Node Removal and Re-Inclusion

Before removing a failed node, save a Z-Wave JS NVM backup. Submit one failed-node removal request and wait for the controller response. If the request is accepted but the WebSocket completion event times out, do not submit a duplicate removal: inspect the persistent Z-Wave log and controller state first. When a later operation reports `node_not_found`, restart only the Z-Wave JS add-on once to reconcile its runtime with the controller NVM, then verify the node is absent from the fresh startup list and that Home Assistant removed the corresponding active device and entity registry entries.

Former nodes 2 (`living_palm`, Minoston MP22ZD) and 16 (`outdoor_cafe`, Minoston MP22ZD) were intentionally removed on 2026-08-21. That day's post-removal controller baseline was 31 nodes, all Alive and ready, with zero unhealthy Z-Wave nodes.

On 2026-11-09, the former Closet GE/Enbrighten 46203 dimmer (node 22) failed a targeted ping and the controller marked it failed. After saving the Z-Wave NVM backup, one removal request completed. The controller and active Home Assistant registries no longer list the dimmer. The ZHA replacement owns `light.light_closet_main`; keep node 22 out of the Z-Wave route plan.

On 2026-10-16, Ryan permanently retired the dead living palm light. Its device entry, scene targets, and product-catalog reference have been removed; do not reserve or restore `light.light_living_palm`. Only `outdoor_cafe` retains its desired entity ID in `devices.ts` with `inventoryStatus: "temporarily_removed"`; inventory reports that expected absence separately from registry drift.

To re-add the outdoor cafe plug later:

1. Exclude or factory-reset the plug as needed, then include it normally.
2. Restore its desired entity ID (`light.light_outdoor_cafe`).
3. Remove `inventoryStatus: "temporarily_removed"` from `devices.ts`.
4. Run `just zwave-inventory`; the entity must be active, healthy, and free of registry drift before relying on scenes.

## Interpretation Notes

- Live websocket reads are authoritative for Z-Wave config verification. Cache files can lag after writes.
- In this repo, preserve grouping for Hue or other non-Z-Wave lights while isolating every Z-Wave-backed entity. There is currently no Z-Wave multicast allowlist: repeated operational failures on 2026-08-30 and 2026-08-31 invalidated the former Minoston MP22ZD group.
- Registry mismatches matter. If a configured device entity does not exist live, fix the device registry before changing scene logic.
- Repeated timeout, decode, nonce, or invalid-payload entries require radio and route investigation. A cluster during a scene can reflect congestion, interference, or a device/firmware fault; timing alone does not prove excessive scene concurrency. Compare idle background RSSI, isolated supervised commands, and the actual transmit attempts before changing pacing.

## Confirmed Transport Service Regression: 2026-10-13

Z-Wave JS **15.31.1** rejects unencrypted Transport Service **Segment Complete**, **Segment Request**, and **Segment Wait** messages from S2 nodes. These protocol controls belong outside S2 encryption. The driver's June 17 [partial-report change (#8885)](https://github.com/zwave-js/zwave-js/commit/2fd3e4d51f) removed the exemption originally added in [#5966](https://github.com/zwave-js/zwave-js/pull/5966). It moved fragment reassembly ahead of security validation, but only First/Subsequent Segment commands enter that handler; the control messages still reach the security check and are rejected. The reassembled application payload must retain its normal security validation.

This is demonstrated in our installation, independently of any USB hypothesis. At **13:26:58 on October 13**, renewing only node 7's S2 session and resending its unchanged aggregate RGBW setting caused a 50-byte fragmented command. At **13:26:58.942** the driver discarded Segment Complete. An encrypted Supervision Success followed, but the driver retransmitted the last fragment, discarded Segment Wait, failed the transport session, and logged **ZW0201 at 13:27:02.003**. With an established S2 session, the same setting had succeeded immediately. This explains why the failure is intermittent, clusters around security resynchronization, and can delay other lights through the shared command queue. The October 12 debug trace contains the same failure on nodes 7 and 10.

The repository owns a narrowly scoped compatibility plugin at `new-hass-configs/zwave-driver-plugins/transport-service-security.cjs`. It restores acceptance of only those three Transport Service controls from known nodes. It leaves fragment payloads, application commands, unknown nodes, and all other security decisions to the original driver. It checks for exactly driver **15.31.1**, restores the original method on unload, and refuses unvalidated versions. This is a temporary backport through Z-Wave JS UI's [supported plugin mechanism](https://zwave-js.github.io/zwave-js-ui/#/guide/plugins), not a firmware or network-key change.

Deploy using `just zwave-driver-hotfix`; remove using `just zwave-driver-hotfix remove`. Deployment preserves settings, saves a dated backup under the app's `backups/transport-service-security/`, registers `/config/plugins/transport-service-security.cjs`, and restarts only Z-Wave JS. The persistent driver log must contain `Smarthome Transport Service security hotfix active`. The October 13 activation was recorded at **13:27:32.223**. Settings backups are private and must not be committed. An app/driver update requires explicit review: remove the backport only after an upstream release passes the same fragmented-S2 regression test. Never broaden the security exemption to ordinary lighting or application messages.

Acceptance uses a renewed S2 session and the unchanged aggregate RGBW setting, followed by representative fast scenes. Check for an accepted Segment Complete, successful transport completion, encrypted Supervision Success, no redundant fragment retries, and an idle queue. Do not infer success solely from Home Assistant's optimistic state updates. With the correction loaded, the identical node-7 test completed its transport session in **288 ms** at 13:30:03.045 and received encrypted Supervision Success. Before the correction it timed out after **3,346 ms**. Node 10 exposed the second, independent failure below: valid control messages were now accepted, but slow transmissions still exceeded the receiver's fragment timers.

## Verified Route Preferences: 2026-10-13

The controller repeatedly tried routes using the noisy 100 kbit/s channel before falling back to lower rates. On node 10, ordinary successful transmissions took **2,430–2,450 ms** and multiple routing attempts; a fragmented RGBW command still timed out after the security hotfix. Its reported last-working route remained direct at 100 kbit/s. Selecting a direct **40 kbit/s first-attempt preference** changed a ping to **10 ms**, one attempt, channel 1. Repeating the renewed-S2 RGBW test completed transport in **117 ms**, received encrypted success, and drained the color command in about **160 ms**. Every transmission in that exchange took 20 ms. No USB, antenna, firmware, RF region, or power setting changed during this comparison.

The initial five route preferences made Living Room Off/High complete, but High still took 17.6 seconds. The trace isolated a **6,440 ms**, eight-attempt route to node 8 through nodes 3/5; a direct 40 kbit/s preference then returned a 30 ms ping. This warranted individually checking the other active nodes, rather than assuming a successful single-device test proved the whole room.

The resulting **26 verified preferences** are declared in `new-hass-configs/zwave-route-preferences.json`. Twenty-four prefer 40 kbit/s; nodes **14 and 32** needed direct 9.6 kbit/s to reduce roughly one-second ping delays to **66–67 ms**. Node 5 uses repeater 6; the other verified paths are direct. Each preference was retained only after a fast successful ping, with unsuccessful trials reverted. Node 4 did not answer and was reverted; nodes 23/28's scene exclusions remain. A priority route is the first transmission attempt, not a prohibition on fallback routing: see the [driver's routing API](https://github.com/zwave-js/zwave-js/blob/v15.31.1/packages/zwave-js/src/lib/controller/Controller.ts).

Use `just zwave-routes check` to compare the live controller with the declaration. `just zwave-routes apply` reapplies it after checking the network identity and complete node list and saving the prior routes privately under `new-hass-configs/backups/zwave-js/`. `just zwave-routes remove` removes only matching application preferences and leaves different manually configured preferences alone. Removing a preference returns routing choice to the controller; dynamically learned routes may differ from the historical baseline. The preferences are stored in the controller, not in an ongoing polling loop. Reassess them after controller, device, or RF-environment changes instead of running a network-wide heal that selects the failing rates again.

The final **13:44 Living Room Off/High** acceptance passed:

| Measurement | Off | High |
| --- | ---: | ---: |
| First changed target reported | 331 ms | 343 ms |
| Median changed target reported | 2,038 ms | 2,611 ms |
| Last changed target reported | 4,321 ms | 4,890 ms |
| Entire dispatcher/convergence complete | 6,874 ms | 7,978 ms |

The acceptance trace contained **32 successful RF transmissions, all at most 80 ms**, with **zero command timeouts, invalid/duplicate payloads, low-security discards, or controller jams**. The desk lamps were unavailable and skipped; the intentionally removed palm remains absent. Ryan confirmed the restored High setting looked physically correct. The final 13:47 inventory had only nodes **4 and 28** marked dead, down from six at 13:21. Unrelated non-Z-Wave unavailable entities remain separate issues. One node-6 error appears in the wider final-inventory log window before this clean acceptance window; this is not a long-duration reliability claim.

The radio measurements establish a failing rate/path and a working bypass, not the physical origin of the high channel-0 reading. Do not attribute it to the USB hub without an isolation result. The driver correction and verified route preferences are the implemented remedies. An upstream driver release fixing the regression is the eventual replacement for the version-specific backport.

Private evidence: `20261013-132123/transport-security-fix/` contains the before/after fragment logs, route snapshots/trials, and final scene trace; `20261013-133251` is the hotfix-only scene failure, `20261013-133811` is the first route-improved scene, `20261013-134408` is final acceptance, and `20261013-134711` is final inventory, all under `new-hass-configs/inventory_snapshots/zwave-scene-audits/`. The Home Assistant configuration tests, nine hotfix/route tests, and live `just zwave-routes check` passed. Runtime logging was restored to persistent info afterward.

## Initial Radio Investigation: 2026-10-12

The controller is a Home Assistant Connect ZWA-2 in the server closet near an access point, switch, and other equipment. The Home Assistant app was 1.9.1, Z-Wave JS 15.31.1 / server 3.11.0, and controller firmware 1.2.0 / SDK 8.0.0. The controller reported listening enabled, USA (Long Range), normal transmit power -1 dBm, and calibration 0 dBm. No radio-setting change was justified by this inspection.

The 20:40–21:06 local incident window contained 114 invalid-payload entries, 16 ZW0201 timeouts, and a controller jam lasting about 4.2 seconds. These are log-entry counts, not independent failed scene counts. Before restart, the serial-link counters showed no NAK, CAN, ACK timeout, response timeout, or callback timeout.

File logging had become disabled again. Persistent info logging with seven retained files was restored, preserving all unrelated app options, and only the Z-Wave JS app was restarted once. A temporary runtime debug trace exposed repeated startup transmissions taking about 2.4 seconds and three attempts, with fallback to 40 kbit/s. Startup discovery itself occupied the queue for roughly two minutes; do not count a command queued during startup as an isolated steady-state test.

Idle background measurements at 21:19–21:24 repeatedly showed channel 0 at **-64 to -70 dBm**, versus approximately **-103 to -107 dBm** on channels 1 and 2. After moving the antenna within its existing cable reach, samples at 21:25–21:27 still showed channel 0 at **-69 to -74 dBm**. The move did not establish a healthy radio environment. [Silicon Labs identifies background-RSSI channel 0 as 100 kbit/s in this region](https://docs.silabs.com/z-wave/8.0.0/z-wave-serial-api-host-app-programming-guide/08-serial-api-commands). The [Z-Wave JS troubleshooting guide](https://zwave-js.github.io/zwave-js/#/troubleshooting/first-steps) recommends an idle noise floor near -110 dBm for an 800-series controller and separation from USB equipment and server racks. Interference or a controller fault remains a strong lead; the emitting source has not been isolated.

After startup, two individual node-24 brightness changes received S2 Supervision Success in approximately 0.55–0.59 seconds, using a 9.6 kbit/s route through node 3. The operational Guest Bathroom Off/Medium exercise then reported each changed target in about 1.3 seconds and completed its convergence window in about three seconds. Both received successful supervision reports, but the off command also produced four duplicate-payload entries. This is partial functionality, not proof of a reliable network. The original half-brightness state was restored.

The 21:32 Living Room Off/High exercise reproduced the failure. Both exceeded their 45-second observation windows even though the dead desk lamps were skipped. Non-Z-Wave targets responded in under a second, while later radio transmissions took 6–10 seconds with up to ten routing attempts; node 10 required repeated security exchanges. The High operation continued after the observation timeout and eventually finished after several minutes. Ryan physically confirmed that the original lighting was restored. The final idle samples still showed channel 0 at -71 dBm. Runtime debug logging was then returned to info, with persistent file logging verified enabled.

Host hardware inspection found the ZWA-2 and Sonoff Zigbee radio on the USB 2 companion side of a GenesysLogic USB 3 hub. This does not identify whether the hub is internal or external and does not prove it caused the failure. Ryan could not change that connection during this session. The October 13 software regression above is directly reproducible without changing USB hardware.

Evidence is in `new-hass-configs/inventory_snapshots/zwave-scene-audits/20261012-210840/` (`repair-debug.log`, `background-rssi.json`, capability/statistics exports, and redacted diagnostics), the `20261012-212638` guest-bath exercise, and the `20261012-213221` living-room exercise. These local snapshots are ignored and are not published with the wiki.

The high background reading and slow RF acknowledgements remain separate observations; do not treat them as proof of USB interference or make relocation a prerequisite for fixing the confirmed software defect. After correcting the fragment handling, measure remaining retry/timeout behavior independently. Do not compensate by repeatedly restarting, increasing scene traffic, changing regional settings, or declaring cached Home Assistant states proof of physical output.

## Current Bathroom Lighting Baseline

The five main bathroom bulbs are Zigbee devices on ZHA. These are the current
scene values on Home Assistant's 0–255 scale:

| Device key | Active entity ID | High | Medium | Low | Off / All Off |
| --- | --- | ---: | ---: | --- | --- |
| `bathroom_vanity_left` | `light.light_bathroom_vanity_left` | 254 | 89 | off | off |
| `bathroom_vanity_right` | `light.light_bathroom_vanity_right` | 254 | 89 | off | off |
| `bathroom_abovesauna` | `light.light_bathroom_abovesauna` | 254 | off | off | off |
| `bathroom_edison_top` | `light.light_bathroom_edison_top` | 254 | 89 | off | off |
| `bathroom_edison_bottom` | `light.light_bathroom_edison_bottom` | 254 | 89 | 20 | off |

- The vanity and above-sauna bulbs are Third Reality `3RCB01057Z` color bulbs supporting `color_temp` and `xy`. Edison-top and Edison-bottom are brightness-only Sengled `E11-N1G` bulbs. All five report 254 as maximum brightness.
- Compatible on/off calls should be grouped as non-Z-Wave targets. The above-sauna bulb must not be isolated or paced as a Z-Wave load.
- Use Bathroom Low to leave only Edison-bottom lit while keeping the vanity bulbs powered as Zigbee routers. See the [ZHA runbook](sonoff-zigbee-thread.md#verification-and-recovery) for the observed parent and delivery timing.
- Former Z-Wave nodes 38 (vanity-left), 39 (vanity-right), and 40 (above-sauna) are retired and absent from the active device registry and Z-Wave value inventory.
- The retired entity IDs `light.light_bathroom_vanityleft` and `light.light_bathroom_vanityright` must not appear in source or generated configuration.
- Home Assistant retains records for removed entities under `core.entity_registry.data.deleted_entities`. These are deletion tombstones, not active entities or callable service targets; active-remnant audits must inspect `data.entities`, the device registry, and the live state machine.
- Dashboard webhooks `scene_bathroom_high`, `scene_bathroom_medium`, and `scene_bathroom_off` route to their blocking `script.fast_scene_bathroom_*` wrappers. `bathroom_low` is available as a generated scene/script even though it has no dashboard webhook.

## Scene Dispatch and Concurrency Contract

All generated scene entry points must follow this path:

```text
button/webhook/dashboard
  -> script.fast_scene_<scene_id> (mode: restart; records affected-scope intent)
  -> script.fast_scene_dispatch (mode: parallel; disjoint requests may overlap)
  -> per-room dispatcher (mode: restart; newest preset in that room wins)
  -> health and full target-state mismatch filter
  -> non-Z-Wave and Z-Wave branches start concurrently
  -> global queued Z-Wave gate, one submission paced every 500 ms
  -> after 2 s, resubmit only targets whose actual state still differs
```

The layers are intentionally separate:

- Each target is assigned to an intent scope derived from every room family that controls it. Disjoint scopes remain additive; a newer request invalidates only unsent work for scopes it touches. A shared kitchen/living target therefore uses the newest of those two intents, while Kitchen High and Living High can complete together. `all_off` writes every scope and remains a whole-house override.
- The public wrapper uses `restart`, while the shared dispatcher uses bounded `parallel`. Per-room dispatchers use `restart`, so a newer preset in one room cancels that room's older unsent work without canceling a different room. Every queued Z-Wave call checks its scope token immediately before transmission, which also makes already-queued stale calls harmless.
- Generated scene automations use `restart`, call `script.fast_scene_<scene_id>` directly, and pass the physical source entity as `origin_entity_id`. The initial pass omits that locally operated load because the paddle already changed it; the convergence pass can still correct it. Hand-written Central Scene automations must pass the same field.
- A physical Central Scene request restarts a 900 ms RF quiet window before the global gate transmits. This protects a second nearby double-tap notification from immediate command traffic. Dashboard and webhook requests have no physical origin and start without that delay.
- The dashboard's authenticated Core API route necessarily starts the wrapper through `script.turn_on`; its one-second request gate still handles duplicate browser delivery, while the wrapper's own `restart` mode makes a later accepted request authoritative.
- Compatible `zwave_dimmer_46203` and `zwave_switch_light` targets use Switch Multilevel CC38 `zwave_js.set_value` with `wait_for_result: false`, `targetValue`, and `transitionDuration: 0s`. The on/off-only type still represents dimmer hardware, so on/off levels are 99/0 rather than CC37 booleans.
- Non-Z-Wave calls and the bounded Z-Wave branch begin concurrently. A slow Hue, ZHA, or switch service response must not create a one-second gate before the first Z-Wave transmission.
- Multicast remains deny-by-default, with no current allowlist. The former Minoston MP22ZD group initially passed controlled trials but later failed repeatedly in normal operation, so all compatible devices now use isolated non-waiting CC38 `set_value`. GE 46203 and Zooz ZEN31 devices remain isolated as well.
- Before dispatch, unavailable/unknown entities and entities whose enabled Z-Wave node-status sensor is `dead`, `unavailable`, or `unknown` are omitted. Every scene sends only targets whose complete requested state differs, including brightness, RGB/RGBW, white value, and Kelvin color temperature. This avoids redundant RF traffic for both on and off scenes.
- A device with `fastSceneForceOnDispatch: true` is the narrow exception to mismatch-only dispatch: turn-on requests are sent during both the initial and convergence passes even when Home Assistant already reports a match; turn-off remains mismatch-only. Node 7 (`living_curtains`) uses this because its aggregate RGBW entity remained optimistically `on` while the physical strip was dark. Do not broaden this workaround without a reproduced physical/cache mismatch; it intentionally adds one retry to the paced Z-Wave queue.
- Every service action uses `continue_on_error: true`. An action-level failure is logged by Home Assistant but does not abort the remaining healthy work.
- Empty Z-Wave batches are skipped. The global queued gate places the 500 ms spacing after each actual submission, so concurrent room requests cannot collapse back into an unsafe burst.
- Skipped targets fire `fast_scene_targets_skipped`. The manual `Fast Scene Skipped Targets Alert` automation turns that into one replace-in-place persistent notification; it does not retry the target inside the scene.
- Devices with `fastScenePriority: "last"` are placed after normal Z-Wave loads. For a device that must receive no operational traffic, use `sceneStatus: "temporarily_excluded"` instead. Nodes 23 and 28 currently use that stronger exclusion and remain present only for inventory/health reporting; node 23's Central Scene trigger remains active. Node 11 returned on 2026-09-01 and was restored to normal scene generation only after live Off/High exercises proved its explicit RGBW endpoints responsive without new RF errors.
- `DEFAULT_MAX_ZWAVE_CALLS_PER_STEP` is one. After removing the failed Minoston multicast allowlist, a live two-call Living High/Off replay still produced a same-burst decode/invalid-payload cluster on nodes 4 and 6, so submissions were serialized on 2026-08-31. Two more Living replays on 2026-09-01 produced controller jams, invalid frames, and node-6/node-10 timeouts at 250 ms even with one global gate; `DEFAULT_ZWAVE_BATCH_DELAY_MS` is therefore 500 ms across all concurrent scene requests.
- After the initial worker dispatch and a two-second delay, the per-room dispatcher calls the same compact worker in mismatch-only mode. A newer preset restarts that room's convergence delay; a newer overlapping or whole-house intent invalidates stale calls through scope tokens. This is required because a service call already in flight cannot be revoked.
- Do not replace the wrapper's direct `script.fast_scene_dispatch` action with non-blocking `script.turn_on`; the blocking link keeps automation completion and diagnostics tied to the entire scene request.
- Native `scene.<scene_id>` entities remain generated for Home Assistant UI/compatibility, but operational controls, diagnostics, automations, and tests must activate `script.fast_scene_<scene_id>`. Calling `scene.turn_on` bypasses health filtering, bounded Z-Wave batching, skipped-target reporting, and latest-intent cancellation.
- Never turn off an outlet that supplies a smart bulb. Mark it `includeInAllOff: false` and `allowSceneTurnOff: false`, leave it out of room-off/low scenes, and turn the bulb entity off instead. The generator rejects any future scene that tries to cut a protected outlet.

After changing this path, run a scene and its opposite in one Newark exercise from the repository root.

```bash
bash -c 'source talos/scripts/nvm_use.sh &&
  SITE=newark just -f new-hass-configs/Justfile zwave-exercise-scene --scene kitchen_high --scene kitchen_off'
```

The exerciser must wait for `script.fast_scene_dispatch` to return to `off`, not merely for targets to momentarily match. Otherwise an earlier scene can still be sending commands after a later scene starts.
Targets that are missing or already `unavailable` before the exercise are reported and skipped. A target that becomes unavailable during the exercise still fails it; this distinction caught the smart-bulb power-cut bug without making known dead devices render every exercise useless.
Transition duration is a command option, not a persisted state attribute, so the exerciser does not compare it. It accepts a one-point Home Assistant brightness difference caused by round-tripping Z-Wave's 0..99 level through Home Assistant's 0..255 scale.

ZHA color-temperature lights report the Kelvin equivalent of a whole-mired value. For example, the bathroom bulbs report 2702 K after a 2700 K request. The dispatcher and exerciser accept that exact round trip for Zigbee targets so a matching bulb does not receive an extra turn-on command during convergence.
The exerciser reads one bulk Home Assistant state snapshot per poll and records `targetTimings` for each entity. Its console prints first/median/last response for targets that actually changed. Overall settle time includes the two-second convergence window; use the changed-target timing to judge visible responsiveness and settle time to judge end-to-end correctness.

From the repository root, regenerate the Newark deployment files with the pinned Node runtime.

```bash
bash -c 'source talos/scripts/nvm_use.sh && just -f new-hass-configs/Justfile generate'
```

`new-hass-configs/scripts.yaml` is the ignored merged deployment artifact. Edit `new-hass-configs/config-generator/src/scene-generation.ts` and related TypeScript sources, then review `new-hass-configs/generated/scripts.yaml`. The component's `check` recipe generates the same candidate and validates it in an isolated local Core container. Deployment prechecks also regenerate the candidate.
The intent helpers are generated at `new-hass-configs/generated/input_text.yaml` and included by `configuration.yaml`; do not edit helper names or values manually.

## Grid Dashboard Lighting Contract

The grid dashboard's Sun, Dim, and Moon controls call the fast scripts through:

```text
Lights.Scene
  -> POST /scenes/scene_<room>_<preset>
  -> script.fast_scene_<room>_<preset>
```

- The dashboard builds `lightSceneRooms` from each room’s `lightingSceneRoom` in `home-model/rooms.json`.
- Every mapped dashboard room must have generated `high`, `medium`, and `off` scripts. The dashboard test suite calls the production generator directly with the scene registry and checks its script IDs.
- Patio uses the `outdoor` lighting scene family. Its Sun, Dim, and Moon buttons call `outdoor_high`, `outdoor_medium`, and `outdoor_off`.
- The Moon double-press action is global `all_off`. Its single-click action must be delayed/cancelled so a desktop double-click cannot run both room-off and all-off.
- The dashboard server coalesces identical scene requests received within one second. This catches duplicate browser/touch delivery while preserving intentional retries after the window; Home Assistant's restart-mode wrapper makes the newest accepted request authoritative.
- The authenticated add-on path starts a fast-scene wrapper through the Core API and returns promptly. Standalone development can use `HASS_WEBHOOK_BASE`; that fallback retains its request timeout, but generated webhook automations now use the same restart/latest-intent path.
- Validate at least one live dashboard pair after deployment: click Sun, verify the intended `script.fast_scene_*_high` `last_triggered`, click Moon, and confirm every target is off.

## Qualify a Z-Wave JS app update

Record the installed app, driver and server versions and capture a fresh
`just zwave-inventory` snapshot before the update. Confirm the old and proposed
app images are available for the host architecture. Review the release notes
for changes to the installed hardware and the driver behavior this runbook
depends on.

1. At an approved quiet time, export the controller NVM through **Settings →
   Connectivity → Z-Wave → Download backup**. Store a protected copy off the
   host and verify the downloaded image parses and matches the current
   controller and included node set. Keep the NVM copy and network keys private.
   [Z-Wave backup documentation](https://www.home-assistant.io/integrations/zwave_js/#backing-up-your-z-wave-network)
2. Create a separate protected Supervisor partial backup selecting only
   `core_zwave_js`. Match the off-host checksum, authenticate the encrypted app
   payload, and verify the saved app version, settings, plugin registration,
   and priority device files in an isolated restore. Preserve the backup's
   recovery password in its separate private envelope.
   [Partial backup and restore API](https://contributors.home-assistant.io/apps/supervisor-api/backups/#post-backupsnewpartial)
3. Check whether the installed driver activated the backport using its exact
   version and persistent log. Evaluate the candidate against the existing
   regression and physical acceptance checks before retiring the registration.
   Run the Core and radio changes as separate steps with a health checkpoint
   between them if they share a window.
4. After the radio update, verify the reported versions, fresh node inventory,
   route preferences, persistent logs, and representative `script.fast_scene_*`
   responses. Confirm the intended aggregate RGBW output physically and restore
   the starting lighting state. Keep the established node exclusions.
5. If the radio app fails acceptance, use the verified native partial backup to
   restore only `core_zwave_js` and check the restored version, settings and
   devices. Reserve NVM restore for controller recovery after verifying the
   backup and deciding that the adapter state needs to be restored.

## Persistent Logs and Route Maintenance

Keep Z-Wave JS file logging enabled so a host restart does not erase the evidence:

- `log_to_file: true`
- `log_level: info`
- `log_max_files: 7`
- logs: `/app_configs/core_zwave_js/logs/zwavejs_YYYY-MM-DD.log` on current Home Assistant; older installations expose `/addon_configs/core_zwave_js/logs/` instead. Discover the existing directory rather than assuming the old path.

Read the app options before changing them and preserve every unrelated option, including network keys. Logging options are applied at app startup, so coordinate one Z-Wave JS app restart with any pending device-config deployment; a Core or host restart is unnecessary. Afterward, verify both the saved options and a newly written persistent log with current timestamps. Saved options alone do not prove the driver is writing files.

On 2026-10-06, app 1.8.1 had file logging disabled and the latest persistent log ended on September 16. File logging was restored at info level with seven retained files, using the same app restart as the RGBW priority-config deployment. Verification found the app started and a fresh `zwavejs_2026-10-06.log` containing current startup entries.

Individual route rebuilds are Home Assistant WebSocket commands, not registered services in this installation:

```json
{
  "type": "zwave_js/rebuild_node_routes",
  "device_id": "<home-assistant-device-id>"
}
```

Run rebuilds sequentially. Confirm `rebuilt routes successfully` for each node in the persistent log before starting the next one.

## RGBW Controller Findings

The Zooz ZEN31 and Fibaro FGRGBW-442 controllers expose an aggregate RGBW light on endpoint 1, individual color-channel dimmers on endpoints 2-5, and unused 0-10 V sensor inputs on endpoints 6-9. Two distinct issues must not be conflated:

- Z-Wave JS automatically refreshes Multilevel Sensor values when all of a command class's values are more than six hours old. On these controllers that produces one root voltage query plus queries for endpoints 6-9, often taking roughly a minute per node. Every installed RGBW controller currently has parameters 20-23 set to `2` (ordinary momentary-switch mode), so none is using an analog input. Disabling the Home Assistant voltage entities does not stop this driver-level refresh.
- Scene generation does not pair RGBW entities automatically. White, color, and off scenes all address aggregate endpoint 1 exactly once. White scenes send explicit `rgbw_color: [0, 0, 0, level]` and matching brightness. Individual channel entities, including `_white`, are diagnostic-only and must not appear in operational scenes.

The 2026-10-06 investigation traced the ineffective `compat.disableAutoRefresh` flag to the deployed driver's implementation: Home Assistant app 1.8.1 bundles Z-Wave JS UI 11.24.1 / driver 15.29.0, whose [`MultilevelSensorCC.shouldRefreshValues`](https://github.com/zwave-js/zwave-js/blob/v15.29.0/packages/cc/src/cc/MultilevelSensorCC.ts#L556) never checks that flag. A `User-provided device config loaded` message proves parsing, not suppression.

Repo-owned priority imports now additionally remove only Multilevel Sensor CC49 (`0x31`) from all endpoints using the driver's [supported compatibility override](https://github.com/zwave-js/zwave-js/blob/v15.29.0/docs/config-files/file-format.md#commandclassesremove). This is installation-specific: the input modes are ordinary momentary switches (parameters 20-23 = 2), the voltage inputs are unused, and no generated or manual automation consumes them. Switch Multilevel, Color Switch, Configuration, and Meter command classes remain available. Remove this override before using analog inputs on these models. Retain `disableAutoRefresh` for compatibility, but do not rely on it as proof.

The supported priority directory is `/config/config`, persistently mapped to `/app_configs/core_zwave_js/config` (the deployment recipe also detects legacy `/addon_configs`). Deploy with `just zwave-deploy-device-configs`; this restarts only Z-Wave JS. Restarting is not enough when adding command-class removals: driver 15.29.0 loads a cached complete node without reapplying those overrides. The 2026-10-06 restart loaded all 11 files, but live `zwave_js/node_capabilities` still exposed CC49 on endpoints 0 and 6-9. A targeted node-3 re-interview then removed CC49 from every endpoint while preserving aggregate Switch Multilevel (38), Meter (50), and Color Switch (51). For a future device that still exposes CC49, apply the change through a targeted re-interview, waiting for readiness and verifying capabilities afterward. Skip dead nodes. Do not re-interview already-correct devices or run interviews concurrently.

Activation on 2026-10-06 completed for nodes **3, 8, 10, 11, 13, and 14**. Final live capability reads verified CC49 absent on every endpoint and aggregate CC38/50/51 retained; all six were alive and ready. The sequence was stopped after expanded log inspection found one node-10 timeout, duplicate/invalid payloads on nodes 10/11, and a controller jam that recovered after 1.03 seconds. Node 14 was already in flight when the local runner was stopped; it completed and recorded one further duplicate-payload message. Do not describe this activation window as error-free.

At the end of the October 6 investigation, nodes **15, 32, 33, and 42** still needed activation and node **7** was dead. Evidence: `new-hass-configs/inventory_snapshots/zwave-scene-audits/20261006-rgbw-refresh-fix/final-capabilities-and-status.json` and `activation.log`.

**Superseding live verification on 2026-10-12:** all 11 RGBW nodes (**3, 7, 8, 10, 11, 13, 14, 15, 32, 33, 42**) already had CC49 absent from every endpoint and CC38/50/51 retained on aggregate endpoint 1. No further activation or re-interview was performed or needed. Do not attribute the October 12 failures to the unfinished October 6 activation list. The capability result alone is not a long-duration radio-health test.

Verify the subsequent persistent log across the automatic refresh interval (randomized 50-70 minutes, with stale values older than six hours). A short quiet startup window cannot prove long-term suppression. Setting parameter 64 to periodic reporting is not a remedy: it applies in analog-input mode and adds mesh traffic.


Registry bindings must also be audited by immutable Z-Wave value ID, not by a friendly entity name. As of 2026-09-01, most `_white` entities point to Switch Multilevel endpoint 5, but two do not:

- node 7 `light.light_living_curtains_white` points to endpoint 4; endpoint 5 is `light.light_living_curtains_5` and is disabled
- node 10 `light.light_living_windowsillright_white` points to endpoint 2; endpoint 5 is `light.light_living_windowsillright_5`

The two bindings were corrected on 2026-09-01: both canonical `_white` entities now point to endpoint 5, and their endpoint 2-4 entities are explicitly named red/green/blue and disabled. This is useful registry hygiene, but it does not make the individual endpoints suitable for scene control. Later physical testing showed all Kitchen and Living `_white` entities reporting `on` while their strips remained dark; paced aggregate commands energized all eight strips immediately.

After any RGBW change, verify all three layers:

1. The live entity registry maps `_white` to `-38-5-currentValue` and keeps endpoints 2-4 disabled; treat these as diagnostic entities only.
2. Every generated white, color, and off scene contains the aggregate entity exactly once and contains no `_white` entity. White targets include explicit `[0, 0, 0, level]` RGBW data.
3. Physical strips match the requested output; Home Assistant endpoint state alone is not accepted as proof.
4. The Z-Wave JS startup log reports `User-provided device config loaded` for the RGBW nodes after `just zwave-deploy-device-configs`.
5. The subsequent persistent log contains no new `Multilevel Sensor CC values may be stale, refreshing` sequence for those nodes; the startup message alone is not sufficient evidence.

## Home Assistant and Community Guidance

- Home Assistant scripts are sequential by default, stop on an action error by default, and wait for every branch in a `parallel` block. Use `continue_on_error` for expected device failures, but do not mistake parallel syntax for a timeout: [Home Assistant script syntax](https://www.home-assistant.io/docs/scripts).
- The Z-Wave JS integration exposes a node-status diagnostic sensor for each node and explicitly shows using it to detect and ping dead nodes. It also exposes per-node statistics and a per-device **Rebuild routes** action for diagnosing unexpected delays: [Home Assistant Z-Wave integration](https://www.home-assistant.io/integrations/zwave_js/).
- Home Assistant recommends a USB extension cable as the first RF/USB-interference troubleshooting step, followed by rebuilding routes for the affected device. Network-wide route discovery is heavy and should be used sparingly; polling can flood a low-bandwidth Z-Wave network and is a last resort: [Home Assistant Z-Wave troubleshooting](https://www.home-assistant.io/integrations/zwave_js/#troubleshooting).
- Community reports describe large group-off bursts producing dead nodes and commonly use paced, sequential ping recovery rather than simultaneous retries. That pattern supports this repo's low-concurrency dispatcher, but automatic pinging is not used as a permanent mask for a repeatedly dead mains node: [dead-node automation discussion](https://community.home-assistant.io/t/automate-zwavejs-ping-dead-nodes/374307?page=9) and [paced ping example](https://community.home-assistant.io/t/automate-zwavejs-ping-dead-nodes/374307?page=7).
- Whole-house scene users independently report that one unavailable light aborts later actions unless `continue_on_error` is set: [continue after unavailable device](https://community.home-assistant.io/t/automation-to-continue-after-device-unavailable/616876) and [whole automation failed because one light was unavailable](https://community.home-assistant.io/t/whole-automation-failed-because-one-light-was-unavailable/766510).

Operationally, a dead mains-powered node should be repaired, excluded, or replaced. Pinging can confirm/recover a transient failure; it should not be scheduled aggressively while scenes are running, because that adds exactly the traffic this dispatcher is designed to bound.

## 2026-08 Incident Findings

- Five controller `jammed` states were present in recorder history; four immediately followed large native-scene fanouts. This was the strongest evidence that unbounded scene concurrency was the initiating fault.
- Kitchen nodes 12, 13, and 14 became dead during the incident and recovered after the controller/host restart. Their routes, plus noisy node 23, were rebuilt successfully afterward.
- Four-call batches without an inter-batch delay still produced a large invalid-payload flood. Two-call batches paced one second apart removed that flood in a live All Off replay and kept the dispatcher active for the actual 27-second drain interval.
- The paced replay isolated residual timeouts to nodes 23 and 28. Node 28 (`switch.light_living_sillleftpower`) then failed all five neighbor-refresh attempts during a route rebuild. Treat that as a physical mesh/device-path problem; inspect power, placement, nearby repeaters, or replace/exclude-reinclude the outlet rather than rebooting the host or increasing scene concurrency.
- A Z-Wave stick unplug immediately before the host reboot explains the final USB disconnect messages only. Do not misclassify a user-initiated unplug as the original fault when symptoms predate it.
- A first high-to-off exercise exposed a false-positive test: target states briefly matched while the high script was still running, then late high commands overwrote the off commands. This led to the shared dispatcher and dispatcher-aware exercise polling.
- After remediation, the live dashboard Kitchen Sun/Moon path reached the correct fast scripts and a high-to-off exercise settled in roughly two seconds per scene without a new controller jam or command timeout.
- Live All Off verification exposed a separate power-model error: it cut power to the Flamingo Hue bulb, making the bulb unavailable. The power outlet is now excluded from All Off and bedroom off/low scenes.
- The 2026-08-20 post-deployment All Off replay settled all 50 reachable targets in 27.46 seconds and skipped five unavailable entities without aborting. Nodes 2 and 16 were already dead and were omitted; the only new RF errors were two timeouts from node 4 and one from last-priority node 28. This confirms the resilience path works while also showing that batching cannot repair weak physical routes.
- On 2026-08-21, nodes 2 and 16 were removed from the controller. Each removal was accepted but its completion event timed out; a single Z-Wave JS restart reconciled runtime state with controller NVM and Home Assistant then cleaned the active device/entity registry. A fresh inventory showed all 31 remaining nodes Alive and ready, with zero unhealthy Z-Wave nodes. The pre-removal NVM backup is ignored at `new-hass-configs/backups/zwave-js/zwave_js_backup_2026-08-21_before-removing-nodes-2-16.bin` (SHA-256 `0430357f705cd330f1c3dbb94eab6a229dbb35170b1a3403b8a5a965312e7356`).
- Later on 2026-08-21, recorder/logbook history showed the shared queued dispatcher active for 19.3 seconds while Living Room, Guest Bathroom, and Kitchen requests waited behind one another. Guest Bathroom Medium was requested at 22:02:00 but its two lights were not commanded until 22:02:06/07. This was stale-work serialization, not unavoidable RF latency.
- Guest-bath hold notifications were received as `KeyHeldDown`/`KeyReleased`; they were not lost events. Those holds directly changed the local loads after the paired-off scene, which explains the apparent scene reversal. Only single/double taps are mapped to room scenes today; use direct Z-Wave association if synchronized hold-to-dim behavior is desired rather than adding an HA polling loop.
- A same-value `zwave_js.multicast_set_value` trial on nodes 23 and 24 partially updated node 23, left node 24 unchanged, and logged `Unable to set value via multicast`. A later GE 46203 group trial generated an invalid-payload storm, and a Zooz ZEN31 group was a no-op. Those devices remain isolated.
- A model-homogeneous multicast trial on Minoston MP22ZD nodes 4, 6, 9, and 12 initially succeeded in both directions: all four state timestamps landed within 2 ms, with the action completing in 187–339 ms. Normal-operation calls later failed at 2026-08-30 23:59, 2026-08-31 01:51, and 2026-08-31 08:17 with `Unable to set value via multicast`; the allowlist was removed on 2026-08-31 and the four plugs returned to bounded unicast.
- The first bounded-unicast Living High/Off replay then changed every responsive target but produced a same-burst decode/invalid-payload cluster on nodes 4 and 6. This met the runbook's multi-node concurrency heuristic, so the production cap was reduced from two simultaneous submissions to one on 2026-08-31 while retaining 250 ms pacing.
- After switching wrappers/automations/dispatcher to `restart`, using `wait_for_result: false`, forcing `transitionDuration: 0s`, and reducing residual pacing to 250 ms, the pre-convergence guest-bath dispatcher returned to `off` in about 10 ms. A real off-to-medium exercise settled both nodes in 1.36 seconds and medium-to-off in 1.27 seconds, with no new Core scene-service error. The current public dispatcher deliberately remains active through its convergence check.
- Node 23 continues to time out while acknowledging commands even after a targeted route rebuild completed successfully. Its load still changes, but the device/security exchange is defective. Keep it isolated and non-waiting; plan to exclude/re-include or replace node 23 if the timeout traffic continues.
- Live inventory exposed a protocol regression in Kitchen High: nodes 12, 19, and 20 have CC38 `targetValue` but no CC37 value, so Core rejected the generated Binary Switch commands and three lights never turned on. The generator now uses CC38 99/0 for every `zwave_switch_light`; five repeated Kitchen High/Off cycles then settled all 9/9 targets.
- A 100 ms pacing trial made Living High faster but produced four invalid payloads and a new node-3 timeout, so 250 ms was retained at that stage. Running the independent non-Z-Wave branch concurrently still provides immediate visible response while isolated Z-Wave calls remain bounded.
- Later 2026-09-01 Living Off/High verification showed that 250 ms also remained below the reliable floor under a full room transition: one run produced 16 invalid payloads and two controller-jammed events; a narrowed retry still produced four invalid payloads plus node-6 and node-10 timeouts. Production pacing was increased to 500 ms before commit.
- The final 500 ms Living Off/High replay settled all reachable targets without a controller jam or node timeout and left the curtain at full aggregate white. One invalid frame remained at 19:53:24 while node 3 (`living_behindtv`) was in an automatic endpoint-sensor refresh that began during the scene despite its loaded priority config; that residual background-refresh fault is distinct from scene submission pacing.
- In two final rapid sequences (Living High, Kitchen High, Guest Bathroom Medium, All Off at 300 ms intervals), All Off was accepted in 39–92 ms, all 46 reachable targets were off 3.9–5.9 seconds after the final request, and no stale command reactivated a target during either five-second quiet window. Before the mismatch-only convergence pass, the same test left `living_light_floor` on for more than 30 seconds.
- On 2026-09-01, Kitchen High followed about 0.8 seconds later by Living High canceled Kitchen's global restart dispatcher. Repeating the order reversed which room was canceled, and the associated command bursts produced invalid frames and node timeouts. Dispatch was changed to per-scope additive intent plus per-room restart dispatchers, a single global paced RF gate, a 900 ms Central Scene quiet window, and initial suppression of the physical source load. The same audit also found Office High/Medium/Low using the retired scene key `color_temp`; generated scenes now use `color_temp_kelvin`.
- On 2026-09-01, nodes 11 and 28 were still dead and node 23 still produced acknowledgement timeouts. All logical entries for those loads were marked `sceneStatus: "temporarily_excluded"`, removing them from native scenes, fast calls, All Off, intent scopes, and convergence while retaining inventory visibility and node-23 Central Scene events.
- The same remediation corrected node 7 and node 10 `_white` registry bindings from endpoints 4 and 2 to endpoint 5, disabled and named the individual color endpoints, removed automatic RGBW pair expansion, and changed off scenes to use one aggregate command. Repo-owned priority configs loaded successfully for every installed ZEN31/FGRGBW-442 node but the original refresh flag alone did not suppress the sensor refresh path. Later live testing proved endpoint 5 was still not a reliable operational control path: all Kitchen and Living `_white` entities reported `on` while the strips were dark, while one paced aggregate command per controller turned on all eight strips. Operational white scenes now use aggregate RGBW `[0, 0, 0, level]` commands; individual endpoints remain diagnostic-only.
- On 2026-09-01, the Living curtain strip later remained physically dark while its aggregate entity still reported the exact Living High state from the prior exercise. An identical turn-on did not produce a state transition, while a forced aggregate Off/On produced fresh live transitions. Node 7 is now the only `fastSceneForceOnDispatch` target, so both the initial and existing convergence passes transmit its requested aggregate on state instead of trusting the optimistic cache. The first broader trial also forced off and coincided with node-4 nonce errors, invalid frames, and two controller-jammed events; force dispatch was therefore restricted to on requests before commit.
- Later on 2026-09-01, node 11 (`kitchen_dining_nook`, also called the living nook) returned to `alive` without being targeted by a scene. While it was still structurally excluded, a Kitchen Off/High exercise changed the other kitchen loads but left both node-11 entity timestamps untouched, proving the exclusion was effective. A subsequent fresh inventory showed node 11 healthy with zero registry drift; its temporary exclusion was then removed. Nodes 23 and 28 remain excluded.

## Files Involved

- [`new-hass-configs/config-generator/src/scene-generation.ts`](../../new-hass-configs/config-generator/src/scene-generation.ts)
- [`new-hass-configs/config-generator/src/cli/zwave-scenes.ts`](../../new-hass-configs/config-generator/src/cli/zwave-scenes.ts)
- [`new-hass-configs/config-generator/src/devices.ts`](../../new-hass-configs/config-generator/src/devices.ts)
- [`new-hass-configs/config-generator/src/scenes.ts`](../../new-hass-configs/config-generator/src/scenes.ts)
- [`docs/operations/zwave-product-catalog.json`](../../docs/operations/zwave-product-catalog.json) for stable make/model/product identity references. Do not use it for live health; use fresh inventory snapshots for node status and availability.

## When To Patch The Generator

Patch the generator when one of these is true:

- a Z-Wave-backed light or switch is grouped without an explicit live-verified multicast allowlist, or a compatible CC38 device waits for a command result
- a scene includes a controller-only entity that should never be toggled directly
- a paired RGBW/white device is not being expanded correctly
- a device registry entry points at the wrong live entity
- a generated automation or operational tool invokes `scene.turn_on`, queues stale scene work, cancels disjoint room intent, or omits a Central Scene source entity

Do not patch the generator to compensate for an entity that is simply offline or unavailable.
