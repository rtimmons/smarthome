#!/usr/bin/env python3
"""Connect native Beads commands to the private workstation store."""

import fcntl
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from state import REPO, STATE, StateError, outside, private_dir


def write_file(path, content):
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise StateError(f"Unsafe Beads path: {path.name}")
    if path.is_file() and path.read_bytes() == content:
        return
    fd, name = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as output:
            output.write(content)
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def configure(state, *, repo=REPO):
    source = repo / ".beads"
    store = state / "tree" / ".beads"
    redirect = source / "redirect"
    target = f"{store}\n".encode()
    if source.is_symlink() or redirect.is_symlink():
        raise StateError("Expected a checkout Beads directory and regular redirect file.")
    if redirect.exists() and (not redirect.is_file() or redirect.read_bytes() != target):
        raise StateError("This checkout is already linked to a different Beads store.")
    data_paths = ("metadata.json", "embeddeddolt", "dolt", "proxieddb", "issues.jsonl")
    if any((source / name).exists() or (source / name).is_symlink() for name in data_paths):
        raise StateError("Checkout already contains Beads data. Preserve it before linking a store.")
    if os.environ.get("BEADS_DIR"):
        raise StateError("Unset BEADS_DIR before configuring checkout discovery.")

    private_dir(store.parent)
    private_dir(store)
    env = {**os.environ, "BEADS_DIR": str(store), "BD_DOLT_LOCAL_ONLY": "true"}
    if not (store / "metadata.json").exists():
        write_file(store / "config.yaml", (source / "config.yaml").read_bytes())
        subprocess.run(
            ["bd", "init", "--non-interactive", "--skip-hooks", "--skip-agents",
             "--prefix", "smarthome"],
            cwd=store.parent, env=env, check=True,
        )

    workspace = json.loads(subprocess.check_output(
        ["bd", "where", "--json"], cwd=store.parent, env=env,
    ))
    if Path(workspace["path"]) != store or workspace.get("prefix") != "smarthome":
        raise StateError("The external Beads tracker has an unexpected path or issue prefix.")

    for name in ("config.yaml", "PRIME.md"):
        write_file(store / name, (source / name).read_bytes())
    write_file(redirect, target)
    print(f"Beads is ready at {store}")


def main():
    if not shutil.which("bd"):
        raise StateError("Install the Beads CLI (bd), then rerun just beads-init.")
    os.umask(0o077)
    state = outside(STATE)
    private_dir(state)
    with (state / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        configure(state)


if __name__ == "__main__":
    try:
        main()
    except (StateError, OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        print(f"Beads setup failed: {error}", file=sys.stderr)
        raise SystemExit(1)
