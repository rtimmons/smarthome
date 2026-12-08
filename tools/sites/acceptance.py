"""Read-only IPv4 acceptance probes for the registered sites from a Mac client."""

import argparse
from dataclasses import dataclass
import ipaddress
import json
import re
import socket
import subprocess
import sys

from config import DEFAULT_HA_HTTP_PORT, ROOT, load_registry


TIMEOUT = 3
PUBLIC_HOST = "example.com"
ABSENT_HOME_NAME = "unknown-wiki-check.home.arpa"
STAGES = ("controls", "baseline", "shared")


class ProbeError(ValueError):
    pass


def command(*args):
    try:
        # Do not inherit credentials, proxy variables, or macOS dig's per-user defaults.
        return subprocess.run(args, capture_output=True, text=True, timeout=TIMEOUT + 1, env={"LC_ALL": "C"})
    except subprocess.TimeoutExpired:
        raise ProbeError("timeout") from None
    except OSError:
        raise ProbeError("command_unavailable") from None


def route(destination):
    result = command("/sbin/route", "-n", "get", destination)
    if result.returncode:
        raise ProbeError("route_unavailable")
    return dict(re.findall(r"^\s*(gateway|interface|flags):\s+(\S+)", result.stdout, re.MULTILINE))


@dataclass
class Client:
    interface: str
    address: str
    gateway: str
    network: ipaddress.IPv4Network

    @classmethod
    def verify(cls, profile):
        if sys.platform != "darwin":
            raise ProbeError("unsupported_platform")
        network = ipaddress.IPv4Network(profile["lan"])
        gateway = profile["gateway"]
        default = route("default")
        if default.get("gateway") != gateway or not default.get("interface"):
            raise ProbeError("wrong_default_gateway")
        interface = default["interface"]
        result = command("/sbin/ifconfig", interface)
        if result.returncode:
            raise ProbeError("interface_unavailable")
        addresses = {
            address for address in re.findall(r"^\s+inet (\d+\.\d+\.\d+\.\d+)\s", result.stdout, re.MULTILINE)
            if ipaddress.IPv4Address(address) in network
            and ipaddress.IPv4Address(address) not in {network.network_address, network.broadcast_address}
            and address != gateway
        }
        if len(addresses) != 1:
            raise ProbeError("missing_or_ambiguous_lan_address")
        return cls(interface, addresses.pop(), gateway, network)

    def verify_route(self, address):
        selected = route(address)
        if selected.get("interface") != self.interface:
            raise ProbeError("unexpected_destination_route")
        if ipaddress.IPv4Address(address) in self.network:
            if "GATEWAY" in selected.get("flags", "").strip("<>").split(","):
                raise ProbeError("unexpected_destination_route")
        elif selected.get("gateway") != self.gateway:
            raise ProbeError("unexpected_destination_route")

    def dhcp_dns(self):
        result = command("/usr/sbin/ipconfig", "getpacket", self.interface)
        if result.returncode or not result.stdout:
            return "lease_unavailable"
        address = re.search(r"^yiaddr\s*=\s*(\S+)", result.stdout, re.MULTILINE)
        if not address or address[1] != self.address:
            return "address_not_confirmed"
        resolvers = re.search(r"^domain_name_server \(ip_mult\):\s*\{([^}]+)\}", result.stdout, re.MULTILINE)
        if resolvers and re.split(r"[,\s]+", resolvers[1].strip()) == [self.gateway]:
            return "gateway_advertised"
        return "different_or_missing_resolver"


# Use the operating system lookup in a subprocess so a stuck resolver stays bounded.
SYSTEM_LOOKUP = """
import socket
import sys
try:
    answers = socket.getaddrinfo(sys.argv[1], None, type=socket.SOCK_STREAM)
except socket.gaierror as exc:
    raise SystemExit(3 if exc.errno in (socket.EAI_NONAME, socket.EAI_NODATA) else 4)
print(*sorted({record[4][0] for record in answers}))
"""


def system_lookup(name):
    result = command(sys.executable, "-I", "-c", SYSTEM_LOOKUP, name)
    if result.returncode == 3:
        return set()
    if result.returncode:
        raise ProbeError("lookup_error")
    return {ipaddress.ip_address(answer) for answer in result.stdout.split()}


@dataclass
class DNSReply:
    rcode: str
    addresses: set[ipaddress.IPv4Address]


def parse_dns(output, name):
    status = re.search(r"^;; ->>HEADER<<-.*\bstatus: ([A-Z0-9]+),", output, re.MULTILINE)
    flags = re.search(r"^;; flags: ([^;]+);", output, re.MULTILINE)
    if status is None or flags is None or "qr" not in flags[1].split():
        raise ProbeError("missing_dns_reply")
    if "tc" in flags[1].split():
        raise ProbeError("truncated_dns_reply")
    addresses = set()
    for line in output.splitlines():
        if not line.strip() or line.startswith(";"):
            continue
        fields = line.split()
        if len(fields) != 5 or fields[0].rstrip(".").lower() != name or fields[2:4] != ["IN", "A"]:
            raise ProbeError("unexpected_dns_answer")
        try:
            addresses.add(ipaddress.IPv4Address(fields[4]))
        except ValueError:
            raise ProbeError("unexpected_dns_answer") from None
    return DNSReply(status[1], addresses)


def gateway_lookup(client, resolver, name, transport):
    client.verify_route(resolver)
    result = command(
        "/usr/bin/dig", "-4", "-b", client.address, "@" + resolver, name + ".", "A",
        "+tcp" if transport == "tcp" else "+notcp", "+ignore", "+time=2", "+tries=1",
        "+noall", "+comments", "+answer",
    )
    if result.returncode:
        raise ProbeError("no_dns_reply")
    return parse_dns(result.stdout, name)


def check_addresses(addresses, expected):
    if expected == "public":
        return (all(ip.is_global and not ip.is_multicast for ip in addresses)
                and any(ip.version == 4 for ip in addresses))
    if expected == "absent":
        return not addresses
    return addresses == {ipaddress.IPv4Address(expected)}


def tcp_connect(client, address, port):
    client.verify_route(address)
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as stream:
            stream.settimeout(TIMEOUT)
            stream.bind((client.address, 0))
            stream.connect((address, port))
    except TimeoutError:
        raise ProbeError("timeout") from None
    except ConnectionRefusedError:
        raise ProbeError("connection_refused") from None
    except OSError:
        raise ProbeError("connection_error") from None


def http_request(client, name, address, port, scheme):
    # Disable local curl config, proxies and redirects. The name still supplies HTTP Host and TLS SNI.
    client.verify_route(address)
    result = command(
        "/usr/bin/curl", "-q", "--silent", "--ipv4", "--noproxy", "*",
        "--interface", client.address, "--resolve", f"{name}:{port}:{address}",
        "--connect-timeout", str(TIMEOUT), "--max-time", str(TIMEOUT),
        "--output", "/dev/null", "--write-out", "%{http_code} %{time_appconnect}",
        f"{scheme}://{name}:{port}/",
    )
    match = re.fullmatch(r"(\d{3}) (\d+\.\d+)", result.stdout)
    if not match:
        raise ProbeError("http_probe_error")
    code, handshake = int(match[1]), float(match[2])
    error = {0: None, 7: "connection_error", 28: "timeout", 35: "tls_error",
             60: "certificate_error"}.get(result.returncode, "http_probe_error")
    return code, handshake > 0, error


class Report:
    def __init__(self, source, stage):
        self.source = source
        self.stage = stage
        self.checks = []

    def add(self, check, target, result, passed=None, **details):
        status = "observed" if passed is None else "pass" if passed else "fail"
        self.checks.append(dict(check=check, target=target, status=status, result=result, **details))

    def as_dict(self):
        return dict(schema=1, source=self.source, stage=self.stage, checks=self.checks,
                    ok=all(check["status"] != "fail" for check in self.checks),
                    destination_observation="not_collected")


def dns_checks(report, client, name, expected, *, resolver=None, strict=True):
    def passed(ok):
        return ok if strict else None

    system_addresses = set()
    if resolver is None:
        try:
            system_addresses = system_lookup(name)
        except ProbeError as error:
            report.add("system_dns", name, str(error), passed(False))
        else:
            matches = check_addresses(system_addresses, expected)
            result = "name_unavailable" if not system_addresses else "resolved" if matches else "unexpected_addresses"
            report.add("system_dns", name, result, passed(matches))

    for transport in ("udp", "tcp"):
        scope = "source_gateway" if resolver is None else "opposite_gateway"
        try:
            reply = gateway_lookup(client, resolver or client.gateway, name, transport)
            matches = (reply.rcode == ("NXDOMAIN" if expected == "absent" else "NOERROR")
                       and check_addresses(reply.addresses, expected))
            result = "expected" if matches else "unexpected_answer"
            report.add(f"dns_{transport}", name, result, passed(matches), resolver=scope, rcode=reply.rcode)
        except ProbeError as error:
            report.add(f"dns_{transport}", name, str(error), passed(False), resolver=scope)
    return system_addresses


def service_checks(report, client, name, address, port, scheme, expected, *, strict=True):
    def passed(ok):
        return ok if strict else None

    try:
        tcp_connect(client, address, port)
    except ProbeError as error:
        report.add("tcp", name, str(error), passed(False), port=port)
        return
    report.add("tcp", name, "connected", passed(True), port=port)

    try:
        code, verified, error = http_request(client, name, address, port, scheme)
    except ProbeError as exc:
        code, verified, error = 0, False, str(exc)
    if scheme == "https":
        report.add("tls", name, "verified" if verified else error or "handshake_unverified", passed(verified), port=port)
    report.add("http", name, error or "response", passed(error is None and code in expected),
               port=port, http_status=code or None)


def run(source, stage, registry):
    report = Report(source, stage)
    local = registry[source]
    other = registry["lehigh" if source == "newark" else "newark"]
    try:
        client = Client.verify(local)
        client.verify_route(client.gateway)
    except ProbeError as error:
        report.add("source", source, str(error), False)
        return report.as_dict()
    report.add("source", source, "lan_and_gateway_verified", True)
    try:
        dhcp = client.dhcp_dns()
    except ProbeError as error:
        dhcp = str(error)
    report.add("dhcp_dns", source, dhcp)

    addresses = dns_checks(report, client, PUBLIC_HOST, "public")
    if check_addresses(addresses, "public"):
        public_ipv4 = min(ip for ip in addresses if ip.version == 4)
        service_checks(report, client, PUBLIC_HOST, str(public_ipv4), 443, "https", {200})

    for profile in ([local] if stage == "controls" else [local, other]):
        ha = profile["home_assistant"]
        strict = profile == local or stage == "shared"
        if not ha["commissioned"]:
            report.add("ha_endpoint", profile["name"], "uncommissioned", False if strict else None)
            continue
        name, address = ha["hostname"], ha["address"]
        dns_checks(report, client, name, address, strict=strict)
        service_checks(report, client, name, address, ha.get("http_port", DEFAULT_HA_HTTP_PORT),
                       "http", {200}, strict=strict)
        if not strict:
            dns_checks(report, client, name, address, resolver=profile["gateway"], strict=False)

    if stage != "controls":
        records = json.loads((ROOT / "network-infra/dns/policy.json").read_text())["records"]
        strict = source == "newark" or stage == "shared"
        dns_checks(report, client, ABSENT_HOME_NAME, "absent", strict=strict)
        for name, scheme, statuses in [
            ("wiki.home.arpa", "http", {200}),
            ("wiki.home.rytim.com", "https", {302, 303, 307}),
        ]:
            dns_checks(report, client, name, records[name], strict=strict)
            service_checks(report, client, name, records[name], 443 if scheme == "https" else 80,
                           scheme, statuses, strict=strict)
    return report.as_dict()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", choices=("newark", "lehigh"))
    parser.add_argument("stage", choices=STAGES, default="baseline", nargs="?")
    args = parser.parse_args()
    report = run(args.source, args.stage, load_registry())
    print(json.dumps(report, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
