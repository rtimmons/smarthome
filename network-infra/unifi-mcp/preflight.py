"""Check two Codex stdio registrations and run their tool lists with fixture keys."""

import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib

DIRECTORY = Path(__file__).resolve().parent
ROOT = DIRECTORY.parents[1]
sys.path.append(str(ROOT / "tools/sites"))
from config import context

REGISTRATIONS = {"unifi": "newark", "unifi_lehigh": "lehigh"}
LAUNCHER = DIRECTORY / "run.sh"
TEMPLATE = DIRECTORY / "codex.toml"
TEMPLATE_LAUNCHER = Path("/absolute/path/to/smarthome") / LAUNCHER.relative_to(ROOT)


class PreflightError(ValueError):
    pass


def check_registration(name, registration, site, credential, *, launcher=LAUNCHER):
    if not isinstance(registration, dict):
        raise PreflightError(f"{name}: registration missing")
    command = registration.get("command")
    if (not isinstance(command, str) or not Path(command).is_absolute()
            or Path(command) != launcher):
        raise PreflightError(f"{name}: set command to {launcher}")
    if ("url" in registration or registration.get("args", []) != []
            or registration.get("enabled", True) is not True):
        raise PreflightError(f"{name}: enable the stdio launcher with no arguments")
    settings = registration.get("env", {})
    forwarded = registration.get("env_vars", [])
    if not isinstance(settings, dict) or settings.get("SITE") != site:
        raise PreflightError(f"{name}: set SITE={site} explicitly in the server environment")
    if (settings.keys() - {"SITE", credential} or not isinstance(forwarded, list)
            or any(variable != credential for variable in forwarded)):
        raise PreflightError(f"{name}: use only SITE and {credential} in the server environment")
    return credential in settings or credential in forwarded


def check_tool_list(site, credential, state):
    environment = {name: os.environ[name] for name in ("HOME", "PATH", "PYENV_ROOT") if name in os.environ}
    audit = state / "tree/sites" / site / "unifi/audit.jsonl"
    environment.update({
        "SITE": site,
        "SMARTHOME_STATE_DIR": str(state),
        "SMARTHOME_UNIFI_FIXTURE_AUDIT_PATH": str(audit),
        "UV_OFFLINE": "true",
        credential: f"synthetic-unifi-{site}-preflight-token",
    })
    result = subprocess.run(
        [str(LAUNCHER), "--check"], env=environment,
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60,
    )
    if result.returncode:
        raise PreflightError(f"{site}: offline protocol check failed. Check the pinned uvx cache and launcher tests.")
    if not audit.parent.is_dir():
        raise PreflightError(f"{site}: launcher did not select the fixture's site audit directory")


def preflight(path):
    with path.open("rb") as file:
        registrations = tomllib.load(file).get("mcp_servers", {})
    if not isinstance(registrations, dict):
        raise PreflightError("Expected a Codex mcp_servers table")
    launcher = TEMPLATE_LAUNCHER if path.resolve() == TEMPLATE else LAUNCHER
    profiles = []
    for name, site in REGISTRATIONS.items():
        profile = context(site)
        credential = profile["unifi_credential_env"]
        enrolled = check_registration(name, registrations.get(name), site, credential, launcher=launcher)
        audit = Path(profile["unifi_audit_path"])
        private = Path(profile["private_root"])
        if (private.parts[-3:] != ("tree", "sites", site)
                or audit != private / "unifi/audit.jsonl"
                or audit.resolve() != audit or audit.is_relative_to(ROOT)):
            raise PreflightError(f"{name}: audit path must stay in its private site directory")
        profiles.append((name, profile, enrolled))

    with tempfile.TemporaryDirectory(prefix="unifi-mcp-preflight-") as scratch:
        state = Path(scratch).resolve()
        for name, profile, enrolled in profiles:
            site = profile["site"]
            credential = profile["unifi_credential_env"]
            check_tool_list(site, credential, state)
            print(f"{name} runs with SITE={site} at {profile['unifi_host']}:443 (site ID {profile['unifi_site_id']}).")
            setting = "declared" if enrolled else "add in owner settings"
            print(f"  Credential setting {credential} ({setting}).")
            print(f"  Audit path {profile['unifi_audit_path']}")
            print("  Verified fixture inventory and wrong-site and credential rejection.")
            if site == "lehigh":
                print("  Verified read-only tool list with the pinned package.")
            else:
                print("  Verified network update preview and unconfirmed write rejection.")
    print("Offline preflight passed. Verify each enrolled connector with a read on its trusted LAN.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("registration", type=Path, nargs="?", default=TEMPLATE)
    args = parser.parse_args()
    try:
        preflight(args.registration)
    except PreflightError as error:
        print(f"UniFi MCP preflight: {error}", file=sys.stderr)
        return 1
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError) as error:
        # A TOML validation error could include text from an owner credential.
        print(f"UniFi MCP preflight failed to read or run the local check ({type(error).__name__}).", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
