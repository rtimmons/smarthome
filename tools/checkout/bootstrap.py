#!/usr/bin/env python3
"""Prepare a fresh Smarthome clone using its single workstation recovery key."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
import fcntl
import os
from pathlib import Path
import stat
import subprocess
import sys
import tarfile
import tempfile

from beads import configure
from bootstrap_auth import AuthError, unlock_authorization
from bootstrap_fetch import FetchError, fetch_ciphertext, load_locator
from bootstrap_modules import ModuleError, materialize_modules
from bootstrap_payload import MODULE_ACCESS, PayloadError, restore_payload
from bootstrap_seal import AUTHORIZATION_NAME, LOCATOR_NAME
from state import REPO, STATE, StateError, age_tools, check_key, load_manifest, outside, prepare, write_json


KEY_NAME = ".smarthome-recovery.agekey"
REGISTRATION = Path("tools/checkout/recovery")


class BootstrapError(Exception):
    pass


@contextmanager
def _lock(path):
    descriptor = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise BootstrapError("Bootstrap needs a private regular lock file.")
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise BootstrapError("Another operation is preparing the controller state.") from None
        yield
    finally:
        os.close(descriptor)


def _require_private_state(state):
    info = state.lstat()
    manifest = state / "manifest.json"
    tree = state / "tree"
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077
            or manifest.is_symlink() or not manifest.is_file() or tree.is_symlink() or not tree.is_dir()):
        raise BootstrapError("Existing controller state needs a prepared, private manifest. Preserve it before retrying.")


def _install_state(repo, state):
    key = repo / KEY_NAME
    if not os.path.lexists(key):
        raise BootstrapError(f"Supply the owner-only workstation recovery key in {KEY_NAME}.")
    check_key(key)
    registration = repo / REGISTRATION
    locator_path = registration / LOCATOR_NAME
    auth_path = registration / AUTHORIZATION_NAME
    if not locator_path.is_file() or not auth_path.is_file():
        raise BootstrapError("This checkout has no published bootstrap registration.")
    locator = load_locator(locator_path)
    age, _ = age_tools()
    authorization = unlock_authorization(auth_path, key, age, locator.url)
    with tempfile.TemporaryDirectory(prefix=".bootstrap-", dir=state.parent) as temporary:
        temporary = Path(temporary)
        ciphertext = fetch_ciphertext(locator, temporary / "bootstrap.age", authorization=authorization)
        staged = restore_payload(repo, ciphertext, key, temporary / "restored", age)
        materialize_modules(repo, staged / "tree" / MODULE_ACCESS)
        manifest_file = staged / "manifest.json"
        manifest = load_manifest(staged)
        manifest["source_state"] = str(state)
        write_json(manifest_file, manifest)
        if os.path.lexists(state):
            raise BootstrapError("Controller state appeared during bootstrap. Preserve it before retrying.")
        staged.rename(state)


def bootstrap_checkout(repo: Path, state: Path) -> None:
    repo = repo.resolve()
    if state.is_symlink():
        raise BootstrapError("Use the actual external controller state path.")
    state = outside(state, repo)
    state.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with _lock(state.with_name(f".{state.name}.bootstrap.lock")):
        prepared = state.exists()
        if prepared:
            _require_private_state(state)
        else:
            _install_state(repo, state)
        with _lock(state / ".lock"):
            if prepared:
                load_manifest(state)
                materialize_modules(repo, state / "tree" / MODULE_ACCESS)
            prepare(state, repo)
            configure(state, repo=repo)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    os.umask(0o077)
    try:
        bootstrap_checkout(REPO, STATE)
    except (BootstrapError, AuthError, FetchError, ModuleError, PayloadError, StateError) as error:
        print(f"Checkout bootstrap failed: {error}", file=sys.stderr)
        raise SystemExit(1) from None
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError, tarfile.TarError) as error:
        print(f"Checkout bootstrap failed: {type(error).__name__}", file=sys.stderr)
        raise SystemExit(1) from None
    print("Smarthome checkout and local Beads are ready.")


if __name__ == "__main__":
    main()
