# A field guide to the house

Use this guide to understand the house, find the right application, and decide where to look when something stops working.

## Everyday tasks

| I want to… | Start here |
| --- | --- |
| Find a Newark device's room or confirm its mapping | [Rooms and device locations](rooms.md), then the [Newark room catalog](wiki-reference:rooms) |
| Pair a cabin device (iHome, Geeni or Merkury) | [Lehigh device setup](../../docs/operations/lehigh-device-setup.md) |
| Change a Newark room’s lighting | [Dashboard and controls](dashboard.md), then [lighting](lighting.md) |
| Play music or change speaker groups | [Audio](audio.md) |
| Check temperature or heat-pump fans | [Climate and fans](integrations.md) |
| Print a label | [Printing](printing.md) |
| Request or watch something | [Media and storage](media/usenet.md) |
| Troubleshoot a name or connection | [Network](network.md) |
| Deploy, back up, or recover a component | [Maintenance](maintenance.md) |

## When something stops working

| Symptom | First check | Next guide |
| --- | --- | --- |
| Wiki name fails | Try [numeric access](http://192.168.1.66/) on the home network | [Network](network.md) |
| Newark dashboard fails | Open [Newark Home Assistant](#home-assistant-by-site) and check whether the whole app or one control fails | [Dashboard](dashboard.md) |
| A Newark light misses a scene | Check the [Newark device catalog and exclusions](wiki-reference:devices) before retrying | [Lighting](lighting.md) |
| Music plays in the wrong room | Inspect the selected room and group before another grouping request | [Audio](audio.md) |
| Download, import or copy stalls | Identify the stuck step and preserve its current state | [Media troubleshooting](media/usenet.md#troubleshooting) |
| A label may have printed | Check the physical printer before resubmitting | [Printing](printing.md) |

## Open the right application

### Home Assistant by site

- [{{ha.newark.name}} Home Assistant]({{ha.newark.url}}/) · [Dashboard and controls](dashboard.md)
- [{{ha.lehigh.name}} Home Assistant]({{ha.lehigh.url}}/) · [Pair a cabin device](../../docs/operations/lehigh-device-setup.md)

Use the trusted LAN at the site you manage. Open installed apps from the
sidebar. Ingress links include a session identifier, so keep them private.

### Shared services

- [Seerr](http://seerr.home.arpa/) — explicit movie and TV requests, using Plex sign-in.
- [Plex](http://plex.home.arpa/web/) — choose the appropriate NAS or Remote library.
- [NAS copies](https://catalog.home.rytim.com/) — selectively copy canonical media to local storage.

Catalog uses Authelia MFA and native OAuth; Plex and Seerr retain their native account flows. See [pages and logins](media/access.md) for the complete access directory.

## How the pieces connect

```text
Newark room controls / Grid Dashboard
    ├── Home Assistant → lighting, Z-Wave, ESPHome, Nest
    ├── Sonos API → Home Assistant Sonos integration → speakers
    ├── Printer service → label printer
    └── TinyURL service → utility links

Snapshot service → fixture daily print summaries / receipt checkbox analysis

Seerr → Radarr / Sonarr → SABnzbd → canonical Storage Box
                                      ├── Plex Remote playback
                                      └── selected NAS copies → Plex NAS playback

UniFi connects the devices. Local DNS names the wiki.
The QNAP serves this guide independently of Home Assistant Core.
```

## What this guide knows

[Generated reference tables](wiki-reference:inventory) describe repository configuration, including disabled services and excluded devices. The room, device, scene and control tables cover Newark. Dated runbooks explain what was observed. A successful build is not evidence that a device is currently online.

The wiki has no live controls, media listings, application credentials, or application API access. If a service fails, begin with the owning component’s read-only checks and preserve the failure evidence.
