"""Exercise Lehigh's bootstrap merge and target shell with a disposable config."""
from __future__ import annotations

import fcntl
import hashlib
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest

from config import SiteError
from lehigh_deploy import (BOOTSTRAP, INCLUDE, PACKAGE, REMOTE, Candidate, Snapshot,
                           bootstrap_candidate, digest, validated_archive, write_receipt)


class BootstrapTests(unittest.TestCase):
    def test_add_and_preserve_comments_and_existing_includes(self):
        examples = (
            (b"# initial\r\ndefault_config:\r\n", b"homeassistant:\r\n  packages:\r\n    smarthome: "),
            (b"homeassistant:\n  name: Cabin\nscene: !include scenes.yaml\n", b"  packages:\n    smarthome: "),
            (b"homeassistant:\n  packages:\n    existing: !include existing.yaml\n# trailing\nscene: !include scenes.yaml\n",
             b"    smarthome: "),
            (b"homeassistant: {name: Cabin, packages: {existing: !include existing.yaml}}\n", b", smarthome: "),
        )
        for before, prefix in examples:
            with self.subTest(before=before):
                after = bootstrap_candidate(before)
                self.assertIn(prefix + INCLUDE.encode(), after)
                self.assertEqual(bootstrap_candidate(after), after)
                if before.endswith(b"scenes.yaml\n"):
                    self.assertTrue(after.endswith(b"scene: !include scenes.yaml\n"))
        self.assertIn(b"# trailing\n", bootstrap_candidate(examples[2][0]))

    def test_refuse_conflicting_and_indirect_bootstrap(self):
        for before in (
            b"homeassistant:\n  packages: !include_dir_named packages\n",
            b"homeassistant:\n  packages:\n    smarthome: !include elsewhere.yaml\n",
            b"homeassistant:\n  packages: {}\n  packages: {}\n",
            b"shared: &shared {packages: {}}\nhomeassistant: *shared\n",
        ):
            with self.subTest(before=before):
                with self.assertRaises(SiteError):
                    bootstrap_candidate(before)


class ValidationReceiptTests(unittest.TestCase):
    def test_receipt_binds_backup_and_candidate_without_opening_the_recovery_key(self):
        with tempfile.TemporaryDirectory() as temporary:
            private = Path(temporary).resolve()
            backups = private / "backups"
            backups.mkdir()
            archive = backups / "fixture.tar"
            archive.write_bytes(b"one protected backup fixture")
            ctx = {"private_root": str(private), "backup_root": str(backups)}
            snapshot = Snapshot("2026.10.4", "0" * 64, b"default_config:\n", None)
            candidate = Candidate(snapshot, bootstrap_candidate(snapshot.bootstrap), b"{}\n")
            checksum = digest(archive.read_bytes())
            with self.assertRaisesRegex(SiteError, "before applying"):
                validated_archive(ctx, candidate)
            receipt = write_receipt(ctx, candidate, archive, checksum)
            self.assertEqual(validated_archive(ctx, candidate), (archive, checksum))
            other = Candidate(snapshot, candidate.bootstrap, b"input_boolean: {}\n")
            other_receipt = receipt.with_name(other.identifier + ".json")
            shutil.copy2(receipt, other_receipt)
            with self.assertRaisesRegex(SiteError, "different Lehigh candidate"):
                validated_archive(ctx, other)
            archive.write_bytes(b"different backup")
            with self.assertRaisesRegex(SiteError, "changed after validation"):
                validated_archive(ctx, candidate)


class TargetTransactionTests(unittest.TestCase):
    def setUp(self):
        if not shutil.which("jq") or not shutil.which("sha256sum"):
            self.skipTest("jq and sha256sum are required to exercise the target shell")
        directory = tempfile.TemporaryDirectory(prefix="lehigh-transaction-")
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.config = self.root / "config"
        self.config.mkdir()
        self.backups = self.root / "backup"
        self.backups.mkdir()
        self.archive = self.backups / "synthetic.tar"
        self.archive.write_bytes(b"synthetic verified backup bytes")
        self.boot = self.config / BOOTSTRAP
        self.boot.write_text("default_config:\n# preserve this comment\n")
        (self.config / "automations.yaml").write_text("[]\n")
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.events = self.root / "ha-calls"
        self.script = (REMOTE.read_text()
                       .replace("config=/config\n", "config=" + shlex.quote(str(self.config)) + "\n", 1)
                       .replace("backups=/backup\n", "backups=" + shlex.quote(str(self.backups)) + "\n", 1))
        self.stub("ha", """#!/bin/bash
echo "$*" >> "$HA_FIXTURE_EVENTS"
case "$2" in
  info) printf '%s\n' '{"data":{"version":"2026.10.4","port":80}}' ;;
  stats) printf '%s\n' '{"result":"ok"}' ;;
  check) test "${HA_FIXTURE_BAD_CONFIG:-}" != 1 ;;
  restart)
    if [[ "${HA_FIXTURE_RESTART_FAIL:-}" == 1 ]] &&
       [[ $(grep -c '^core restart$' "$HA_FIXTURE_EVENTS") == 1 ]]; then
      exit 1
    fi
    ;;
esac
""")
        self.stub("curl", """#!/bin/bash
printf '401'
""")
        self.stub("mv", f"#!{sys.executable}\nimport os, sys\nos.replace(*sys.argv[-2:])\n")
        self.stub("flock", f"#!{sys.executable}\nimport fcntl, sys\n"
                  "try:\n    fcntl.flock(int(sys.argv[-1]), fcntl.LOCK_EX | fcntl.LOCK_NB)\n"
                  "except BlockingIOError:\n    sys.exit(1)\n")
        self.env = {
            "PATH": str(self.bin) + os.pathsep + os.environ["PATH"],
            "HA_FIXTURE_EVENTS": str(self.events),
        }

    def stub(self, name, code):
        path = self.bin / name
        path.write_text(code)
        path.chmod(0o755)

    def run_remote(self, action, *args, payload=b"", env=None):
        return subprocess.run(
            ["bash", "-c", self.script, "fixture-lehigh-deploy", action, *args],
            input=payload, capture_output=True, env=self.env | (env or {}), timeout=10,
        )

    def snapshot(self):
        result = self.run_remote("snapshot")
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        return Snapshot.from_wire(result.stdout)

    def apply(self, candidate, env=None):
        def transport(*args, payload):
            result = self.run_remote(*args, payload=payload, env=env)
            if result.returncode:
                raise SiteError(result.stderr.decode().strip())
            return result.stdout
        candidate.apply(transport, self.archive, hashlib.sha256(self.archive.read_bytes()).hexdigest())

    def candidate(self):
        before = self.snapshot()
        return Candidate(before, bootstrap_candidate(before.bootstrap), b"input_boolean:\n  synthetic_pilot: {}\n")

    def test_apply_and_only_restart_for_a_change(self):
        candidate = self.candidate()
        self.assertFalse((self.config / PACKAGE.parent).exists())
        self.apply(candidate)
        after = self.snapshot()
        self.assertEqual(after.bootstrap, candidate.bootstrap)
        self.assertEqual(after.package, candidate.package)
        self.assertEqual((self.config / "automations.yaml").read_bytes(), b"[]\n")
        self.assertFalse(Candidate(after, bootstrap_candidate(after.bootstrap), candidate.package).changed)
        self.assertEqual(self.events.read_text().splitlines().count("core restart"), 1)
        self.assertFalse(list(self.config.glob(".smarthome-deploy.*")))

    def test_bad_on_host_check_restores_absence_and_preserves_core(self):
        candidate = self.candidate()
        with self.assertRaisesRegex(SiteError, "restored managed files"):
            self.apply(candidate, env={"HA_FIXTURE_BAD_CONFIG": "1"})
        self.assertEqual(self.boot.read_bytes(), candidate.snapshot.bootstrap)
        self.assertFalse((self.config / PACKAGE.parent).exists())
        self.assertNotIn("core restart", self.events.read_text())

    def test_failed_restart_rolls_back_and_recovers_previous_files(self):
        existing = self.candidate()
        self.apply(existing)
        self.events.unlink()
        previous = self.snapshot()
        update = Candidate(previous, previous.bootstrap, b"input_boolean:\n  other_fixture: {}\n")
        with self.assertRaisesRegex(SiteError, "restored managed files"):
            self.apply(update, env={"HA_FIXTURE_RESTART_FAIL": "1"})
        self.assertEqual((self.config / PACKAGE).read_bytes(), previous.package)
        self.assertEqual(self.boot.read_bytes(), previous.bootstrap)
        self.assertEqual(self.events.read_text().splitlines().count("core restart"), 2)

    def test_concurrent_deploy_and_dependency_drift_are_refused_without_writes(self):
        candidate = self.candidate()
        directory = os.open(self.config, os.O_RDONLY)
        try:
            fcntl.flock(directory, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with self.assertRaisesRegex(SiteError, "Another Lehigh config deployment is active"):
                self.apply(candidate)
        finally:
            os.close(directory)
        (self.config / "automations.yaml").write_text("- alias: Synthetic edited automation\n")
        with self.assertRaisesRegex(SiteError, "inputs changed"):
            self.apply(candidate)
        self.assertFalse((self.config / PACKAGE.parent).exists())
        self.assertEqual(self.boot.read_bytes(), candidate.snapshot.bootstrap)

    def test_linked_package_is_refused_before_snapshot(self):
        target = self.config / PACKAGE
        target.parent.mkdir()
        target.symlink_to(self.boot)
        result = self.run_remote("snapshot")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"Linked configuration path refused", result.stderr)
        self.assertFalse(result.stdout)


if __name__ == "__main__":
    unittest.main()
