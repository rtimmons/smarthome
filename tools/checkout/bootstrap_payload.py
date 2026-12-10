"""Capture and authenticate only the controller inputs needed for bootstrap."""

from __future__ import annotations

from base64 import b64decode
from binascii import Error as Base64Error
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile

from bootstrap_fetch import MAX_CIPHERTEXT_BYTES
from bootstrap_modules import FORGEJO_HOST, FORGEJO_PORT, module_origins
from state import StateError, check_key, outside, private_dir, records, restore, safe_name, seal_archive


MODULE_ACCESS = Path("bootstrap/forgejo")
AUTOMATIONS = Path("new-hass-configs/automations.yaml")
MAX_AUTOMATIONS_BYTES = 16 * 1024 * 1024
MAX_KEY_BYTES = 64 * 1024


class PayloadError(Exception):
    pass


def _targets(repo):
    registry = json.loads((repo / "sites/registry.json").read_bytes())
    if registry.get("schema") != 1 or set(registry.get("sites", {})) != {"newark", "lehigh"}:
        raise PayloadError("Bootstrap requires the current Newark and Lehigh site registry.")
    sites = {}
    for name in ("newark", "lehigh"):
        target = registry["sites"][name]["home_assistant"]
        if not target["commissioned"] or not target["hostname"]:
            raise PayloadError("Bootstrap requires both registered Home Assistant targets.")
        sites[name] = Path(safe_name(target["ssh_identity"])), target["hostname"]
    return sites, tuple(sorted(module_origins(repo)))


def _layout(repo):
    sites, modules = _targets(repo)
    roots = {sites["newark"][0].parent.as_posix(), AUTOMATIONS.as_posix()}
    files = {AUTOMATIONS.as_posix(): MAX_AUTOMATIONS_BYTES}
    keys = [MODULE_ACCESS / name for name in modules]
    files[(MODULE_ACCESS / "known_hosts").as_posix()] = MAX_KEY_BYTES
    for identity, _ in sites.values():
        files[identity.with_name(identity.name + ".pub").as_posix()] = MAX_KEY_BYTES
        files[identity.with_name("known_hosts").as_posix()] = MAX_KEY_BYTES
        keys.append(identity)
    files.update({key.as_posix(): MAX_KEY_BYTES for key in keys})
    return roots, files


def _verify_envelope(repo, envelope):
    roots, allowed = _layout(repo)
    manifest, files = envelope["manifest"], envelope["files"]
    if sorted(manifest.get("roots", [])) != sorted(roots) or set(files) != set(allowed):
        raise PayloadError("The bootstrap bundle does not match the required input inventory.")
    for name, record in files.items():
        if set(record) != {"mode", "bytes", "sha256"} or record["mode"] != 0o600:
            raise PayloadError("Bootstrap inputs must be private regular files.")
        size = record["bytes"]
        if type(size) is not int or not 0 < size <= allowed[name]:
            raise PayloadError("A bootstrap input has an invalid size.")


def restore_payload(repo, bundle, key, destination, age):
    """Restore a narrow bootstrap snapshot using the normal age restore."""
    return restore(bundle, key, destination, age, validate=lambda envelope: _verify_envelope(repo, envelope))


def _copy_input(source, destination, *, limit, secret=False):
    try:
        metadata = source.lstat()
        if source.resolve() != source or not stat.S_ISREG(metadata.st_mode) or metadata.st_uid != os.getuid():
            raise PayloadError("A bootstrap source is not a regular file owned by this user.")
        if secret:
            check_key(source)
        if not 0 < metadata.st_size <= limit:
            raise PayloadError("A bootstrap source has an invalid size.")
        with source.open("rb") as stream:
            data = stream.read(limit + 1)
        current = source.stat()
        if (len(data), current.st_size, current.st_ino, current.st_mtime_ns, current.st_ctime_ns) != (
            metadata.st_size, metadata.st_size, metadata.st_ino, metadata.st_mtime_ns, metadata.st_ctime_ns,
        ):
            raise PayloadError("A bootstrap source changed while being read.")
    except (OSError, StateError):
        raise PayloadError("A required bootstrap source is missing or not owner-only.") from None
    _write_input(destination, data)


def _write_input(path, data):
    private_dir(path.parent)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "wb") as output:
        output.write(data)


def _known_hosts(witness, target):
    """Use existing host trust, including hashed records, for an exact target."""
    info = witness.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid():
        raise PayloadError("The SSH trust witness must be a regular file owned by this user.")
    result = subprocess.run(
        ["ssh-keygen", "-F", target, "-f", str(witness)],
        capture_output=True,
        timeout=15,
    )
    if result.returncode:
        raise PayloadError("No previously trusted SSH host key exists for a bootstrap target.")
    pins = set()
    for line in result.stdout.decode("utf-8").splitlines():
        if line.startswith("#"):
            continue
        fields = line.split()
        if len(fields) < 3 or fields[0].startswith("@"):
            raise PayloadError("The existing SSH host trust requires review before capture.")
        if target not in fields[0].split(",") and not fields[0].startswith("|1|"):
            continue
        algorithm, key = fields[1:3]
        try:
            if len(b64decode(key, validate=True)) < 16:
                raise ValueError
        except (Base64Error, ValueError):
            raise PayloadError("An existing SSH host key is invalid.") from None
        pins.add(f"{target} {algorithm} {key}\n")
    if not pins:
        raise PayloadError("No exact SSH host key could be captured for a bootstrap target.")
    return "".join(sorted(pins)).encode("ascii")


def _check_pair(private, public):
    result = subprocess.run(
        ["ssh-keygen", "-y", "-f", str(private)], stdin=subprocess.DEVNULL, capture_output=True, timeout=15,
    )
    if result.returncode or result.stdout.split()[:2] != public.read_bytes().split()[:2]:
        raise PayloadError("A dedicated Home Assistant SSH key does not match its public key.")


def capture_payload(repo, source_state, module_access, known_hosts, key, destination, age, keygen):
    """Write and independently restore a versioned bundle in private storage."""
    source_state = outside(source_state, repo)
    module_access = outside(module_access, repo)
    check_key(key)
    if os.path.lexists(destination):
        raise PayloadError("The bootstrap bundle destination already exists.")
    destination = outside(destination, repo)
    parent = destination.parent
    parent_info = parent.lstat()
    if not stat.S_ISDIR(parent_info.st_mode) or parent_info.st_uid != os.getuid() or parent_info.st_mode & 0o077:
        raise PayloadError("Use an existing owner-only directory for the encrypted bootstrap bundle.")
    recipient = subprocess.check_output([keygen, "-y", key], stderr=subprocess.DEVNULL, timeout=15).decode().strip()
    sites, modules = _targets(repo)
    roots, _ = _layout(repo)
    with tempfile.TemporaryDirectory(prefix="bootstrap-capture-", dir=parent) as temporary:
        temporary = Path(temporary)
        tree = temporary / "tree"
        _copy_input(source_state / "tree" / AUTOMATIONS, tree / AUTOMATIONS, limit=MAX_AUTOMATIONS_BYTES)
        for identity, hostname in sites.values():
            _copy_input(source_state / "tree" / identity, tree / identity, limit=MAX_KEY_BYTES, secret=True)
            public = identity.with_name(identity.name + ".pub")
            _copy_input(source_state / "tree" / public, tree / public, limit=MAX_KEY_BYTES)
            _check_pair(tree / identity, tree / public)
            _write_input(tree / identity.with_name("known_hosts"), _known_hosts(known_hosts, hostname))
        for module in modules:
            _copy_input(module_access / module, tree / MODULE_ACCESS / module, limit=MAX_KEY_BYTES, secret=True)
        forgejo_pins = _known_hosts(module_access / "known_hosts", f"[{FORGEJO_HOST}]:{FORGEJO_PORT}")
        _write_input(tree / MODULE_ACCESS / "known_hosts", forgejo_pins)

        manifest = {"schema": 1, "roots": sorted(roots), "source_checkout": str(repo),
                    "source_state": str(source_state), "recipient": recipient}
        frozen = records(tree)
        envelope = {"manifest": manifest, "files": frozen}
        _verify_envelope(repo, envelope)
        bundle = temporary / "bootstrap.tar.gz.age"
        seal_archive(tree, envelope, bundle, age, recipient)
        if bundle.stat().st_size > MAX_CIPHERTEXT_BYTES:
            raise PayloadError("Encrypted bootstrap bundle exceeds the download size limit.")
        restored = restore_payload(repo, bundle, key, temporary / "restored", age)
        if records(restored / "tree") != frozen:
            raise PayloadError("The verified bootstrap restore differs from the captured inputs.")
        try:
            os.link(bundle, destination)
        except FileExistsError:
            raise PayloadError("The bootstrap bundle destination already exists.") from None
    return destination
