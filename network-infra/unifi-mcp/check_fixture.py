"""Exercise the pinned MCP and its HTTP calls with no gateway or real credential."""

import json
import os
from unittest.mock import patch

from fastmcp import Client
from fastmcp.exceptions import ToolError
import httpx
from mcp import McpError
from src.api.pool import ClientPool

from inventory import check_target


async def require_refusal(client, tool, arguments, reason):
    try:
        await client.call_tool(tool, arguments)
    except ToolError as error:
        if reason in str(error):
            return
        raise ValueError("Fixture call failed for an unexpected reason") from None
    raise ValueError("Fixture call should have been refused")


async def verify_fixture(server):
    site = os.environ["SITE"]
    other_site = "lehigh" if site == "newark" else "newark"
    settings = server.upstream.settings
    profile = check_target(site, site, settings)
    key = f"synthetic-unifi-{site}-preflight-token"
    auth_path = "/proxy/network/integration/v1/sites"
    site_path = "/proxy/network/api/s/default/"
    network_path = site_path + "rest/networkconf"

    default_network = {
        "_id": "fixture-default",
        "name": "Default",
        "purpose": "corporate",
        "ip_subnet": f"{profile['gateway']}/{profile['lan'].split('/')[1]}",
    }
    change_target = {"_id": "fixture-lan", "name": "Fixture LAN", "purpose": "corporate"}
    active_client = {
        "mac": "02:00:00:00:00:01",
        "hostname": "fixture-active-host",
        "is_wired": False,
        "network": "Default",
        "essid": "Fixture WiFi",
    }
    replies = {
        auth_path: [{"internalReference": "default", "id": "00000000-0000-4000-8000-000000000001"}],
        network_path: [default_network, change_target],
        site_path + "rest/wlanconf": [{"name": "Fixture WiFi", "x_passphrase": "fixture-passphrase"}],
        site_path + "stat/sta": [active_client],
        site_path + "stat/alluser": [
            active_client,
            {"mac": "02:00:00:00:00:02", "hostname": "fixture-remembered-host"},
        ],
        site_path + "rest/user": [
            {"mac": active_client["mac"], "use_fixedip": True, "fixed_ip": "192.0.2.7"},
        ],
    }
    requests = []

    def respond(request):
        requests.append(request.url.path)
        if (request.method != "GET" or request.url.scheme != "https"
                or request.url.host != profile["unifi"]["host"] or request.url.port not in (None, 443)):
            raise ValueError("Fixture observed a write or a different destination")
        if request.headers.get("X-API-Key") != key:
            return httpx.Response(401)
        return httpx.Response(200, json={"data": replies[request.url.path]})

    with patch.object(server.upstream, "client_pool", ClientPool(transport=httpx.MockTransport(respond))):
        async with Client(server.upstream.mcp) as client:
            try:
                await client.read_resource("sites://default/networks")
            except McpError:
                if requests:
                    raise ValueError("A disabled resource reached the controller") from None
            else:
                raise ValueError("Upstream resources must be disabled")

            await require_refusal(client, "get_site_inventory", {"site": other_site}, "registration")
            if requests:
                raise ValueError("A request for the other site reached the controller")

            args = {"site": site}
            with patch.object(settings, "api_key", f"synthetic-unifi-{other_site}-preflight-token"):
                await require_refusal(client, "get_site_inventory", args, "authentication failed")
            if requests != [auth_path]:
                raise ValueError("Inventory continued after a credential rejection")
            requests.clear()

            with patch.dict(default_network, {"ip_subnet": "192.0.2.1/24"}):
                await require_refusal(client, "get_site_inventory", args, "Default LAN")
            if requests != [auth_path, network_path]:
                raise ValueError("Inventory continued after a controller identity mismatch")
            requests.clear()

            result = await client.call_tool("get_site_inventory", args)
            report = result.structured_content
            if (report["active_clients"], report["remembered_only_clients"], report["dhcp_reservations"]) != (1, 1, 1):
                raise ValueError("Inventory does not report the expected scope counts")
            if report["site"] != site or report["verified_default_lan"] != profile["lan"]:
                raise ValueError("Inventory omitted the site identity check")
            if report["active_client_groups"] != [
                {"network": "Default", "vlan": None, "access": "wireless", "ssid": "Fixture WiFi", "clients": 1},
            ] or any(secret in json.dumps(report) for secret in (key, "02:00:00", "fixture-active-host",
                                                                 "fixture-remembered-host", "fixture-passphrase",
                                                                 "192.0.2.7")):
                raise ValueError("Inventory grouping or privacy differs from the fixture")
            if not set(replies).difference({auth_path}) <= set(requests):
                raise ValueError("Inventory skipped a requested source")
            requests.clear()

            update = {
                "controller": "default", "site_id": "default", "network_id": change_target["_id"],
                "name": "Fixture LAN Revised", "confirm": False,
            }
            if site == "lehigh":
                await require_refusal(client, "update_network", update | {"dry_run": True}, "outside repository")
            else:
                await require_refusal(client, "update_network", update | {"dry_run": False}, "Explicit user approval")
                result = await client.call_tool("update_network", update | {"dry_run": True})
                preview = result.structured_content
                if (preview.get("dry_run") is not True
                        or preview["would_update"]["network_id"] != change_target["_id"]
                        or preview["would_update"]["name"] != update["name"]):
                    raise ValueError("Network rename preview differs from the fixture")
            if requests:
                raise ValueError("Change preview or rejected write reached the controller")
