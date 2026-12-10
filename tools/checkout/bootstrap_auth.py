"""Unlock a Forgejo download credential for one reviewed HTTPS URL."""

from __future__ import annotations

import json
from pathlib import Path
import re
import subprocess

from state import StateError, check_key


MAX_ENVELOPE_BYTES = 8192


class AuthError(Exception):
    pass


def _unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise AuthError("Bootstrap authorization contains repeated fields.")
    return fields


def unlock_authorization(envelope: Path, key: Path, age: Path, url: str) -> str:
    """Decrypt the envelope in memory and bind its token to the parsed locator."""
    try:
        check_key(key)
        if envelope.is_symlink() or not envelope.is_file():
            raise AuthError("The bootstrap authorization envelope must be a regular file.")
        with envelope.open("rb") as source:
            ciphertext = source.read(MAX_ENVELOPE_BYTES + 1)
        if not 0 < len(ciphertext) <= MAX_ENVELOPE_BYTES:
            raise AuthError("The bootstrap authorization envelope size is invalid.")
        result = subprocess.run(
            [str(age), "--decrypt", "--identity", str(key)],
            input=ciphertext,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=30,
        )
    except (OSError, StateError, subprocess.SubprocessError) as error:
        message = str(error) if isinstance(error, StateError) else "Could not open the bootstrap authorization."
        raise AuthError(message) from None

    if result.returncode:
        raise AuthError("The recovery key could not authenticate the bootstrap authorization.")
    try:
        auth = json.loads(result.stdout, object_pairs_hook=_unique_fields)
    except (ValueError, RecursionError):
        raise AuthError("The decrypted bootstrap authorization is invalid.") from None

    if not isinstance(auth, dict) or set(auth) != {"version", "url", "token"}:
        raise AuthError("The bootstrap authorization has unexpected fields.")
    if type(auth["version"]) is not int or auth["version"] != 1:
        raise AuthError("The bootstrap authorization version is unsupported.")
    if auth["url"] != url:
        raise AuthError("The bootstrap authorization is for a different download URL.")
    token = auth["token"]
    if not isinstance(token, str) or not re.fullmatch(r"[0-9a-f]{40}", token):
        raise AuthError("The bootstrap authorization token is invalid.")
    return f"token {token}"
