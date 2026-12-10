import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from bootstrap_payload import AUTOMATIONS, MODULE_ACCESS, PayloadError, capture_payload, restore_payload
from state import REPO, StateError, age_tools, records, seal_archive


class BootstrapPayloadTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.age, cls.keygen = age_tools()
        workspace = tempfile.TemporaryDirectory()
        cls.addClassCleanup(workspace.cleanup)
        cls.fixture = Path(workspace.name)
        cls.key = cls.fixture / "recovery.key"
        subprocess.run([cls.keygen, "-o", cls.key], check=True, stderr=subprocess.DEVNULL)
        cls.ssh = cls.fixture / "synthetic-ssh"
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", cls.ssh], check=True)
        cls.public_material = " ".join(cls.ssh.with_suffix(".pub").read_text().split()[:2])

    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.base = Path(workspace.name)
        self.source = self.base / "active-state"
        self.access = self.base / "access"
        self.access.mkdir()
        self.witness = self.base / "known_hosts"
        self.fixture_target = self.base / "version-1.age"
        self.sites = json.loads((REPO / "sites/registry.json").read_text())["sites"]
        self.tree = self.source / "tree"
        self.allowed = {AUTOMATIONS.as_posix()}
        self.create(AUTOMATIONS, "# Synthetic fixture\n[]\n")
        self.create(Path(".beads/private-fixture"), "private test record")
        self.create(Path(".ssh/unrelated-key"), "excluded test key")
        self.create(Path("new-hass-configs/secrets.yaml"), "excluded: synthetic")
        for site in self.sites.values():
            identity = Path(site["home_assistant"]["ssh_identity"])
            public = identity.with_name(identity.name + ".pub")
            ssh_key = self.tree / identity
            ssh_key.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(self.ssh, ssh_key)
            self.create(public, self.public_material + "\n")
            self.allowed.update([identity.as_posix(), public.as_posix(), identity.with_name("known_hosts").as_posix()])
        for module in ("identity-infra", "printer", "usenet-infra"):
            shutil.copy2(self.ssh, self.access / module)
            self.allowed.add((MODULE_ACCESS / module).as_posix())
        (self.access / "known_hosts").write_text(f"[git-ssh.home.arpa]:2222 {self.public_material}\n")
        self.allowed.add((MODULE_ACCESS / "known_hosts").as_posix())
        self.witness.write_text("".join(
            f"{entry['home_assistant']['hostname']} {self.public_material}\n" for entry in self.sites.values()
        ) + f"unrelated.example.invalid {self.public_material}\n")

    def create(self, path, text):
        target = self.tree / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)

    def capture(self):
        return capture_payload(REPO, self.source, self.access, self.witness, self.key,
                               self.fixture_target, self.age, self.keygen)

    def test_only_required_inputs_survive_authenticated_restore(self):
        before = records(self.tree)
        restored = self.base / "restored"
        restore_payload(REPO, self.capture(), self.key, restored, self.age)
        installed = records(restored / "tree")
        self.assertEqual(set(installed), self.allowed)
        self.assertTrue(all(item["mode"] == 0o600 for item in installed.values()))
        self.assertEqual(records(self.tree), before)
        manifest = json.loads((restored / "manifest.json").read_text())
        self.assertEqual(manifest["roots"], [".ssh", AUTOMATIONS.as_posix()])
        for site in self.sites.values():
            ha = site["home_assistant"]
            trust_file = restored / "tree" / Path(ha["ssh_identity"]).with_name("known_hosts")
            self.assertEqual(trust_file.read_text(), f"{ha['hostname']} {self.public_material}\n")

    def test_missing_or_symlinked_sources_leave_no_bundle(self):
        required = self.access / "printer"
        required.unlink()
        for create_link in (False, True):
            if create_link:
                required.symlink_to(self.ssh)
            with self.assertRaises(PayloadError):
                self.capture()
            self.assertFalse(self.fixture_target.exists())

    def test_full_or_altered_archive_does_not_install_state(self):
        restored = self.base / "rejected"
        recipient = subprocess.check_output([self.keygen, "-y", self.key]).decode().strip()
        envelope = {"manifest": {"schema": 1, "roots": [".ssh"]}, "files": records(self.tree)}
        broad = self.base / "broad.age"
        seal_archive(self.tree, envelope, broad, self.age, recipient)
        with self.assertRaisesRegex(PayloadError, "input inventory"):
            restore_payload(REPO, broad, self.key, restored, self.age)
        self.assertFalse(restored.exists())
        bundle = self.capture()
        source = bundle.read_bytes()
        bundle.write_bytes(source[:-1])
        with self.assertRaisesRegex(StateError, "authentication failed"):
            restore_payload(REPO, bundle, self.key, restored, self.age)
        self.assertFalse(restored.exists())

    def test_existing_bundle_and_mismatched_identity_refused(self):
        self.fixture_target.write_bytes(b"prior version")
        with self.assertRaisesRegex(PayloadError, "already exists"):
            self.capture()
        self.assertEqual(self.fixture_target.read_bytes(), b"prior version")
        self.fixture_target.unlink()
        self.create(Path(".ssh/id_ed25519_codex_smarthome.pub"), "ssh-ed25519 invalid\n")
        with self.assertRaisesRegex(PayloadError, "does not match"):
            self.capture()
        self.assertFalse(self.fixture_target.exists())
