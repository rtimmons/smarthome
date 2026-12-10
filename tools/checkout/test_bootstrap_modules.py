"""Exercise private module bootstrap with local Git objects and synthetic SSH."""

import concurrent.futures
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from bootstrap_modules import ModuleError, materialize_modules


MODULES = ("printer", "usenet-infra", "identity-infra")
ENDPOINT = "ssh://git@git-ssh.home.arpa:2222/ryan"
FIXTURE_SSH = """#!/usr/bin/env python3
import json
import os
from pathlib import Path, PurePosixPath
import shlex
import sys

root = Path(os.environ["SMARTHOME_MODULE_TEST_ROOT"])
args = sys.argv[1:]
command, repo = shlex.split(args[-1])
name = PurePosixPath(repo).stem
assert command == "git-upload-pack"
with (root / "calls.jsonl").open("a") as log:
    log.write(json.dumps({
        "name": name,
        "args": args,
        "environment": {
            key: value
            for key, value in os.environ.items()
            if key.startswith(("SSH_", "GIT_CONFIG", "GIT_TRACE", "GIT_TERMINAL"))
        },
    }) + "\\n")
if (root / ("fail-" + name)).exists():
    print("synthetic private diagnostics", file=sys.stderr)
    sys.exit(1)
git = os.environ["SMARTHOME_MODULE_TEST_GIT"]
os.execv(git, [git, "upload-pack", str(root / "sources" / name)])
"""


class BootstrapModuleTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="bootstrap-modules-test-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.repo = self.root / "workspace"
        self.repo.mkdir()
        self.origins = {
            name: f"{ENDPOINT}/{name}.git"
            for name in MODULES
        }
        self.declaration = self.repo / "workspace-modules"
        self.declaration.write_text(
            "".join(f"{name} {origin}\n" for name, origin in self.origins.items())
        )
        self.access = self.root / "recovered access"
        self.access.mkdir(mode=0o700)
        self.pin = self.access / "known_hosts"
        self.pin.write_text("[git-ssh.home.arpa]:2222 ssh-rsa synthetic-host-pin\n")
        self.pin.chmod(0o600)

        for name in MODULES:
            source = self.root / "sources" / name
            source.mkdir(parents=True)
            self.git(source, "init", "-q")
            (source / "Justfile").write_text('default:\n    @echo "synthetic module"\n')
            self.git(source, "add", "Justfile")
            self.git(source, "-c", "commit.gpgsign=false", "commit", "-qm", "Synthetic module")
            key = self.access / name
            key.write_bytes(b"synthetic key fixture\n")
            key.chmod(0o600)

        self.git_binary = shutil.which("git")
        fake_bin = self.root / "bin"
        fake_bin.mkdir()
        fake_ssh = fake_bin / "ssh"
        fake_ssh.write_text(FIXTURE_SSH)
        fake_ssh.chmod(0o700)
        self.fake_env = {
            "PATH": f"{fake_bin}{os.pathsep}{os.environ['PATH']}",
            "SMARTHOME_MODULE_TEST_ROOT": str(self.root),
            "SMARTHOME_MODULE_TEST_GIT": self.git_binary,
            "SSH_AUTH_SOCK": "synthetic-ambient-agent",
            "SSH_ASKPASS": "synthetic-ambient-askpass",
            "GIT_DIR": "synthetic-ambient-git-dir",
            "GIT_SSH_COMMAND": "synthetic-ambient-command",
            "GIT_CONFIG_COUNT": "1",
            "GIT_CONFIG_KEY_0": f"url.file:///{self.root}/.insteadOf",
            "GIT_CONFIG_VALUE_0": "ssh://",
            "GIT_TRACE": "1",
        }

    def git(self, path, *args):
        result = subprocess.run(
            [
                "git", "-C", str(path),
                "-c", "user.name=Fixture",
                "-c", "user.email=fixture@example.invalid",
                "-c", f"core.hooksPath={os.devnull}",
                *args,
            ],
            text=True,
            capture_output=True,
            check=True,
        )
        return result.stdout

    def calls(self):
        log = self.root / "calls.jsonl"
        return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []

    def materialize(self, access=None):
        with mock.patch.dict(os.environ, self.fake_env):
            materialize_modules(self.repo, self.access if access is None else access)

    def test_clones_all_modules_with_independent_keys_and_no_ambient_auth(self):
        self.materialize()
        self.assertEqual([call["name"] for call in self.calls()], list(MODULES))
        for call in self.calls():
            name = call["name"]
            self.assertTrue((self.repo / name / "Justfile").is_file())
            self.assertEqual(
                self.git(self.repo / name, "config", "--local", "--get", "remote.origin.url").strip(),
                self.origins[name],
            )
            args = call["args"]
            self.assertEqual(args[args.index("-F") + 1], os.devnull)
            self.assertIn(f'IdentityFile="{self.access / name}"', args)
            self.assertEqual(args[args.index("-p") + 1], "2222")
            self.assertIn("git@git-ssh.home.arpa", args)
            self.assertIn("BatchMode=yes", args)
            self.assertIn("IdentitiesOnly=yes", args)
            self.assertIn("IdentityAgent=none", args)
            self.assertIn("StrictHostKeyChecking=yes", args)
            self.assertIn("UpdateHostKeys=no", args)
            self.assertIn(f"GlobalKnownHostsFile={os.devnull}", args)
            self.assertIn(f'UserKnownHostsFile="{self.pin}"', args)
            self.assertEqual(
                call["environment"],
                {
                    "SSH_ASKPASS_REQUIRE": "never",
                    "GIT_CONFIG_NOSYSTEM": "1",
                    "GIT_CONFIG_GLOBAL": os.devnull,
                    "GIT_TERMINAL_PROMPT": "0",
                },
            )

    def test_retry_preserves_completed_module_and_staged_work(self):
        failure = self.root / "fail-usenet-infra"
        failure.touch()
        with self.assertRaisesRegex(ModuleError, "^Read-only Forgejo clone failed for usenet-infra\\.$"):
            self.materialize()
        printer = self.repo / "printer"
        self.assertTrue(printer.is_dir())
        self.assertFalse((self.repo / "usenet-infra").exists())
        self.assertFalse(list(self.repo.glob(".smarthome-module-*")))
        draft = "synthetic staged local draft\n"
        (printer / "Justfile").write_text(draft)
        self.git(printer, "add", "Justfile")
        failure.unlink()

        self.materialize()
        self.assertEqual(self.git(printer, "show", ":Justfile"), draft)
        self.assertEqual(
            [call["name"] for call in self.calls()],
            ["printer", "usenet-infra", "usenet-infra", "identity-infra"],
        )
        self.materialize(access=self.root / "missing")
        self.assertEqual(len(self.calls()), 4)

    def test_refuses_an_existing_checkout_with_a_different_origin(self):
        identity = self.repo / "identity-infra"
        identity.mkdir()
        self.git(identity, "init", "-q")
        self.git(identity, "remote", "add", "origin", self.origins["printer"])
        (identity / "Justfile").write_text("synthetic local work")
        with self.assertRaisesRegex(ModuleError, r"Existing identity-infra path"):
            self.materialize()
        self.assertEqual(self.calls(), [])
        self.assertEqual((identity / "Justfile").read_text(), "synthetic local work")

    def test_refuses_existing_directory_file_and_symlink_without_cloning(self):
        target = self.repo / "printer"
        with self.subTest("directory"):
            target.mkdir()
            with self.assertRaisesRegex(ModuleError, r"Existing printer path"):
                self.materialize()
            target.rmdir()
        with self.subTest("file"):
            target.write_text("synthetic local data")
            with self.assertRaisesRegex(ModuleError, r"Existing printer path"):
                self.materialize()
            target.unlink()
        with self.subTest("dangling symlink"):
            target.symlink_to(self.root / "absent")
            with self.assertRaisesRegex(ModuleError, r"Existing printer path"):
                self.materialize()
        self.assertEqual(self.calls(), [])

    def test_rejects_module_redirection_before_cloning(self):
        self.declaration.write_text(
            self.declaration.read_text().replace(":2222", ":22")
        )
        with self.assertRaisesRegex(ModuleError, r"Unexpected workspace module origin"):
            self.materialize()
        self.assertEqual(self.calls(), [])

    def test_rejects_wildcard_pin_and_shared_or_symlinked_keys(self):
        key = self.access / "identity-infra"
        with self.subTest("wildcard pin"):
            self.pin.write_text("* ssh-rsa synthetic-host-pin\n")
            with self.assertRaisesRegex(ModuleError, r"exact SSH endpoint"):
                self.materialize()
            self.pin.write_text("[git-ssh.home.arpa]:2222 ssh-rsa synthetic-host-pin\n")
        with self.subTest("shared key"):
            key.chmod(0o644)
            with self.assertRaisesRegex(ModuleError, r"identity-infra.*owner-only"):
                self.materialize()
            key.unlink()
        with self.subTest("symlinked key"):
            key.symlink_to(self.access / "printer")
            with self.assertRaisesRegex(ModuleError, r"identity-infra.*owner-only"):
                self.materialize()
        self.assertEqual(self.calls(), [])

    def test_concurrent_calls_wait_and_reuse_existing_checkouts(self):
        with mock.patch.dict(os.environ, self.fake_env):
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
                futures = [
                    executor.submit(materialize_modules, self.repo, self.access)
                    for _ in range(2)
                ]
                for future in futures:
                    future.result(timeout=20)

        self.assertEqual([call["name"] for call in self.calls()], list(MODULES))
