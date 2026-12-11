# Home shortcuts

<a id="a-field-guide-to-the-house"></a><a id="open-the-right-application"></a>

## Home Assistant by site

**[{{ha.newark.name}} Home Assistant]({{ha.newark.url}}/)** · [Grid Dashboard](https://grid-dashboard.home.rytim.com/){.text-nowrap}

**[{{ha.lehigh.name}} Home Assistant]({{ha.lehigh.url}}/)** · [Pair a device](../../docs/operations/lehigh-device-setup.md){.text-nowrap}

Sign in to Home Assistant on the site's trusted LAN. Open apps from its sidebar.

## Shared services

Both trusted LANs have access. Grid Dashboard controls Newark.

- [Watch in Plex](http://plex.home.arpa/web/) or [request in Seerr](http://seerr.home.arpa/) with your Plex account.
- Grid Dashboard, [Printer](https://printer.home.rytim.com/) and [TinyURL](https://tinyurl.home.rytim.com/) use Ryan's Authelia MFA.
- [NAS copies](https://catalog.home.rytim.com/) use MFA and Catalog OAuth. [All sign-ins](media/access.md)

**Wiki recovery.** Save the [direct NAS link](http://192.168.1.66/) for trusted LAN
access if DNS, sign-in or Home Assistant fails.

## First checks {#when-something-stops-working}

- **A name fails.** Check your Wi-Fi network, then compare the [named wiki](https://wiki.home.rytim.com/) with direct NAS access. [Wiki access and recovery](network.md#find-this-guide).
- **A light misses a scene.** Check the [Newark device exclusions](wiki-reference:devices) and [scene targets](wiki-reference:scenes) before retrying. [Lighting troubleshooting](lighting.md#configuration-and-troubleshooting).
- **Grid Dashboard fails.** Compare the same control in [Newark Home Assistant](#home-assistant-by-site). [Isolate the affected service](dashboard.md#daily-use-and-troubleshooting).
- **Music plays in the wrong room.** Check the selected room and [speaker group](audio.md#daily-use).
- **A download or copy stalls.** [Find the stuck step](media/usenet.md#troubleshooting) before restarting anything.
- **A label may have printed.** Check the [physical printer](printing.md#if-a-label-does-not-print) before resubmitting.

## Guides by topic {#everyday-tasks}

- **Newark** · [Dashboard and controls](dashboard.md) · [Rooms](rooms.md) · [Lighting](lighting.md) · [Audio](audio.md) · [Climate and fans](integrations.md)
- **Lehigh** · [Cabin lights and outlets](../../docs/operations/sites.md#lehigh-configuration-and-recovery) · [Heating and cooling](../../docs/operations/sites.md#lehigh-hvac)
- **Shared services** · [Media and storage](media/usenet.md) · [Printing](printing.md) · [Utilities](utilities.md) · [Network](network.md)
- **Maintenance** · [Deploy a change](maintenance.md#work-from-the-repository) · [Backups and recovery](maintenance.md#choose-the-recovery-scope) · [Recover the wiki](maintenance.md#publish-and-recover-this-guide)

## How it works {#how-the-pieces-connect}

Each trusted LAN has its own gateway and [Home Assistant](#home-assistant-by-site)
with its own login. Newark runs the house automations and Grid Dashboard.
Lehigh runs the cabin devices and HVAC. Site Magic routes between the two
trusted LANs, so both can reach the shared services in Newark.

![Newark and Lehigh each have a local Home Assistant. Site Magic connects the trusted LANs. The HTTPS wiki goes through Newark Home Assistant's proxy to the static wiki on QNAP.](wiki-diagram:two-site-overview)

- **Newark Home Assistant** hosts the home web proxy, household sign-in, Grid Dashboard, Printer and TinyURL.
- **Newark QNAP** serves the private static wiki, Forgejo, Plex, Jellyfin, Catalog and file shares. DNS directs the HTTPS wiki name to the HA proxy for MFA. Use the [direct NAS wiki](http://192.168.1.66/) during a DNS or HA outage while the NAS is reachable.
- **Cloud media host** runs the Arr apps, SABnzbd and Seerr. Newark's proxy reaches them over the private cloud VPN.

[Trace DNS and sign-in](network.md#dns-design) ·
[Follow a dashboard request](dashboard.md#what-happens-when-you-press-a-control) ·
[Follow a media request](media/usenet.md#map)

## What this guide knows

[Generated references](wiki-reference:inventory) describe repository settings.
The [room catalog](wiki-reference:rooms), [lighting devices](wiki-reference:devices),
[scenes](wiki-reference:scenes) and [controls](wiki-reference:controls) cover Newark.
For the last verified checks, see the dated [site records](../../docs/operations/sites-validation.md).
This guide has no live controls or device status.
