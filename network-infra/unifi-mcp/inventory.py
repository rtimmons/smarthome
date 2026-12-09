"""Validate the selected UniFi console and summarize inventory without client identifiers."""

from collections import Counter
from datetime import datetime, timezone
from ipaddress import ip_network
from pathlib import Path
import sys

sys.path.append(str(Path(__file__).resolve().parents[2] / "tools/sites"))
from config import load_registry

# The pinned tools page the legacy response locally and cap each page at 1,000.
PAGE_LIMIT = 1000


def check_target(site, configured_site, settings):
    if not site or site != configured_site:
        raise ValueError("Requested site does not match this UniFi registration")
    profile = load_registry()[site]
    target = profile["unifi"]
    if (settings.api_type != "local" or settings.local_host != target["host"]
            or settings.local_port != 443 or settings.default_site != target["site_id"]):
        raise ValueError("UniFi connector destination does not match the site registry")
    return profile


def verify_lan(networks, expected_lan):
    default_networks = [network for network in networks if network["name"] == "Default"]
    if len(default_networks) == 1:
        try:
            subnet = ip_network(default_networks[0]["ip_subnet"], strict=False)
        except ValueError:
            pass
        else:
            if subnet == ip_network(expected_lan):
                return
    raise ValueError("Controller Default LAN does not match the requested site")


def summarize(site, profile, networks, wlans, active, known, reservations):
    if any(len(rows) >= PAGE_LIMIT for rows in (networks, wlans, active, known)):
        raise ValueError("UniFi inventory hit the page limit. Use targeted, paginated reads.")

    network_names = {network["name"] for network in networks}
    ssids = {wlan["name"] for wlan in wlans}
    active_by_mac = {client["mac"].lower(): client for client in active}
    known_macs = {client["mac"].lower() for client in known}
    groups = Counter()
    for client in active_by_mac.values():
        wired = client.get("is_wired")
        access = {True: "wired", False: "wireless", None: "unknown"}[wired]
        network = client.get("network")
        ssid = client.get("essid")
        group = (
            network if network in network_names else None,
            client.get("vlan"),
            access,
            ssid if ssid in ssids else None,
        )
        groups[group] += 1

    return {
        "site": site,
        "controller_host": profile["unifi"]["host"],
        "controller_site_id": profile["unifi"]["site_id"],
        "verified_default_lan": profile["lan"],
        "observed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "networks": len(networks),
        "wlans": len(wlans),
        "dhcp_reservations": len(reservations),
        "active_clients": len(active_by_mac),
        "remembered_only_clients": len(known_macs - active_by_mac.keys()),
        "active_client_groups": [
            {"network": network, "vlan": vlan, "access": access, "ssid": ssid, "clients": count}
            for (network, vlan, access, ssid), count in groups.most_common()
        ],
    }
