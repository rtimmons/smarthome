"""Record downstream work; never launch a real program or transport."""
import json
import os
from pathlib import Path
import sys

tool, *arguments = sys.argv[1:]
if tool == "git" and arguments == ["rev-parse", "--show-toplevel"]:
    # nvm.just evaluates this read-only lookup before executing any recipe.
    print(Path(os.environ["FIXTURE_ROOT"]) / "checkout")
    raise SystemExit(0)

with Path(os.environ["FIXTURE_EVENTS"]).open("a") as stream:
    stream.write(json.dumps({"tool": tool, "args": arguments}) + "\n")

if os.environ.get("FIXTURE_NEWARK_ROUTE") == "1" and tool in {"modules", "checkout-prepare"}:
    raise SystemExit(0)

if tool in {"ssh", "scp", "rsync"} and os.environ.get("FIXTURE_ALLOW_TRANSPORT") == "1":
    if tool == "ssh":
        if os.environ.get("FIXTURE_SSH_AUTH_FAILURE") == "1":
            print("Permission denied (publickey).", file=sys.stderr)
            raise SystemExit(255)
        if arguments and "if [ -d /app_configs/core_zwave_js ]" in arguments[-1]:
            if os.environ.get("FIXTURE_ZWAVE_CONFIG_PROBE_FAILURE") == "1":
                print("Z-Wave app configuration directory not found", file=sys.stderr)
                raise SystemExit(1)
            print(os.environ.get("FIXTURE_ZWAVE_CONFIG_ROOT", "/app_configs/core_zwave_js"))
        if arguments and arguments[-1] == "ha core info --raw-json":
            print(json.dumps({"data": {"version": "2026.12.1"}}))
        if arguments and "mktemp -d /tmp/smarthome-newark-staging." in arguments[-1]:
            print("/tmp/smarthome-newark-staging.AbcDef12")
    if (tool == "rsync" and "zwave-device-configs/" in arguments
            and os.environ.get("FIXTURE_ZWAVE_CONFIG_COPY_FAILURE") == "1"):
        print("Synthetic Z-Wave config transfer failure", file=sys.stderr)
        raise SystemExit(23)
    raise SystemExit(0)

print("Offline entrypoint sentinel reached: " + tool, file=sys.stderr)
raise SystemExit(97)
