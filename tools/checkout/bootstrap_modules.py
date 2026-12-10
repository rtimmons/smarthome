"""Materialize the private workspace modules with recovered read-only SSH keys."""

from __future__ import annotations

import fcntl
import os
from pathlib import Path
import shlex
import stat
import subprocess
import tempfile


FORGEJO_HOST = "git-ssh.home.arpa"
FORGEJO_PORT = 2222
MODULE_NAMES = {"printer", "usenet-infra", "identity-infra"}


class ModuleError(Exception):
    """Private module access or checkout validation failed."""


def module_origins(repo: Path) -> dict[str, str]:
    try:
        lines = (repo / "workspace-modules").read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError):
        raise ModuleError("Cannot read the workspace module declaration.") from None

    origins = {}
    for line in lines:
        fields = line.split()
        if len(fields) != 2:
            raise ModuleError("Invalid workspace module declaration.")
        name, origin = fields
        allowed_origin = f"ssh://git@{FORGEJO_HOST}:{FORGEJO_PORT}/ryan/{name}.git"
        if name not in MODULE_NAMES or name in origins or origin != allowed_origin:
            raise ModuleError("Unexpected workspace module origin.")
        origins[name] = origin
    if origins.keys() != MODULE_NAMES:
        raise ModuleError("Incomplete workspace module declaration.")
    return origins


def _git_env() -> dict[str, str]:
    environment = {
        name: value
        for name, value in os.environ.items()
        if not name.startswith(("GIT_", "SSH_"))
    }
    environment.update(
        GIT_ATTR_NOSYSTEM="1",
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_TERMINAL_PROMPT="0",
        GIT_ALLOW_PROTOCOL="ssh",
        SSH_ASKPASS_REQUIRE="never",
    )
    return environment


def _git(args: list[str], environment: dict[str, str], *, timeout: int = 10):
    return subprocess.run(
        ["git", *args],
        env=environment,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="surrogateescape",
        timeout=timeout,
    )


def _existing_checkout(path: Path, origin: str, environment: dict[str, str]) -> bool:
    if not path.exists() and not path.is_symlink():
        return False

    conflict = ModuleError(f"Existing {path.name} path is not the declared module checkout.")
    git_marker = path / ".git"
    if (
        path.is_symlink()
        or not path.is_dir()
        or not git_marker.exists()
        or git_marker.is_symlink()
        or not (path / "Justfile").is_file()
    ):
        raise conflict

    git_at_path = ["-C", str(path)]
    top = _git([*git_at_path, "rev-parse", "--show-toplevel"], environment)
    configured_origin = _git(
        [*git_at_path, "config", "--local", "--no-includes", "--get-all", "remote.origin.url"],
        environment,
    )
    if (
        top.returncode
        or top.stdout.rstrip("\n") != str(path)
        or configured_origin.returncode
        or configured_origin.stdout.splitlines() != [origin]
    ):
        raise conflict
    return True


def _check_access_path(path: Path, *, directory: bool = False) -> None:
    label = "recovery access directory" if directory else path.name
    required_mode = 0o700 if directory else 0o600
    try:
        info = path.lstat()
    except OSError:
        raise ModuleError(f"Missing recovery access input for {label}.") from None
    is_expected_type = stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode)
    if (
        not is_expected_type
        or info.st_uid != os.getuid()
        or stat.S_IMODE(info.st_mode) != required_mode
    ):
        raise ModuleError(f"Recovery access input for {label} must be owner-only.")


def _check_pin(path: Path) -> None:
    _check_access_path(path)
    try:
        entries = [
            line.split()
            for line in path.read_text(encoding="ascii").splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        ]
    except (OSError, UnicodeError):
        raise ModuleError("Cannot read the recovered Forgejo host pin.") from None
    target = f"[{FORGEJO_HOST}]:{FORGEJO_PORT}"
    if not entries or any(len(entry) < 3 or entry[0] != target for entry in entries):
        raise ModuleError("The recovered Forgejo host pin must name the exact SSH endpoint.")


def _ssh_path(path: Path) -> str:
    # OpenSSH expands tokens in these paths after the shell has parsed its arguments.
    value = str(path)
    if any(character in value for character in ('"', "\\", "\n", "\r", "\t", "$")):
        raise ModuleError("Recovery access path cannot be passed literally to OpenSSH.")
    return value.replace("%", "%%")


def _ssh_command(key: Path, known_hosts: Path) -> str:
    return shlex.join(
        [
            "ssh",
            "-F", os.devnull,
            "-o", f'IdentityFile="{_ssh_path(key)}"',
            "-o", "BatchMode=yes",
            "-o", "IdentitiesOnly=yes",
            "-o", "IdentityAgent=none",
            "-o", "PreferredAuthentications=publickey",
            "-o", "StrictHostKeyChecking=yes",
            "-o", "UpdateHostKeys=no",
            "-o", f"GlobalKnownHostsFile={os.devnull}",
            "-o", f'UserKnownHostsFile="{_ssh_path(known_hosts)}"',
            "-o", "ConnectTimeout=15",
        ]
    )


def _clone(repo: Path, name: str, origin: str, environment: dict[str, str]) -> None:
    with tempfile.TemporaryDirectory(prefix=".smarthome-module-", dir=repo) as temporary:
        staging = Path(temporary) / name
        result = _git(
            ["clone", "--quiet", "--template=", "--", origin, str(staging)],
            environment,
            timeout=180,
        )
        if result.returncode or not _existing_checkout(staging, origin, environment):
            raise ModuleError(f"Read-only Forgejo clone failed for {name}.")

        destination = repo / name
        if not _existing_checkout(destination, origin, environment):
            staging.rename(destination)


def materialize_modules(repo: Path, access_dir: Path) -> None:
    """Clone the missing modules while preserving existing matching checkouts."""
    try:
        repo = repo.resolve(strict=True)
        origins = module_origins(repo)
        environment = _git_env()

        # A directory descriptor gives concurrent bootstrap calls one lock
        # without introducing a marker into the checkout.
        directory_fd = os.open(repo, os.O_RDONLY | os.O_DIRECTORY)
        try:
            fcntl.flock(directory_fd, fcntl.LOCK_EX)
            missing = {
                name: origin
                for name, origin in origins.items()
                if not _existing_checkout(repo / name, origin, environment)
            }
            if not missing:
                return

            _check_access_path(access_dir, directory=True)
            access_dir = access_dir.resolve(strict=True)
            known_hosts = access_dir / "known_hosts"
            _check_pin(known_hosts)
            commands = {}
            for name in missing:
                key = access_dir / name
                _check_access_path(key)
                commands[name] = _ssh_command(key, known_hosts)

            for name, origin in missing.items():
                clone_env = dict(environment, GIT_SSH_COMMAND=commands[name], GIT_SSH_VARIANT="ssh")
                _clone(repo, name, origin, clone_env)
        finally:
            os.close(directory_fd)
    except (OSError, subprocess.TimeoutExpired):
        raise ModuleError("Private module checkout could not be completed.") from None
