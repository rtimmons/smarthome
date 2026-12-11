"""Site selection and non-secret controller context. Never auto-select from LAN."""
from __future__ import annotations

import argparse
import base64
import ipaddress
import json
import os
from pathlib import Path
import re
import shlex
import socket
import stat
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
REGISTRY = ROOT / "sites/registry.json"
DEFAULT_HA_HTTP_PORT = 8123


class SiteError(ValueError):
    pass


def load_registry(path=REGISTRY):
    data = json.loads(path.read_text())
    if data.get("schema") != 1 or set(data.get("sites", {})) != {"newark", "lehigh"}:
        raise SiteError("Unsupported site registry")
    networks = []
    identities = set()
    credentials = set()
    roots = set()
    for name, profile in data["sites"].items():
        network = ipaddress.IPv4Network(profile["lan"])
        if any(network.overlaps(other) for other in networks):
            raise SiteError("Site LANs overlap")
        networks.append(network)
        for address in (profile["gateway"], profile["unifi"]["host"]):
            if ipaddress.IPv4Address(address) not in network:
                raise SiteError(f"{name}: controller address is outside its LAN")
        ha = profile["home_assistant"]
        for key in ("ssh_identity", "config_root"):
            value = ha[key]
            if not isinstance(value, str) or not value or Path(value).is_absolute() or ".." in Path(value).parts:
                raise SiteError(f"{name}: invalid {key}")
        if ha["ssh_identity"] in identities or ha["config_root"] in roots:
            raise SiteError("Sites must not share HA identities or configuration roots")
        identities.add(ha["ssh_identity"])
        roots.add(ha["config_root"])
        if type(ha["commissioned"]) is not bool:
            raise SiteError(f"{name}: commissioned must be a boolean")
        http_port = ha.get("http_port", DEFAULT_HA_HTTP_PORT)
        if type(http_port) is not int or not 1 <= http_port <= 65535:
            raise SiteError(f"{name}: invalid HA HTTP port")
        hostname, address = ha["hostname"], ha["address"]
        if hostname is not None and (
            not isinstance(hostname, str) or not re.fullmatch(r"[a-z0-9]+(?:[.-][a-z0-9]+)*", hostname)
            or hostname.endswith(".local")
        ):
            raise SiteError(f"{name}: use an unambiguous HA hostname, never mDNS")
        if address is not None and ipaddress.IPv4Address(address) not in network:
            raise SiteError(f"{name}: HA address is outside its LAN")
        if ha["commissioned"] and (not hostname or not address):
            raise SiteError(f"{name}: commissioned HA needs a verified hostname and address")
        env_name = profile["unifi"]["credential_env"]
        if not re.fullmatch(r"[A-Z][A-Z0-9_]*", env_name) or env_name in credentials:
            raise SiteError("Sites must use distinct UniFi credential variables")
        credentials.add(env_name)
        if profile["unifi"]["site_id"] != "default":
            raise SiteError("Review UniFi policy before changing its controller-local site ID")
    return data["sites"]


def ha_http_url(ha):
    """Format the registered origin without DNS or controller state."""
    hostname = ha["hostname"]
    if not hostname:
        return None
    port = ha.get("http_port", DEFAULT_HA_HTTP_PORT)
    return f"http://{hostname}" if port == 80 else f"http://{hostname}:{port}"


def context(site=None, *, explicit=False, env=None, registry=None, root=ROOT):
    env = os.environ if env is None else env
    if explicit and not (env.get("SITE") if site is None else site):
        raise SiteError("Live deployment requires explicit SITE=newark or SITE=lehigh")
    name = (env.get("SITE") or "newark") if site is None else site
    profiles = load_registry() if registry is None else registry
    if name not in profiles:
        raise SiteError("SITE must be newark or lehigh")
    profile = profiles[name]
    state = Path(env.get("SMARTHOME_STATE_DIR", str(Path.home() / ".local/share/smarthome"))).expanduser().resolve()
    if state == root.resolve() or state.is_relative_to(root.resolve()):
        raise SiteError("Controller state must remain outside the checkout")
    private = state / "tree/sites" / name
    ha = profile["home_assistant"]
    return {
        "site": name,
        "name": profile["name"],
        "lan": profile["lan"],
        "gateway": profile["gateway"],
        "ha_commissioned": ha["commissioned"],
        "ha_hostname": ha["hostname"],
        "ha_address": ha["address"],
        "ha_host": f"root@{ha['hostname']}" if ha["hostname"] else None,
        "ha_http_port": ha.get("http_port", DEFAULT_HA_HTTP_PORT),
        "ha_server": ha_http_url(ha),
        "ha_config_root": str(root / ha["config_root"]),
        "ha_ssh_identity": str(state / "tree" / ha["ssh_identity"]),
        "private_root": str(private),
        "inventory_root": str(private / "inventory"),
        "backup_root": str(private / "backups"),
        "unifi_host": profile["unifi"]["host"],
        "unifi_site_id": profile["unifi"]["site_id"],
        "unifi_credential_env": profile["unifi"]["credential_env"],
        "unifi_audit_path": str(private / "unifi/audit.jsonl"),
    }


def require_newark(ctx, env=None):
    if ctx["site"] != "newark":
        raise SiteError("This workflow owns Newark configuration only; SITE=lehigh is refused. Use site-info for cabin readiness.")
    env = os.environ if env is None else env
    expected = {"HA_HOST": ctx["ha_hostname"], "HASS_HOST": ctx["ha_host"],
                "HASS_SERVER": ctx["ha_server"], "HASS_CONFIG_REMOTE": ctx["ha_host"],
                "HA_PORT": "22", "HA_USER": "root"}
    # Older shell environments export these API defaults. The API parser
    # canonicalizes them to the selected profile before opening a connection.
    legacy_api_defaults = {"HASS_HOST": "root@homeassistant.local", "HASS_SERVER": "http://homeassistant.local:8123"}
    for key, value in expected.items():
        if key in legacy_api_defaults and env.get(key) == legacy_api_defaults[key]:
            continue
        if key in env and env[key] != value:
            raise SiteError(f"{key} conflicts with SITE=newark; change the site registry after verifying the target.")
    require_identity(ctx, env.get("HASS_SSH_IDENTITY"))


def require_identity(ctx, identity=None):
    expected = Path(ctx["ha_ssh_identity"])
    if identity and Path(identity).expanduser().resolve() != expected.resolve():
        raise SiteError("HA identity override does not match the selected SITE")
    return expected


def verify_ha_ssh(ctx, *, host=None, port=22, user="root", identity=None):
    """Validate the actual SSH destination before any authenticated transport."""
    require_newark(ctx)
    if (host is not None and host != ctx["ha_hostname"]) or port != 22 or user != "root":
        raise SiteError("HA SSH destination conflicts with SITE=newark")
    key = require_identity(ctx, identity)
    if not key.is_file():
        raise SiteError("Dedicated HA SSH key missing; run just ha-ssh-key-create, then ask Ryan to run the human-only just ha-ssh-key-copy")
    require_ha(ctx, resolve=True)
    return key


def ha_ssh_trust_options(ctx):
    """Use the selected site's recovered host keys when they are installed."""
    path = Path(ctx["ha_ssh_identity"]).with_name("known_hosts")
    try:
        info = path.lstat()
    except FileNotFoundError:
        return []
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) not in {0o400, 0o600}
            or info.st_size > 16_384 or path.resolve(strict=True) != path):
        raise SiteError("Unsafe site SSH trust file")

    hostname = ctx["ha_hostname"].encode("ascii")
    entries = [line.split(maxsplit=3) for line in path.read_bytes().splitlines()
               if line.strip() and not line.lstrip().startswith(b"#")]
    try:
        if not entries:
            raise ValueError
        for host, algorithm, encoded, *_ in entries:
            key = base64.b64decode(encoded, validate=True)
            header = len(algorithm).to_bytes(4, "big") + algorithm
            if host != hostname or not key.startswith(header) or len(key) <= len(header):
                raise ValueError
    except ValueError:
        raise SiteError("Site SSH trust file must contain keys for the registered HA hostname only") from None

    # ssh_config's path expansion also applies to command-line -o options.
    name = str(path)
    if "${" in name or any(ord(character) < 32 for character in name):
        raise SiteError("Unsafe site SSH trust file path")
    name = name.replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%")
    return ["-F", "/dev/null", "-o", "StrictHostKeyChecking=yes",
            "-o", f'UserKnownHostsFile="{name}"', "-o", "GlobalKnownHostsFile=/dev/null",
            "-o", "UpdateHostKeys=no"]


def require_ha(ctx, *, resolve=False):
    if not ctx["ha_commissioned"]:
        raise SiteError(f"{ctx['site']}: HA is uncommissioned. Verify the Lenovo, booted OS, hostname and address before enabling it in sites/registry.json.")
    if resolve:
        try:
            answers = socket.getaddrinfo(ctx["ha_hostname"], ctx["ha_http_port"], type=socket.SOCK_STREAM)
            addresses = {entry[4][0] for entry in answers}
        except OSError:
            raise SiteError(f"{ctx['site']}: HA hostname resolution failed; no credential or IP fallback.") from None
        if addresses != {ctx["ha_address"]}:
            raise SiteError(f"{ctx['site']}: HA DNS does not match its registered address; refusing access.")


def network_observations(ctx, runner=subprocess.run):
    """Bounded read-only observations; unavailable probes are never acceptance."""
    probes = {
        "interfaces": ["ifconfig"],
        "default_route": ["route", "-n", "get", "default"],
        "dns": ["scutil", "--dns"],
    }
    observations = {}
    for name, command in probes.items():
        try:
            result = runner(command, capture_output=True, text=True, timeout=10)
            observations[name] = {"ok": result.returncode == 0, "output": (result.stdout + result.stderr).strip()}
        except (OSError, subprocess.TimeoutExpired):
            observations[name] = {"ok": False, "output": "Probe unavailable"}
    addresses = re.findall(r"\binet (\d+\.\d+\.\d+\.\d+)\b", observations["interfaces"]["output"])
    matching = [a for a in addresses if ipaddress.IPv4Address(a) in ipaddress.IPv4Network(ctx["lan"])]
    return {"selected_site": ctx["site"], "expected_gateway": ctx["gateway"],
            "matching_interface_addresses": matching, "observations": observations,
            "note": "Interface matches do not verify gateway, DNS, HA identity, or the booted OS. SITE is never changed automatically."}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command",
        choices=["show", "value", "check", "require-newark", "require-newark-deploy",
                 "deploy-site", "require-ha", "verify-ha-dns", "network", "unifi-shell", "ha-shell"],
    )
    parser.add_argument("field", nargs="?")
    args = parser.parse_args(argv)
    ctx = context(explicit=args.command in {"deploy-site", "require-newark-deploy"})
    if args.command == "deploy-site":
        print(ctx["site"])
    elif args.command == "unifi-shell":
        for field in ("site", "unifi_host", "unifi_site_id", "unifi_credential_env", "unifi_audit_path"):
            print(f"SMARTHOME_{field.upper()}={shlex.quote(ctx[field])}")
    elif args.command == "ha-shell":
        key = verify_ha_ssh(ctx)
        transport = ["-i", str(key), "-o", "IdentitiesOnly=yes", "-o", "IdentityAgent=none",
                     "-o", "BatchMode=yes", *ha_ssh_trust_options(ctx)]
        ssh_args = [*transport, "-p", "22"]
        print(f"HASS_SSH_IDENTITY={shlex.quote(str(key))}")
        print(f"HASS_CONFIG_REMOTE={shlex.quote(ctx['ha_host'])}")
        print(f"HA_SSH_ARGS=({shlex.join(ssh_args)})")
        print(f"HA_SCP_ARGS=({shlex.join([*transport, '-P', '22'])})")
        print(f"HA_RSYNC_SHELL={shlex.quote(shlex.join(['ssh', *ssh_args]))}")
    elif args.command in {"require-newark", "require-newark-deploy"}:
        require_newark(ctx)
    elif args.command in {"require-ha", "verify-ha-dns"}:
        require_ha(ctx, resolve=args.command == "verify-ha-dns")
    elif args.command == "value":
        if args.field not in ctx or ctx[args.field] is None:
            raise SiteError("Unknown or unconfigured site field")
        print(ctx[args.field])
    elif args.command == "check":
        print("Site registry valid: newark, lehigh")
    else:
        print(json.dumps(network_observations(ctx) if args.command == "network" else ctx, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (SiteError, OSError, KeyError, ValueError) as error:
        print(f"Site configuration: {error}", file=sys.stderr)
        raise SystemExit(1)
