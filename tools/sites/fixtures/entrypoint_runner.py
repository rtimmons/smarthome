"""Test-only Python launcher: synthetic DNS, no socket or external executable access."""
import json
import os
from pathlib import Path
import runpy
import shutil
import socket
import sys
import types


def record(event, path=None):
    with Path(path or os.environ["FIXTURE_EVENTS"]).open("a") as stream:
        stream.write(json.dumps(event) + "\n")


def refuse(kind):
    def blocked(*args, **kwargs):
        record({"tool": kind})
        raise RuntimeError("Offline entrypoint fixture blocked " + kind)
    return blocked


def resolve(host, port, *args, **kwargs):
    record({"host": host, "port": port}, os.environ["FIXTURE_DNS_EVENTS"])
    if host != os.environ["FIXTURE_HA_HOSTNAME"]:
        raise socket.gaierror("Unexpected fixture hostname")
    mode = os.environ.get("FIXTURE_DNS_MODE", "matching")
    if mode == "failed":
        raise socket.gaierror("Synthetic DNS failure")
    registered = os.environ["FIXTURE_HA_ADDRESS"]
    addresses = {
        "matching": [registered],
        "wrong": ["192.0.2.99"],
        "mixed": [registered, "192.0.2.99"],
        "empty": [],
    }[mode]
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, port)) for address in addresses]


def audit(event, args):
    # The mocked resolver above never reaches the operating system. Block any
    # new transport accidentally added by an entrypoint under test as well.
    if event.startswith("socket."):
        refuse(event)()
    if event == "subprocess.Popen":
        executable = os.fsdecode(args[0])
        candidate = Path(shutil.which(executable) or executable).absolute()
        allowed = Path(os.environ["FIXTURE_ROOT"])
        if not candidate.is_relative_to(allowed):
            refuse("external-executable")()


socket.getaddrinfo = resolve
sys.addaudithook(audit)

# DNS guards need no YAML operations. Keep this fixture independent of optional
# packages while recording any attempt to progress into configuration handling.
if not any(Path(arg).name == "lehigh_deploy.py" for arg in sys.argv[1:]):
    yaml = types.ModuleType("yaml")
    yaml.safe_load = refuse("yaml.safe_load")
    yaml.safe_dump = refuse("yaml.safe_dump")
    sys.modules["yaml"] = yaml

arguments = sys.argv[1:]
while arguments and arguments[0] == "-B":
    arguments.pop(0)
if not arguments:
    raise SystemExit("The fixture Python runner requires a script or -c")
if arguments[0] == "-c":
    sys.argv = ["-c", *arguments[2:]]
    exec(compile(arguments[1], "<fixture-command>", "exec"), {"__name__": "__main__"})
else:
    script = Path(arguments[0]).resolve()
    sys.path.insert(0, str(script.parent))
    sys.argv = [str(script), *arguments[1:]]
    runpy.run_path(str(script), run_name="__main__")
