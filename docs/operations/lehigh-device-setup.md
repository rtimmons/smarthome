# Pair a cabin device at Lehigh

Use this guide to set up one new compatible iHome, Geeni or Merkury light or
plug, then control it from [Lehigh Home Assistant](http://homeassistant.cabindomain/)
over the cabin network. The walkthrough uses the Smart Life app and the
installed Tuya Local integration. You can complete it in those two interfaces.

## Choose the app for your model

Read the model or SKU from the device label or packaging. Pairing instructions
can differ across hardware and firmware versions sold under the same brand.

| What the label and instructions show | Use this path |
| --- | --- |
| The model supports Smart Life, or the same model and firmware have already worked at the cabin | Enroll it in the existing cabin Smart Life home and follow the walkthrough below. Tuya Local must also find a profile that matches the controls you need. |
| The model calls for Geeni, or the device already works in Geeni and needs recovery | Follow the manufacturer's Geeni setup or recover the previous pairing. iHome lists Geeni and 2.4 GHz Wi-Fi for the IH-OW103-101 outdoor plug. Confirm Smart Life support separately before moving an existing device. [iHome IH-OW103-101](https://support.ihomeaudio.com/IH-OW103-101/) · [Geeni slow-blink setup](https://support.mygeeni.com/hc/en-us/articles/360002599454-How-to-set-up-Geeni-Smart-Wi-Fi-Plug-Manual-Mode-Slow-Blinking) |
| The model calls for the separate Merkury Smart app or the older iHome Control app, or compatibility is uncertain | Follow the supported app instructions for the exact model. Defer Tuya Local setup until Smart Life enrollment and a matching local profile are confirmed. [Merkury Smart device compatibility](https://support.merkurysmart.com/hc/en-us/articles/15553322234779-Can-I-use-my-current-Geeni-app-with-the-latest-Merkury-Smart-devices) · [iHome Control](https://support.ihomeaudio.com/apps/ihome_control/) |

FlowDec6 was the cabin pilot's nickname. Merkury BW904 was the label Smart
Life detected during the kitchen setup. Use the printed label when establishing
a retail SKU.

## Pair and test one device

1. **Get ready at the cabin.** Join the approved cabin 2.4 GHz Wi-Fi with your
   phone. Use a second screen on the cabin LAN for Home Assistant so you can
   scan its QR code from the phone. Keep Internet access available for setup.
   Use the existing cabin Smart Life home and your Lehigh Home Assistant
   administrator sign-in. Look up the Wi-Fi and account credentials privately
   in your household password manager or ask the cabin owner directly.
2. **Use one isolated test load.** Plug in the new device with a small lamp
   you can see, or put the bulb in an independently switched test fixture.
   Check the physical controls and note the starting state. Keep any feed for
   refrigeration, speakers or smart bulbs powered. For an already installed
   device or any fixture on a shared wall switch, follow
   [existing-device recovery](#recover-an-existing-device) before any reset.
3. **Put the new device in pairing mode.** Use the instructions for the SKU
   and verify the indicator pattern they describe. In Smart Life, choose
   the cabin home and tap **+ → Add Device**. Use the discovered device if
   it appears and you can match it to the unit you are holding. Otherwise
   add the correct Wi-Fi socket or light category manually, enter the cabin
   Wi-Fi password in the app, and select **Blink Quickly** (EZ mode) if the
   indicator blinks rapidly. If EZ times out and the model supports AP mode,
   follow the model instructions to get the slow blink. Choose **Blink
   Slowly** (AP mode), join the device hotspot shown by the app, and return
   to Smart Life to finish. A temporary no-Internet message while connected
   to that hotspot is expected. Rejoin cabin Wi-Fi afterward.
   [Smart Life pairing modes](https://support.tuya.com/en/help/_detail/K9hut3a940hfl) ·
   [Tuya AP and EZ modes](https://support.tuya.com/en/help/_detail/K9hut3pgw8va5) ·
   [Cabin slow-blink pairing result](sites-validation.md#lehigh-legacy-outlet-reconnect-test)
4. **Identify it in Smart Life.** Give the new card a recognizable name and
   assign its cabin room. Switch the test load off and on from that card,
   watch the physical change, and restore its starting state. If the card is
   offline or the wrong load responds, resolve it here before opening Home
   Assistant.
5. **Start Tuya Local setup.** In [Lehigh Home Assistant](http://homeassistant.cabindomain/),
   open **Settings → Devices & services → Add integration**, search for
   **Tuya Local**, and choose its Smart Life cloud-assisted setup. If the
   session is for a different account or the list is stale, choose the
   fresh-login option. On the phone in Smart Life, open **Me → Settings →
   Account and Security → User Code**. Enter that case-sensitive code in
   Home Assistant. Open the in-app scanner from **+** or **Add Device**,
   scan the authorization QR code on the second screen, approve in the app,
   then continue in Home Assistant. A recent sign-in may go directly to the
   device list. [Tuya Local setup for the installed release](https://github.com/make-all/tuya-local/blob/2026.11.1/README.md#configuration) ·
   [Tuya Local setup fields](https://github.com/make-all/tuya-local/blob/2026.11.1/custom_components/tuya_local/translations/en.json) ·
   [Smart Life scanner location](https://www.home-assistant.io/integrations/tuya/#scanning-the-qr-code)
6. **Connect over the cabin LAN.** Pick the device you just named. Choose
   **None** for the gateway on a direct Wi-Fi device. If the device uses a
   gateway, pick the one it is actually paired to. Close Smart Life and
   Geeni fully on phones using the cabin network before starting local
   discovery. If discovery times out, find the current DHCP address for
   the same device in the Lehigh gateway's client list and enter it in the
   host field. Match the client's hardware address or the isolated test
   unit's connection and disconnection. For a gateway-connected device,
   verify the gateway's address. Tuya Local fills in the local connection
   credentials from the app authorization. Leave protocol on auto when it
   is unknown. Choose the suggested profile only if it matches the actual
   device type and expected outlets or light functions. If no profile
   matches, stop and keep the verified app control.
7. **Name and verify the local controls.** Open the new device under
   **Settings → Devices & services → Tuya Local**, assign its actual area,
   and set a recognizable device name. On each entity's settings page,
   use a clear display name and a stable entity ID, such as
   `switch.cabin_test_socket_1` for a two-outlet test plug. Label each
   outlet by its physical socket or load. Check the entity's integration
   is **Tuya Local**. If the cloud **Tuya** integration also created an
   entity for this same device and channel, use the
   [duplicate recovery steps](#troubleshooting) before exposing the local
   control elsewhere.
8. **Prove it still works after power returns.** With the vendor apps closed,
   switch the device on and off in Home Assistant and check both the real
   load and the reported HA state. For a multi-outlet device, move the test
   lamp between sockets once each is off and verify that operating the
   other socket leaves the lamp unchanged. For a dimmable or color light,
   verify the supported brightness, white temperature and color changes
   at the fixture. Disconnect and reconnect power to the isolated device
   once without entering pairing mode. Wait for it to rejoin the network,
   repeat a control and state check, and restore the starting power,
   brightness and color settings.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Smart Life cannot find or finish pairing the device | Check the exact model, correct app, indicator pattern, 2.4 GHz Wi-Fi, password and Internet access. Use the matching manual category and supported EZ or AP path. If the app asks for Bluetooth, local network or location permission for the pairing, check the phone's settings. Confirm the physical load from the app before retrying Home Assistant. |
| Device is missing from the Tuya Local list | Verify that it responds in the existing cabin Smart Life home under the authorized account. Check for an existing Tuya Local entry since already-added devices are omitted. If the account/list is stale, restart the setup with fresh login and scan the new QR code. |
| Tuya Local times out or shows unavailable | Close Smart Life and Geeni fully, verify power and the current DHCP address against the same unit, then retry. For an existing entry with a changed LAN address, use its Tuya Local **Configure** options and verify the entry comes back before changing a pairing. Check LAN reachability for the device or actual gateway. [Cabin reconnect test](sites-validation.md#lehigh-legacy-outlet-reconnect-test) |
| It stopped working after a reset or re-pairing | Pairing changes the local key. Confirm the current app binding, privately save the existing HA names, IDs and references, and follow [existing-device recovery](#recover-an-existing-device). Use a fresh cloud-assisted setup to replace the affected entry with one that has the current key. |
| Wrong socket switches, or the suggested profile lacks a needed feature | Stop testing controls and restore the load using its verified physical or app control. For a newly added device, remove only its Tuya Local entry and retry once you have identified a matching profile. If no profile matches, leave it under supported app control. [Tuya Local profile selection](https://github.com/make-all/tuya-local/blob/2026.11.1/README.md#stage-two) |
| The same light or socket appears twice | In **Settings → Devices & services → Entities**, match the device and channel and check the Integration column. Keep the working **Tuya Local** entity. Check existing references before changing either entity. If the cloud entry holds the ID you need, give that matching cloud entity an unused ID with a `_cloud` suffix. Disable that entity only, give the local entity the intended stable ID and recheck each reference. |

For a failed first install, restore the test load and remove only the new HA
entry if it was created. Keep the vendor-app pairing if it provides working
control. To return the device to its unclaimed state, remove its new Smart Life
card, then follow the model's reset instructions with the device still isolated.
Record the model, observed indicator pattern and stage that failed. Keep Wi-Fi
passwords, user codes, local keys, QR codes and device identifiers out of
screenshots, shared diagnostics and the wiki.

## Recover an existing device

For an existing device, note the previous app and home, settings, HA entity IDs
and every group, automation or bridge that uses them before any reset. Confirm
you can sign in to the previous app and recover the binding. Use the cabin
[protected backup procedure](sites.md#lehigh-configuration-and-recovery)
before a migration wave. Shared-switch resets and work on Kitchen Foo or other
protected feeds follow the private migration crosswalk listed in the
[cabin commissioning handoff](sites.md#cabin-commissioning-handoff)
(`smarthome-90w`). Legacy provider removal follows household acceptance
(`smarthome-03r`).

If a re-pair fails, restore the unit in its previous app and home using the
model's recovery steps. Restore its names and settings and verify the physical
control there. If it previously used Tuya Local and needs a new key, back up the
existing entry and its references, then replace only that device's entry with a
fresh cloud-assisted setup against its supported binding. Restore its original
IDs and recheck any groups, automations and bridge accessories that used them.
An HA backup preserves HA configuration. The device's app binding and local
key must correspond to its current pairing.

## Add optional Apple Home or Assist control

After the device works locally, request an explicit addition to the
[Lehigh package's HomeKit allowlist](../../sites/lehigh/home-assistant/packages/smarthome.yaml).
Use the [guarded Lehigh deployment procedure](sites.md#deploy-the-lehigh-package)
to preview, back up, validate and deploy. Keep the existing paired **Lehigh
Cabin Bridge** and stable entity IDs. The kitchen fixtures and four lamp
outlets reach Apple Home together through Kitchen Lights. Review the exact
members of Kitchen Lights and Inside Lights in the
[Lehigh runbook](sites.md#lehigh-configuration-and-recovery). Keep protected
feeds, the strip master and cloud duplicates out of lighting groups. In the
Lehigh Apple Home, check
the new accessory's room and display name, make sure it appears once, and
confirm that toggling it changes the intended physical load. Verify existing
accessories and restore the load's starting state. Review voice exposure
separately through [Lehigh Assist](sites.md#lehigh-assist).
[HomeKit accessory identity](https://www.home-assistant.io/integrations/homekit/#accessory-id)

## What worked without Internet

Smart Life enrollment and the Tuya Local QR login use the Internet. Normal
Tuya Local commands go from Home Assistant to the device over the cabin LAN.
On December 7, 2026, the FlowDec6 pilot's two sockets responded in Home
Assistant and Apple Home with Internet denied to the plug, HA and the test
iPhone. Siri worked online and failed to resolve the names during that offline
test. The pilot is temporarily out of use. The December 7 kitchen wave
enrolled 13 of 14 lamps on the first Smart Life pass, recovered the last via
manual rapid-blink setup, and verified all 14 through Tuya Local. The owner
accepted a follow-up device-only egress test limited to Kitchen Overhead 1.
[FlowDec6 test record](sites-validation.md#flowdec6-local-control-and-first-package-deployment) ·
[Kitchen light setup record](sites-validation.md#lehigh-kitchen-light-pairing) ·
[WAN test results and limits](sites-validation.md#lehigh-device-only-wan-test)
