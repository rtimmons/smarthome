"""Repository policy boundary around the pinned upstream stdio server."""

import os
from pathlib import Path
from typing import Literal

from fastmcp.exceptions import ToolError
from fastmcp.server.middleware import Middleware
from pydantic import ValidationError
from src import main as upstream
from src.api.pool import active_pool
from src.tools import clients, dhcp_reservations, networks, wifi
from src.utils import APIError, AuthenticationError, NetworkError

from inventory import PAGE_LIMIT, check_target, summarize, verify_lan
from policy import guard, load_policy

DIRECTORY = Path(__file__).resolve().parent


class PolicyMiddleware(Middleware):
    async def on_call_tool(self, context, call_next):
        args = guard(context.message.name, context.message.arguments, load_policy())
        return await call_next(context.copy(message=context.message.model_copy(update={"arguments": args})))

    async def on_list_tools(self, context, call_next):
        policy = load_policy()
        tools = await call_next(context)
        return [tool for tool in tools if tool.name in policy["read_tools"] + policy["write_tools"]]


async def get_site_inventory(site: Literal["newark", "lehigh"]) -> dict:
    """Verify the named site's Default LAN, then count clients, networks, WLANs and DHCP reservations."""
    settings = upstream.settings
    profile = check_target(site, os.environ.get("SITE"), settings)
    local_site = profile["unifi"]["site_id"]
    source = "networks"
    pool_token = active_pool.set(upstream.client_pool)
    try:
        vlans = await networks.list_vlans(local_site, settings, limit=PAGE_LIMIT)
        verify_lan(vlans, profile["lan"])
        source = "WLANs"
        wlans = await wifi.list_wlans(local_site, settings, limit=PAGE_LIMIT)
        source = "active clients"
        active = await clients.list_active_clients(local_site, settings, limit=PAGE_LIMIT)
        source = "remembered clients"
        # An empty search returns the pinned tool's active/remembered union.
        known = await clients.search_clients(local_site, "", settings, limit=PAGE_LIMIT)
        source = "DHCP reservations"
        reservations = await dhcp_reservations.list_dhcp_reservations(local_site, settings)
    except AuthenticationError:
        raise ToolError(f"UniFi {site}: authentication failed. Check the site's credential and route.") from None
    except NetworkError:
        raise ToolError(f"UniFi {site}: could not reach the registered controller.") from None
    except APIError as error:
        status = f" (HTTP {error.status_code})" if error.status_code else ""
        raise ToolError(f"UniFi {site}: could not read {source}{status}.") from None
    except ValidationError:
        raise ToolError(f"UniFi {site}: unexpected inventory data for {source}.") from None
    finally:
        active_pool.reset(pool_token)
    return summarize(site, profile, vlans, wlans, active, known, reservations)


def configure():
    load_policy()
    site = os.environ["SITE"]
    profile = check_target(site, site, upstream.settings)
    host = profile["unifi"]["host"]
    upstream.mcp.instructions = (
        f"This registration targets SITE={site} at {host}:443. "
        "Start live inventory with get_site_inventory and the explicit site name.\n\n"
        + (DIRECTORY / "POLICY.md").read_text()
    )
    upstream.mcp.tool(get_site_inventory)
    # Upstream resources can read the controller without the repository tool allowlist.
    upstream.mcp.disable(components={"resource", "template"})
    upstream.mcp.add_middleware(PolicyMiddleware())


if __name__ == "__main__":
    configure()
    upstream.main()
