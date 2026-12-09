"""Verify credential lookup, the pinned package and its tool list without a gateway."""

import asyncio
import importlib.metadata
import os
import socket
import sys


def block_network(event, args):
    if event in {"socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr", "socket.getnameinfo"}:
        raise RuntimeError("UniFi MCP check is local only")
    if event == "socket.connect" and args[0].family in {socket.AF_INET, socket.AF_INET6}:
        raise RuntimeError("UniFi MCP check is local only")


async def verify_protocol(server):
    from fastmcp import Client

    async with Client(server.upstream.mcp) as client:
        tools = await client.list_tools()
        names = {tool.name for tool in tools}
        policy = server.load_policy()
        if os.environ.get("SITE") == "lehigh" and (
            policy["write_tools"] or
            any(os.environ.get(name) != value for name, value in {
                "UNIFI_READ_ONLY": "true", "UNIFI_DRY_RUN": "true", "UNIFI_STDIO_ROLE": "viewer",
            }.items())
        ):
            raise ValueError("Lehigh must be read-only")
        if names != set(policy["read_tools"] + policy["write_tools"]):
            raise ValueError("Tool registry differs from repository policy")
        if await client.list_resources() or await client.list_resource_templates():
            raise ValueError("The connector must expose controller access through the tool policy")


def main():
    sys.addaudithook(block_network)
    try:
        version = importlib.metadata.version("unifi-mcp-server")
        if version != "0.6.1":
            print("UniFi MCP check failed: unexpected package version.", file=sys.stderr)
            return 1
        # Importing builds the selected server/tool registry, but does not run
        # its transport or call the gateway. Do not print settings or exceptions.
        import server
        server.configure()
        fixture_audit = os.environ.get("SMARTHOME_UNIFI_FIXTURE_AUDIT_PATH")
        if fixture_audit and (
            os.environ.get("UNIFI_AUDIT_LOG_PATH") != fixture_audit
            or os.environ.get("UNIFI_AUDIT_LOG_ENABLED") != "true"
            or os.environ.get("UNIFI_AUDIT_FAIL_CLOSED") != "true"
        ):
            raise ValueError("Unexpected fixture audit settings")
        asyncio.run(verify_protocol(server))
        if fixture_audit:
            from check_fixture import verify_fixture
            asyncio.run(verify_fixture(server))
    except Exception as error:
        print(
            f"UniFi MCP package or tool-list check failed ({type(error).__name__}).",
            file=sys.stderr,
        )
        return 1
    print("UniFi MCP credential lookup, package and tool list OK (0.6.1).")
    print("Desktop MCP initialization and live gateway reads still need verification.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
