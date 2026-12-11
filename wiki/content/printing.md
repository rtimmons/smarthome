# Printing labels

Use [the HTTPS printer](https://printer.home.rytim.com/) for browser access with Ryan’s Authelia MFA. Existing LAN QR links, HA print commands and ingress remain unchanged. Do not use print-triggering URLs as health checks.

The printer service renders and sends labels to the Brother QL-810W. Its reserved address is `192.168.1.192`, using raw printing on TCP port 9100. The printer belongs to the trusted network; the restricted print-client network is for request clients, not the printer itself.

## Daily use

Open **Printer Service** from Home Assistant’s sidebar and choose **PNG Upload** to preview, print, or inspect saved labels. From the repository, `just print-check <file.png>` performs a preflight without printing; `just print <file.png>` prints. Select the intended label dimensions before sending a job.

**PNG Upload** can also save a label without printing. In **Label review**, import a generated package to see four matching wrap and jar options. **Approve option** saves one design choice. Neither action prints a label.

Save any grind date edits before printing. The wrap and jar share that date. **Print wrap**, **Print jar** and **Print pair** each send a job in one click. The private printer guide below covers package imports, saved dates, approvals and archive recovery.

![Open the HTTPS printer or Home Assistant sidebar. Preview a PNG or select a saved review, then press Print. A pair validates both labels and sends the wrap before the jar. Check the physical printer after a partial or uncertain result.](wiki-diagram:print-pair)

If either label fails validation, the service sends neither. If the wrap
succeeds and the jar fails, the response lists the wrap as already sent. If the connection drops, either attempted label may have
reached the printer. Check physical output before sending the missing label.
The service never retries the pair automatically.

[Printer entrances and ingress](../../printer/README.md#home-assistant-ingress) · [Check the printer](#if-a-label-does-not-print)

Click the living-room **Made Today** Zigbee button once to print a **Made Today** label. Double-click to print a **Best By** label with the date two weeks from today.

## If a label does not print

Check power, loaded media, and printer reachability first. Distinguish an image-rendering error from a network or hardware error. Do not repeatedly resubmit an uncertain job: it may already be queued.

For the living-room **Made Today** button, check the **Button 3RSB22BZ 1 - Print Date Label** automation trace after the gesture. The button LED confirms a local press, while a fresh trace confirms Home Assistant received a single or double-click. The automation ignores other Zigbee events from the button. If only the double-click fails to produce a trace, check that the device's **Disable double click** switch is off. If neither gesture produces a trace, check the button's ZHA link before changing the printer settings.

The printer service listens on port 8099. The restricted VLAN is allowed to reach that service only; hosting the wiki must not broaden those rules.

## Configuration and recovery

The add-on manifest and printer service settings own its endpoint and runtime configuration. Rendering requires its documented fonts and graphics libraries, so validate with the repository’s container preflight rather than assuming a host-only render represents production.

Printer source is maintained in a separate private repository at `smarthome/printer`.
Restore both source checkouts before testing or deployment. The root `just` commands
still build and test the combined workspace. Existing fixed PNGs, ordinary upload
countdowns, and saved-label archives remain supported alongside reusable label pairs.

See the [printer guide](../../printer/README.md) and [QL-810W troubleshooting](../../printer/docs/ql810w-troubleshooting.md). Restore saved service configuration and the fixed address before changing application targets.

### If saved presets are unavailable

Check the [configured MongoDB host](../../printer/README.md#configuration)
and the database service before changing the printer address. With credentials
configured, Printer retries the specified host only. Anonymous connections
can also try the legacy add-on names. Keep connection strings out of reports.

## Daily summaries and receipt checkboxes

`snapshot-service` serves a fixture-based daily summary for print layouts and accepts receipt photos for checkbox analysis. Its `/snapshot` response is sample data, not current weather, calendar or camera information. See the [snapshot service guide](../../snapshot-service/README.md) for the implemented endpoints and limits.

[Generated service settings](wiki-reference:services) list ports, sidebar access and declared dependencies, including MongoDB.
