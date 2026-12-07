"""Validate a protected Lehigh backup and the exact candidate on isolated Core."""
from __future__ import annotations

import hashlib
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import tarfile
import tempfile

from securetar import SecureTarArchive, SecureTarError

from config import ROOT, SiteError
from lehigh_deploy import BOOTSTRAP, PACKAGE, backup_checksum, digest

REGISTRIES = {
    ".storage/core.config_entries",
    ".storage/core.entity_registry",
    ".storage/core.device_registry",
}


def authenticate_password(ctx, archive):
    spec = spec_from_file_location("checkout_state", ROOT / "tools/checkout/state.py")
    state = module_from_spec(spec)
    spec.loader.exec_module(state)
    envelope = Path(ctx["private_root"]) / "recovery/native-backup-keys" / (archive.stem + ".age")
    if not envelope.is_file() or envelope.resolve() != envelope:
        raise SiteError("The selected Lehigh backup needs its separate age password envelope")
    key = Path(os.environ.get("SMARTHOME_RECOVERY_KEY", Path.home() / ".config/smarthome/recovery.agekey")).expanduser()
    try:
        state.check_key(key)
        age, _ = state.age_tools()
        result = subprocess.run([str(age), "-d", "-i", str(key), str(envelope)],
                                capture_output=True, check=True, timeout=30)
    except (state.StateError, subprocess.SubprocessError, OSError):
        raise SiteError("Could not authenticate the Lehigh backup password envelope") from None
    return result.stdout.decode().rstrip("\r\n")


def dependency(relative):
    name = relative.as_posix()
    return ("__pycache__" not in relative.parts and relative.parts[0] != "deps"
            and not relative.parts[0].startswith(".smarthome-deploy.")
            and (relative.suffix in {".yaml", ".yml"}
                 or relative.parts[0] in {"custom_components", "themes"} or name in REGISTRIES))


def unpack_config(archive_path, password, staging, version):
    # Authenticate before interpreting anything in the inner archive. Only a
    # local Home Assistant-only backup can supply the independent test tree.
    with SecureTarArchive(archive_path, "r", password=password) as archive:
        members = archive.tar.getmembers()
        if (len(members) != 2 or {member.name for member in members} != {"./backup.json", "homeassistant.tar.gz"}
                or not all(member.isfile() for member in members)):
            raise SiteError("Expected a protected Home Assistant-only partial archive")
        metadata = json.load(archive.tar.extractfile("./backup.json"))
        if not (metadata["type"] == "partial" and metadata["protected"] and not metadata["addons"]
                and not metadata["folders"] and metadata["homeassistant"]["exclude_database"]
                and metadata["homeassistant"]["version"] == version):
            raise SiteError("Backup metadata does not match the reviewed Lehigh Core and component selection")
        inner = archive.tar.getmember("homeassistant.tar.gz")
        if not archive.validate(inner):
            raise SiteError("Protected Lehigh archive failed authentication")

        hashes = []
        seen = set()
        total = 0
        with archive.extract_tar(inner) as contents, tarfile.open(fileobj=contents, mode="r|gz") as configs:
            for member in configs:
                path = PurePosixPath(member.name)
                if (path.is_absolute() or ".." in path.parts
                        or "\n" in member.name or "\r" in member.name or "\\" in member.name):
                    raise SiteError("Unsafe configuration path in Lehigh backup")
                if member.isdir():
                    continue
                relative = PurePosixPath(*path.parts[1:]) if path.parts[:1] == ("data",) else path
                if not member.isfile() or not relative.parts:
                    raise SiteError("Linked or special configuration file in Lehigh backup")
                if relative in seen or relative.name.startswith("home-assistant_v2.db"):
                    raise SiteError("Duplicate configuration file or database in Lehigh backup")
                seen.add(relative)
                total += member.size
                if total > 512 * 1024 ** 2:
                    raise SiteError("Lehigh backup exceeds the isolated validation size limit")

                destination = staging / relative
                destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                with configs.extractfile(member) as content, destination.open("xb") as output:
                    shutil.copyfileobj(content, output)
                if dependency(relative):
                    with destination.open("rb") as content:
                        checksum = hashlib.file_digest(content, "sha256").hexdigest()
                    name = str(relative)
                    hashes.append(f"{checksum}  ./{name}\n".encode())
                    if name in REGISTRIES and not isinstance(json.loads(destination.read_bytes())["data"], dict):
                        raise SiteError("Invalid Lehigh configuration registry in backup")
        if not REGISTRIES.issubset({str(path) for path in seen}):
            raise SiteError("Lehigh backup is missing native configuration registries")
        return digest(b"".join(sorted(hashes)))


def verify_on_core(staging, version):
    runtime = shutil.which("podman") or shutil.which("docker")
    if runtime is None:
        raise SiteError("Podman or Docker is required for isolated matching-Core validation")
    image = f"ghcr.io/home-assistant/home-assistant:{version}"
    # Make no device connections. The only writable mount is the temporary
    # private restore, and Core/check output may contain configuration values.
    core_check = (
        'test "$(python3 -c \'from importlib.metadata import version; print(version("homeassistant"))\')" = "$1"'
        ' && exec python3 -m homeassistant --script check_config --config /config --fail-on-warnings'
    )
    result = subprocess.run([
        runtime, "run", "--rm", "--network", "none", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
        "--volume", f"{staging}:/config:rw", "--entrypoint", "/bin/sh", image, "-ec", core_check, "lehigh-check", version,
    ], capture_output=True, timeout=600)
    if result.returncode:
        raise SiteError("Isolated matching-Core validation did not pass. No remote configuration was changed.")


def validate_backup(ctx, ssh, archive, candidate):
    checksum = backup_checksum(ctx, archive)
    if ssh("backup-hash", archive.name).strip() != checksum.encode():
        raise SiteError("The off-host Lehigh backup differs from the host archive")
    password = authenticate_password(ctx, archive)

    with tempfile.TemporaryDirectory(prefix=".lehigh-core-check-", dir=ctx["private_root"]) as directory:
        staging = Path(directory)
        try:
            dependencies = unpack_config(archive, password, staging, candidate.snapshot.version)
        except (SecureTarError, tarfile.TarError, ValueError, OSError, KeyError, TypeError):
            raise SiteError("Lehigh backup authentication or isolated restore failed") from None
        if dependencies != candidate.snapshot.dependencies:
            raise SiteError("The protected Lehigh backup does not match the starting configuration")
        if backup_checksum(ctx, archive) != checksum:
            raise SiteError("The off-host Lehigh backup changed during verification")
        (staging / BOOTSTRAP).write_bytes(candidate.bootstrap)
        (staging / PACKAGE).parent.mkdir(mode=0o700, exist_ok=True)
        (staging / PACKAGE).write_bytes(candidate.package)
        verify_on_core(staging, candidate.snapshot.version)
    return checksum
