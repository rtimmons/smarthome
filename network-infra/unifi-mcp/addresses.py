"""Look up recorded IPv4 assignments and compare saved UniFi reservations offline."""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timezone
from ipaddress import IPv4Address, IPv4Network
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.append(str(ROOT / "tools/sites"))
from config import context

PLAN = Path(__file__).with_name("address-plan.json")
DNS_POLICY = ROOT / "network-infra/dns/policy.json"
OBSERVATION_SOURCES = {"unifi-mcp": "UniFi MCP", "unifi-console": "UniFi console"}


@dataclass(frozen=True)
class Network:
    name: str
    cidr: IPv4Network
    gateway: IPv4Address
    vlan: int | None
    start: IPv4Address
    stop: IPv4Address
    source: str

    def usable(self, address):
        return self.cidr.network_address < address < self.cidr.broadcast_address

    def pool_position(self, address):
        return "inside dynamic pool" if self.start <= address <= self.stop else "outside dynamic pool"

    def describe(self):
        vlan = "untagged" if self.vlan is None else f"VLAN {self.vlan}"
        return (f"{self.name} {self.cidr} ({vlan}), gateway {self.gateway}, DHCP pool {self.start} – {self.stop}\n"
                f"  {self.source}")


def dated(source, observed_on, today):
    day = date.fromisoformat(observed_on)
    if day > today or day.isoformat() != observed_on:
        raise ValueError("Invalid observation date")
    return f"{source} ({day}, {(today - day).days} days old)"


class AddressPlan:
    def __init__(self, ctx, today):
        plan = json.loads(PLAN.read_text())
        self.ctx = ctx
        self.site = plan["sites"][ctx["site"]]
        self.sources = {key: dated(*record, today) for key, record in plan["sources"].items()}
        self.networks = []
        self.assignments = {}
        derived = {"ha_address": (ctx["ha_address"], "sites/registry.json")}
        if ctx["site"] == "newark":
            wiki = json.loads(DNS_POLICY.read_text())["records"]["wiki.home.arpa"]
            derived["wiki_address"] = (wiki, "network-infra/dns/policy.json")
        for row in self.site["networks"]:
            start, stop = map(IPv4Address, row["pool"])
            network = Network(row["name"], IPv4Network(row.get("cidr", ctx["lan"])),
                              IPv4Address(row.get("gateway", ctx["gateway"])), row.get("vlan"),
                              start, stop, self.sources[row["source"]])
            if (not all(network.usable(ip) for ip in (network.gateway, start, stop)) or start > stop
                    or start <= network.gateway <= stop
                    or any(network.cidr.overlaps(other.cidr) for other in self.networks)):
                raise ValueError("Invalid or overlapping network in address plan")
            self.networks.append(network)
        used = {network.gateway for network in self.networks}
        for row in self.site["assignments"]:
            address, source = derived[row["address_from"]] if "address_from" in row else (row["address"], None)
            address = IPv4Address(address)
            network = self.network_at(address)
            if address in used or row["role"] in self.assignments or network is None or not network.usable(address):
                raise ValueError("Duplicate or invalid address or role in address plan")
            self.assignments[row["role"]] = dict(row, address=address, address_source=source)
            used.add(address)

    def network_at(self, ip):
        return next((network for network in self.networks if ip in network.cidr), None)

    def heading(self):
        ctx = self.ctx
        return (f"{ctx['site']} — {self.site['console']}, {ctx['unifi_host']}:443, "
                f"local site {ctx['unifi_site_id']} (sites/registry.json)")

    def assignment_text(self, role, row, network):
        address = row["address"]
        method = "DHCP reservation" if row.get("reserved") else "recorded endpoint, assignment method unknown"
        origin = f"; address from {row['address_source']}" if row["address_source"] else ""
        summary = (f"{address}  {row['name']} ({role}), {method}, {network.pool_position(address)}\n"
                   f"  {self.sources[row['source']]}{origin}")
        if "reservation_absent_source" in row:
            summary += f"\n  Reservation absent in {self.sources[row['reservation_absent_source']]}"
        return summary

    def show(self):
        for network in self.networks:
            print(f"\n{network.describe()}")
            rows = sorted(self.assignments.items(), key=lambda item: item[1]["address"])
            for role, row in rows:
                if row["address"] in network.cidr:
                    print(self.assignment_text(role, row, network))
        print("\nGateway replacement cabling")
        for link in self.site["uplinks"]:
            status = f"verified [{self.sources[link['source']]}]" if "source" in link else "unknown"
            print(f"{link['link']} — {link['detail']} ({status})")

    def lookup(self, address):
        network = self.network_at(address)
        if network is None:
            print(f"{address} is outside the recorded networks for {self.ctx['site']}")
            return 2
        print(network.describe())
        if address == network.gateway:
            print(f"{address}  UniFi gateway interface")
            return 0
        if not network.usable(address):
            print(f"{address} is the network or broadcast address")
            return 2
        for role, row in self.assignments.items():
            if row["address"] == address:
                print(self.assignment_text(role, row, network))
                return 0
        print(f"{address} has no recorded infrastructure owner ({network.pool_position(address)}). Verify before allocation.")
        return 2


def read_observation(path, plan, today):
    try:
        data = json.loads(path.read_text())
    except FileNotFoundError:
        raise ValueError("Saved reservation observation missing. See the network runbook.") from None
    except (OSError, UnicodeError, ValueError):
        raise ValueError("Saved reservation observation could not be read.") from None
    if not isinstance(data, dict) or data.get("schema") != 1:
        raise ValueError("Unsupported reservation observation schema")
    ctx = plan.ctx
    controller = (data.get("site"), data.get("controller_host"), data.get("controller_site_id"), data.get("default_lan"))
    if controller != (ctx["site"], ctx["unifi_host"], ctx["unifi_site_id"], ctx["lan"]):
        raise ValueError("Observation does not match the selected site, controller and Default LAN")
    try:
        source = dated(OBSERVATION_SOURCES[data["source"]], data["observed_on"], today)
        complete = data["complete"]
        if type(complete) is not bool or not isinstance(data["reservations"], list):
            raise ValueError
        reservations = []
        for row in data["reservations"]:
            role = row["role"]
            if (role is not None and role not in plan.assignments) or not isinstance(row["address"], str):
                raise ValueError
            reservations.append((role, IPv4Address(row["address"])))
    except (KeyError, TypeError, ValueError):
        raise ValueError("Invalid saved observation date, source, coverage, role or IPv4 address.") from None
    return source, complete, reservations


def check(plan, source, complete, reservations):
    print(f"Saved observation from {source} ({'complete' if complete else 'partial'} reservation read)")
    addresses = Counter(address for _, address in reservations)
    roles = Counter(role for role, _ in reservations if role is not None)
    conflict = False
    for address, count in sorted(addresses.items()):
        network = plan.network_at(address)
        if network is None or not network.usable(address) or address == network.gateway:
            print(f"CONFLICT: {address} is not a usable reservation address [{source}]")
            conflict = True
        if count > 1:
            print(f"CONFLICT: duplicate fixed address {address}, {count} reservations [{source}]")
            conflict = True
    observed = {role: address for role, address in reservations if role is not None}
    for role, row in plan.assignments.items():
        baseline = f"observation {source}; baseline {plan.sources[row['source']]}"
        expected = row["address"]
        address = observed.get(role)
        if roles[role] > 1:
            print(f"CONFLICT: multiple reservations map to {role} [{baseline}]")
        elif address == expected:
            network = plan.network_at(address)
            print(f"MATCH: {role} {address}, {network.pool_position(address)} [{baseline}; pool {network.source}]")
            continue
        elif address is not None:
            print(f"MISMATCH: {role} expected {expected}, observed {address} [{baseline}]")
        elif row.get("reserved") and (complete or addresses[expected]):
            print(f"MISMATCH: {role} reservation at {expected} has no matching owner [{baseline}]")
        else:
            if row.get("reserved"):
                print(f"UNKNOWN: {role} reservation at {expected} was outside the observed coverage [{baseline}]")
            continue
        conflict = True
    if not reservations:
        print("No fixed-IP reservations in the saved observation.")
    return 1 if conflict else (0 if complete else 2)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", choices=("newark", "lehigh"))
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("show", help="show networks, assignments and recovery cabling")
    address = commands.add_parser("lookup", help="look up an IPv4 address at the selected site")
    address.add_argument("address", type=IPv4Address)
    compare = commands.add_parser("check", help="compare saved private reservation observations")
    compare.add_argument("--observations", type=Path, help="use this file instead of the site's private default")
    args = parser.parse_args(argv)
    today = datetime.now(timezone.utc).date()
    try:
        plan = AddressPlan(context(args.site), today)
        print(plan.heading())
        if args.command == "lookup":
            return plan.lookup(args.address)
        if args.command == "check":
            path = args.observations or Path(plan.ctx["inventory_root"]) / "address-observations.json"
            return check(plan, *read_observation(path, plan, today))
        plan.show()
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
