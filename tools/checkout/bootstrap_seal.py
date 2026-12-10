"""Register a verified bootstrap ciphertext and its encrypted download token."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile

from bootstrap_auth import AuthError, unlock_authorization
from bootstrap_fetch import CHUNK_BYTES, MAX_CIPHERTEXT_BYTES, FetchError, Locator, load_locator
from state import StateError, check_key


LOCATOR_NAME = "locator.json"
AUTHORIZATION_NAME = "authorization.age"


class SealError(Exception):
    pass


def _no_follow(path, flags):
    return os.open(path, flags | os.O_NOFOLLOW | os.O_NONBLOCK)


def _read_token(path: Path) -> str:
    with open(path, "rb", opener=_no_follow) as source:
        info = os.fstat(source.fileno())
        if (not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o600
                or info.st_uid != os.getuid()):
            raise SealError("The Forgejo read token must be in an owner-only regular file (0600).")
        token = source.read(43)
    if not re.fullmatch(rb"[0-9a-f]{40}(?:\r?\n)?", token):
        raise SealError("The Forgejo read token file must contain a single token.")
    return token[:40].decode("ascii")


def _fingerprint(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def _inspect_ciphertext(archive: Path, key: Path, age: Path, url: str) -> Locator:
    with open(archive, "rb", opener=_no_follow) as source:
        before = os.fstat(source.fileno())
        if not stat.S_ISREG(before.st_mode) or not 1 <= before.st_size <= MAX_CIPHERTEXT_BYTES:
            raise SealError("The bootstrap ciphertext must be a regular file within the size limit.")
        sha256 = hashlib.sha256()
        remaining = before.st_size
        while chunk := source.read(min(CHUNK_BYTES, remaining + 1)):
            remaining -= len(chunk)
            if remaining < 0:
                raise SealError("The bootstrap ciphertext changed while being verified.")
            sha256.update(chunk)
        if remaining:
            raise SealError("The bootstrap ciphertext changed while being verified.")
        locator = Locator(url, sha256.hexdigest(), before.st_size)
        source.seek(0)
        result = subprocess.run(
            [str(age), "--decrypt", "--identity", str(key)],
            stdin=source, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60,
        )
        if result.returncode:
            raise SealError("The recovery key could not authenticate the bootstrap ciphertext.")
        if _fingerprint(before) != _fingerprint(archive.lstat()):
            raise SealError("The bootstrap ciphertext changed while being verified.")
    return locator


def _seal_token(token: str, url: str, key: Path, age: Path, age_keygen: Path) -> bytes:
    recipient = subprocess.run(
        [str(age_keygen), "-y", str(key)], stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=30,
    )
    if recipient.returncode:
        raise SealError("Could not obtain the recovery key's age recipient.")
    authorization = json.dumps({"version": 1, "url": url, "token": token}).encode("ascii")
    result = subprocess.run(
        [str(age), "--encrypt", "--recipient", recipient.stdout.decode("ascii").strip()],
        input=authorization, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=30,
    )
    if result.returncode:
        raise SealError("Could not encrypt the Forgejo read token.")
    return result.stdout


def _publish_pair(staging: Path, destination: Path) -> None:
    destination.mkdir(mode=0o700)
    installed = []
    try:
        for name in (LOCATOR_NAME, AUTHORIZATION_NAME):
            target = destination / name
            os.link(staging / name, target)
            installed.append(target)
    except BaseException:
        for path in installed:
            path.unlink(missing_ok=True)
        destination.rmdir()
        raise


def seal_registration(
    url: str, archive: Path, token_file: Path, key: Path, destination: Path, *,
    age: Path, age_keygen: Path,
) -> Path:
    """Write a verified locator and age envelope to a new private staging directory."""
    try:
        if os.path.lexists(destination):
            raise SealError("The registration destination already exists.")
        check_key(key)
        token = _read_token(token_file)
        locator = _inspect_ciphertext(archive, key, age, url)
        if "?" in locator.url or token in locator.url:
            raise SealError("Use the direct Forgejo release URL without a query or credential.")
        envelope = _seal_token(token, locator.url, key, age, age_keygen)
        document = json.dumps(
            {"version": 1, "url": locator.url, "sha256": locator.sha256, "size": locator.size},
            indent=2,
        ) + "\n"
        with tempfile.TemporaryDirectory(prefix=".registration-", dir=destination.parent) as temporary:
            staging = Path(temporary)
            locator_path = staging / LOCATOR_NAME
            locator_path.write_text(document, encoding="utf-8")
            locator_path.chmod(0o600)
            if load_locator(locator_path) != locator:
                raise SealError("The recovery locator did not round-trip.")
            envelope_path = staging / AUTHORIZATION_NAME
            envelope_path.write_bytes(envelope)
            envelope_path.chmod(0o600)
            if unlock_authorization(envelope_path, key, age, locator.url) != f"token {token}":
                raise SealError("The encrypted Forgejo token did not round-trip.")
            _publish_pair(staging, destination)
    except FileExistsError:
        raise SealError("The registration destination already exists.") from None
    except (AuthError, FetchError, StateError) as error:
        raise SealError(str(error)) from None
    except (OSError, ValueError, subprocess.SubprocessError):
        raise SealError("Could not create the bootstrap registration.") from None
    return destination
