"""Preview and deploy the only repository-owned Home Assistant file at Lehigh."""
from __future__ import annotations

import argparse
import base64
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import stat
import subprocess
import tempfile

import yaml

from config import ROOT, SiteError, context, ha_ssh_trust_options, require_ha, require_identity

CONFIG_ROOT = Path("sites/lehigh/home-assistant")
PACKAGE = Path("packages/smarthome.yaml")
BOOTSTRAP = Path("configuration.yaml")
INCLUDE = "!include packages/smarthome.yaml"
REMOTE = Path(__file__).with_name("lehigh-deploy-remote.sh")
MAX_YAML = 1024 * 1024
VERSION = re.compile(r"[0-9]{4}\.[0-9]{1,2}\.[0-9]{1,2}")
SHA256 = re.compile(r"[0-9a-f]{64}")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def regular_bytes(path, limit=MAX_YAML):
    with open(path, "rb", opener=no_symlinks) as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            raise SiteError("Expected a bounded, regular configuration file")
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise SiteError("Configuration changed while reading")
    return data


def no_symlinks(path, flags):
    return os.open(path, flags | os.O_NOFOLLOW | os.O_NONBLOCK)


def review_source(ctx):
    configured = Path(ctx["ha_config_root"])
    source = configured / PACKAGE
    if configured != ROOT / CONFIG_ROOT or source.resolve(strict=True) != source:
        raise SiteError("Lehigh source is outside its reviewed package path or contains a symlink")
    data = regular_bytes(source)
    node = yaml.compose(data, Loader=yaml.SafeLoader)
    mapping(node)
    return source, data, bool(node.value)


def mapping(node):
    if not isinstance(node, yaml.MappingNode) or node.tag != "tag:yaml.org,2002:map":
        raise SiteError("Expected an ordinary YAML mapping for the Lehigh package or bootstrap")
    entries = {}
    for key, value in node.value:
        if not isinstance(key, yaml.ScalarNode) or key.tag != "tag:yaml.org,2002:str" or key.value in entries:
            raise SiteError("Ambiguous or duplicate keys in the Lehigh package or bootstrap")
        entries[key.value] = (key, value)
    return entries


def add_entry(text, node, lines, inline):
    if node.flow_style:
        offset = node.end_mark.index - 1
        separator = ", " if node.value else ""
        if text[offset] != "}" or text[:offset].rstrip().endswith(","):
            raise SiteError("Ambiguous flow mapping for the Lehigh bootstrap")
        return text[:offset] + separator + inline + text[offset:]
    indentation = node.value[0][0].start_mark.column
    ending = "\r\n" if "\r\n" in text else "\n"
    offset = node.end_mark.index
    if offset == len(text) and text and not text.endswith("\n"):
        text += ending
        offset = len(text)
    else:
        offset = text.rfind("\n", 0, offset) + 1
    inserted = ending.join(" " * indentation + line for line in lines) + ending
    return text[:offset] + inserted + text[offset:]


def child_mapping(item):
    key, value = item
    entries = mapping(value)
    if value.start_mark.index < key.end_mark.index:
        raise SiteError("An indirect Home Assistant mapping needs an explicit review")
    return value, entries


def bootstrap_candidate(data):
    text = data.decode("utf-8")
    root = yaml.compose(text, Loader=yaml.SafeLoader)
    entries = mapping(root)
    home = entries.get("homeassistant")
    include_line = "smarthome: " + INCLUDE
    if home is None:
        result = add_entry(text, root, ["homeassistant:", "  packages:", "    " + include_line],
                           "homeassistant: {packages: {" + include_line + "}}")
    else:
        # An alias elsewhere can observe changes to an anchored mapping here.
        if any(isinstance(token, (yaml.AnchorToken, yaml.AliasToken))
               for token in yaml.scan(text, Loader=yaml.SafeLoader)):
            raise SiteError("An anchored Home Assistant mapping needs an explicit review")
        home_node, home_entries = child_mapping(home)
        packages = home_entries.get("packages")
        if packages is None:
            result = add_entry(text, home_node, ["packages:", "  " + include_line],
                               "packages: {" + include_line + "}")
        else:
            packages_node, package_entries = child_mapping(packages)
            prior = package_entries.get("smarthome")
            if prior is not None:
                _, value = prior
                if (isinstance(value, yaml.ScalarNode) and value.tag == "!include"
                        and value.value == PACKAGE.as_posix()):
                    return data
                raise SiteError("The existing smarthome package entry conflicts with the reviewed include")
            result = add_entry(text, packages_node, [include_line], include_line)
    reviewed = mapping(yaml.compose(result, Loader=yaml.SafeLoader))
    _, reviewed_home = child_mapping(reviewed["homeassistant"])
    _, reviewed_packages = child_mapping(reviewed_home["packages"])
    _, included = reviewed_packages["smarthome"]
    if not isinstance(included, yaml.ScalarNode) or (included.tag, included.value) != ("!include", PACKAGE.as_posix()):
        raise SiteError("The Lehigh include did not resolve to the reviewed mapping")
    return result.encode("utf-8")


@dataclass(frozen=True)
class Snapshot:
    version: str
    dependencies: str
    bootstrap: bytes
    package: bytes | None

    @classmethod
    def from_wire(cls, payload):
        fields = json.loads(payload)
        bootstrap = base64.b64decode(fields["bootstrap"], validate=True)
        package = None if fields["package_hash"] == "absent" else base64.b64decode(fields["package"], validate=True)
        if (not VERSION.fullmatch(fields["version"]) or not SHA256.fullmatch(fields["dependencies"])
                or digest(bootstrap) != fields["bootstrap_hash"]
                or (package is not None and digest(package) != fields["package_hash"])
                or len(bootstrap) > MAX_YAML or (package is not None and len(package) > MAX_YAML)):
            raise SiteError("Lehigh configuration snapshot failed verification")
        return cls(fields["version"], fields["dependencies"], bootstrap, package)

    @property
    def old_package_hash(self):
        return "absent" if self.package is None else digest(self.package)


@dataclass(frozen=True)
class Candidate:
    snapshot: Snapshot
    bootstrap: bytes
    package: bytes

    @property
    def changed(self):
        return self.snapshot.bootstrap != self.bootstrap or self.snapshot.package != self.package

    @property
    def inputs(self):
        return {
            "site": "lehigh", "core": self.snapshot.version,
            "dependencies_sha256": self.snapshot.dependencies,
            "starting_bootstrap_sha256": digest(self.snapshot.bootstrap),
            "starting_package_sha256": self.snapshot.old_package_hash,
            "bootstrap_sha256": digest(self.bootstrap), "package_sha256": digest(self.package),
        }

    @property
    def identifier(self):
        return digest(json.dumps(self.inputs, sort_keys=True).encode())

    def preview(self, verbose):
        if not self.changed:
            print("Lehigh package and include are current.")
            return
        if self.package != self.snapshot.package:
            print(f"Lehigh /config/{PACKAGE} candidate SHA-256 {digest(self.package)}")
        if self.bootstrap != self.snapshot.bootstrap:
            print(f"Add homeassistant.packages.smarthome: {INCLUDE} to /config/{BOOTSTRAP}")
        if verbose:
            print(f"Matching Core {self.snapshot.version}")
            print(f"Starting dependency SHA-256 {self.snapshot.dependencies}")
        print(f"Lehigh candidate {self.identifier}")

    def apply(self, ssh, archive, archive_hash):
        bootstrap = base64.b64encode(self.bootstrap)
        package = base64.b64encode(self.package)
        payload = b"\n".join((bootstrap, package, b""))
        result = ssh("apply", self.snapshot.version, self.snapshot.dependencies,
                     digest(self.snapshot.bootstrap), self.snapshot.old_package_hash,
                     digest(self.bootstrap), digest(self.package), archive.name, archive_hash,
                     payload=payload)
        if result.strip() != b"applied":
            raise SiteError("Lehigh did not confirm the transaction")


def receipt_path(ctx, candidate):
    directory = Path(ctx["private_root"]) / "deployments"
    if directory.exists() and (directory.resolve() != directory or directory.stat().st_mode & 0o077
                               or directory.stat().st_uid != os.getuid()):
        raise SiteError("Lehigh deployment receipts must be in an owner-only directory")
    return directory / (candidate.identifier + ".json")


def backup_checksum(ctx, archive):
    if (not archive.is_absolute() or not archive.is_relative_to(Path(ctx["backup_root"]))
            or archive.resolve(strict=True) != archive or not archive.is_file() or archive.suffix != ".tar"):
        raise SiteError("Use the local archive inside the selected Lehigh backup directory")
    with open(archive, "rb", opener=no_symlinks) as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_receipt(ctx, candidate, archive, checksum):
    receipt = receipt_path(ctx, candidate)
    receipt.parent.mkdir(mode=0o700, exist_ok=True)
    receipt = receipt_path(ctx, candidate)
    data = {"candidate": candidate.identifier, "inputs": candidate.inputs,
            "archive": str(archive), "archive_sha256": checksum}
    temporary = tempfile.NamedTemporaryFile(mode="w", prefix=".validated-", dir=receipt.parent, delete=False)
    try:
        with temporary:
            json.dump(data, temporary, indent=2)
            temporary.write("\n")
        Path(temporary.name).replace(receipt)
    finally:
        Path(temporary.name).unlink(missing_ok=True)
    return receipt


def validated_archive(ctx, candidate):
    receipt = receipt_path(ctx, candidate)
    if not receipt.is_file():
        raise SiteError("Run SITE=lehigh just lehigh-deploy-validate with the fresh protected archive before applying")
    if receipt.is_symlink() or receipt.stat().st_mode & 0o077 or receipt.stat().st_uid != os.getuid():
        raise SiteError("Unsafe Lehigh validation receipt")
    data = json.loads(regular_bytes(receipt, 16384))
    if data["candidate"] != candidate.identifier or data["inputs"] != candidate.inputs:
        raise SiteError("The validation receipt belongs to a different Lehigh candidate")
    archive = Path(data["archive"])
    checksum = backup_checksum(ctx, archive)
    if checksum != data["archive_sha256"]:
        raise SiteError("The authenticated Lehigh archive changed after validation")
    return archive, checksum


def connection(ctx, env=os.environ):
    if ctx["site"] != "lehigh":
        raise SiteError("This deploy driver requires SITE=lehigh")
    require_ha(ctx)
    overrides = {
        "HA_HOST": {ctx["ha_hostname"]},
        "HA_PORT": {"22"},
        "HA_USER": {"root"},
        "HASS_HOST": {ctx["ha_host"], "root@homeassistant.local"},
        "HASS_SERVER": {ctx["ha_server"], "http://homeassistant.local:8123"},
        "HASS_CONFIG_REMOTE": {ctx["ha_host"]},
        "HASS_CONFIG_REMOTE_DIR": {"/config"},
        "HASS_CONFIG_TMP_DIR": set(),
        "HA_SSH_ARGS": set(),
        "HA_RSYNC_SHELL": set(),
    }
    for variable, allowed in overrides.items():
        if env.get(variable) and env[variable] not in allowed:
            raise SiteError(f"{variable} conflicts with SITE=lehigh")
    key = require_identity(ctx, env.get("HASS_SSH_IDENTITY"))
    if not key.is_file():
        raise SiteError("Dedicated Lehigh key missing. Run SITE=lehigh just ha-ssh-key-create and ask Ryan to enroll it.")
    if key.resolve(strict=True) != key or key.stat().st_mode & 0o077:
        raise SiteError("Lehigh requires its dedicated owner-only identity at the registered path")
    return key


def ssh_transport(ctx, key):
    script = REMOTE.read_text()
    # Ignore ambient HA tokens, SSH agents and user SSH configuration.
    environment = {name: os.environ[name] for name in ("PATH", "HOME", "LANG", "LC_ALL") if name in os.environ}

    def ssh(action, *args, payload=b""):
        trust = ha_ssh_trust_options(ctx) or ["-F", "/dev/null", "-o", "StrictHostKeyChecking=yes"]
        require_ha(ctx, resolve=True)
        command = shlex.join(["bash", "-c", script, "lehigh-deploy", action, *args])
        result = subprocess.run(
            ["ssh", *trust, "-i", str(key), "-o", "IdentitiesOnly=yes", "-o", "IdentityAgent=none",
             "-o", "BatchMode=yes", "-o", "ConnectTimeout=8",
             "-o", "ServerAliveInterval=10", "-o", "ServerAliveCountMax=3", ctx["ha_host"], command],
            input=payload, capture_output=True, env=environment, timeout=600,
        )
        if result.returncode:
            error = result.stderr.decode(errors="replace")
            if "Permission denied" in error:
                raise SiteError("Lehigh dedicated SSH authentication failed. Ask Ryan to rerun SITE=lehigh just ha-ssh-key-copy.")
            if "Could not resolve hostname" in error:
                raise SiteError("The registered Lehigh SSH hostname did not resolve")
            if "rollback requires intervention" in error:
                raise SiteError("Lehigh rollback needs intervention. The managed-file recovery copy is retained on the host.")
            if "restored managed files" in error:
                raise SiteError("Lehigh deployment failed and restored the managed files")
            for message in ("Another Lehigh config deployment is active", "Lehigh inputs changed",
                            "Lehigh baseline is unhealthy", "Linked configuration path refused",
                            "A previous Lehigh deployment requires recovery"):
                if message in error:
                    raise SiteError(message)
            raise SiteError(f"Lehigh {action} failed. Host and configuration diagnostics are private.")
        return result.stdout

    return ssh


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["normal", "verbose", "dry-run", "dry-run-verbose", "validate"])
    args = parser.parse_args()
    ctx = context(explicit=args.mode in {"normal", "verbose"})
    key = connection(ctx)
    source, package, nonempty = review_source(ctx)
    ssh = ssh_transport(ctx, key)
    snapshot = Snapshot.from_wire(ssh("snapshot"))
    bootstrap = bootstrap_candidate(snapshot.bootstrap)
    candidate = Candidate(snapshot, bootstrap, package)
    candidate.preview(args.mode.endswith("verbose"))
    if args.mode.startswith("dry-run") or not candidate.changed:
        return
    if snapshot.package is None and not nonempty:
        raise SiteError("The first Lehigh deployment requires the reviewed pilot package")
    if args.mode == "validate":
        backup = os.environ.get("LEHIGH_DEPLOY_BACKUP")
        if not backup:
            raise SiteError("Set LEHIGH_DEPLOY_BACKUP to the fresh protected Lehigh HA archive")
        from lehigh_backup import validate_backup

        archive = Path(backup).expanduser()
        archive_hash = validate_backup(ctx, ssh, archive, candidate)
        if review_source(ctx)[0:2] != (source, package) or Snapshot.from_wire(ssh("snapshot")) != snapshot:
            raise SiteError("The repository or Lehigh configuration changed during validation")
        receipt = write_receipt(ctx, candidate, archive, archive_hash)
        print(f"Isolated matching-Core validation passed. Private receipt {receipt}")
        return
    if os.environ.get("LEHIGH_DEPLOY_APPROVAL") != candidate.identifier:
        raise SiteError("Set LEHIGH_DEPLOY_APPROVAL to the reviewed candidate from the dry run")
    archive, archive_hash = validated_archive(ctx, candidate)
    if review_source(ctx)[0:2] != (source, package):
        raise SiteError("The repository package changed during validation")
    candidate.apply(ssh, archive, archive_hash)
    print("Lehigh package applied. Supervisor check and post-restart baseline passed.")


if __name__ == "__main__":
    try:
        main()
    except SiteError as error:
        raise SystemExit(f"Lehigh deployment: {error}") from None
    except (OSError, ValueError, KeyError, TypeError, yaml.YAMLError, subprocess.SubprocessError) as error:
        raise SystemExit(f"Lehigh deployment: {type(error).__name__}. Configuration and credential details suppressed.") from None
