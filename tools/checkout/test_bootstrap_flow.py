"""Exercise fresh bootstrap and literal Git clean using synthetic controller inputs."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from urllib.request import build_opener

from bootstrap import BootstrapError, bootstrap_checkout
from bootstrap_auth import AuthError
from bootstrap_fetch import FetchError
from bootstrap_payload import AUTOMATIONS, MODULE_ACCESS, capture_payload
from state import age_tools
from test_bootstrap_fetch import InProcessHTTPS, Response


ROOT = Path(__file__).resolve().parents[2]
KEY_NAME = ".smarthome-recovery.agekey"
ARTIFACT_URL = "https://forgejo.example.invalid/fixture/recovery/releases/download/v1/bundle.age"
TOKEN = "a0" * 20
MODULE_ORIGIN = "ssh://git@git-ssh.home.arpa:2222/ryan"
FORGEJO_PIN_HOST = "[git-ssh.home.arpa]:2222"
MODULES = ("printer", "identity-infra", "usenet-infra")


class BootstrapFlowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.age, cls.keygen = age_tools()

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="bootstrap-flow-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.repo = self.root / "fresh-checkout"
        self.repo.mkdir()
        self.state = self.root / "external-state"
        self.key = self.repo / KEY_NAME

        # Keep all Git and Beads operations local to this fixture and remove
        # ambient credentials, dotenv overrides and agent settings.
        env = {name: os.environ[name] for name in ("PATH", "LANG", "LC_ALL", "TMPDIR") if name in os.environ}
        env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0",
                   BD_DOLT_LOCAL_ONLY="true", BD_DISABLE_METRICS="1")
        self.enterContext(patch.dict(os.environ, env, clear=True))
        self.git(self.repo, "init", "-q")
        self.git(self.repo, "config", "--local", "beads.role", "maintainer")
        for path in (".gitignore", ".beads/.gitignore", ".beads/config.yaml", ".beads/PRIME.md",
                     "new-hass-configs/.gitignore", "sites/registry.json"):
            destination = self.repo / path
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / path, destination)
        self.sites = json.loads((self.repo / "sites/registry.json").read_bytes())["sites"]
        (self.repo / "workspace-modules").write_text(
            "".join(f"{name} {MODULE_ORIGIN}/{name}.git\n" for name in MODULES)
        )
        self.capture_fixture()
        self.git(self.repo, "add", "--", ".gitignore", ".beads/", "new-hass-configs/.gitignore",
                 "sites/registry.json", "workspace-modules", "tools/checkout/recovery")
        self.git(self.repo, "check-ignore", "-q", KEY_NAME)
        self.downloads = []
        self.enterContext(patch("bootstrap.age_tools", return_value=(self.age, self.keygen)))
        self.enterContext(patch("bootstrap_fetch.build_opener", side_effect=self.open_fixture_https))
        self.modules = self.enterContext(patch("bootstrap.materialize_modules", side_effect=self.clone_modules))

    def git(self, cwd, *args):
        return subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True).stdout

    def new_ssh_key(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "synthetic fixture", "-f", path],
                       check=True, capture_output=True)
        return " ".join(path.with_suffix(path.suffix + ".pub").read_text().split()[:2])

    def capture_fixture(self):
        source = self.root / "capture-source"
        module_access = self.root / "module-access"
        master = self.root / "master.agekey"
        subprocess.run([self.keygen, "-o", master], check=True, stderr=subprocess.DEVNULL)
        shutil.copy2(master, self.key)
        recipient = subprocess.check_output([self.keygen, "-y", master], text=True).strip()
        self.automations = b"# synthetic UI automations\n[]\n"
        automations = source / "tree" / AUTOMATIONS
        automations.parent.mkdir(parents=True, exist_ok=True)
        automations.write_bytes(self.automations)
        self.site_keys = {}
        host_lines = []
        for name, profile in self.sites.items():
            site = profile["home_assistant"]
            identity = source / "tree" / site["ssh_identity"]
            self.new_ssh_key(identity)
            self.site_keys[site["ssh_identity"]] = identity.read_bytes()
            public = self.new_ssh_key(self.root / f"{name}-host")
            host_lines.append(f'{site["hostname"]} {public}\n')
        witness = self.root / "home-assistant-known-hosts"
        witness.write_text("".join(host_lines))
        self.module_keys = {}
        for name in MODULES:
            identity = module_access / name
            self.new_ssh_key(identity)
            self.module_keys[name] = identity.read_bytes()
        forgejo_public = self.new_ssh_key(self.root / "forgejo-host")
        (module_access / "known_hosts").write_text(f"{FORGEJO_PIN_HOST} {forgejo_public}\n")

        archive = self.root / "fixture.tar.gz.age"
        capture_payload(self.repo, source, module_access, witness, master, archive, self.age, self.keygen)
        self.ciphertext = archive.read_bytes()
        self.served = self.ciphertext
        registration = self.repo / "tools/checkout/recovery"
        registration.mkdir(parents=True)
        (registration / "locator.json").write_text(json.dumps({
            "version": 1, "url": ARTIFACT_URL, "size": len(self.ciphertext),
            "sha256": hashlib.sha256(self.ciphertext).hexdigest(),
        }))
        ticket = json.dumps({"version": 1, "url": ARTIFACT_URL, "token": TOKEN}).encode()
        (registration / "authorization.age").write_bytes(
            subprocess.check_output([self.age, "-r", recipient], input=ticket)
        )

    def open_fixture_https(self, *handlers):
        https = InProcessHTTPS(Response(self.served))
        self.downloads.append(https)
        return build_opener(*handlers, https)

    def clone_modules(self, repo, access, *, stop_after=None):
        self.assertEqual(repo, self.repo)
        self.assertEqual(access.parts[-len(MODULE_ACCESS.parts):], MODULE_ACCESS.parts)
        for name in MODULES:
            self.assertEqual((access / name).read_bytes(), self.module_keys[name])
            self.assertEqual(stat.S_IMODE((access / name).stat().st_mode), 0o600)
        self.assertTrue((access / "known_hosts").read_text().startswith(f"{FORGEJO_PIN_HOST} "))
        for name in MODULES:
            checkout = repo / name
            if not checkout.exists():
                checkout.mkdir()
                self.git(checkout, "init", "-q")
                (checkout / "Justfile").write_text("default:\n\t@true\n")
                self.git(checkout, "add", "--", "Justfile")
                self.git(checkout, "remote", "add", "origin", f"{MODULE_ORIGIN}/{name}.git")
            if name == stop_after:
                raise OSError("synthetic interrupted module checkout")

    def assert_unprovisioned(self):
        self.assertFalse(self.state.exists())
        self.assertFalse(os.path.lexists(self.repo / ".ssh"))
        self.assertFalse(os.path.lexists(self.repo / AUTOMATIONS))
        self.assertFalse((self.repo / ".beads/redirect").exists())

    def assert_installed(self):
        self.assertEqual((self.repo / AUTOMATIONS).resolve(), self.state / "tree" / AUTOMATIONS)
        self.assertEqual((self.repo / AUTOMATIONS).read_bytes(), self.automations)
        for relative, original in self.site_keys.items():
            installed = self.state / "tree" / relative
            self.assertEqual(installed.read_bytes(), original)
            self.assertEqual(stat.S_IMODE(installed.stat().st_mode), 0o600)
        for name in MODULES:
            checkout = self.repo / name
            self.assertTrue((checkout / ".git").is_dir())
            self.assertEqual(self.git(checkout, "remote", "get-url", "origin").strip(),
                             f"{MODULE_ORIGIN}/{name}.git")

    @unittest.skipUnless(shutil.which("bd"), "Beads CLI is required for the isolated store rehearsal")
    def test_cold_bootstrap_then_literal_git_clean_reuses_the_store_and_modules(self):
        bootstrap_checkout(self.repo, self.state)
        self.assert_installed()
        [https] = self.downloads
        [request] = https.requests
        self.assertEqual(request.full_url, ARTIFACT_URL)
        self.assertEqual(request.get_header("Authorization"), f"token {TOKEN}")
        store = self.state / "tree/.beads"
        marker = subprocess.check_output(
            ["bd", "--actor", "bootstrap-flow-fixture", "create", "Synthetic recovery receipt",
             "--description", "Created in the isolated bootstrap fixture", "--silent"],
            cwd=self.repo, text=True,
        ).strip()
        self.assertTrue(marker.startswith("smarthome-"))
        self.assertEqual(Path((self.repo / ".beads/redirect").read_text().strip()), store)
        note = self.repo / "printer/local-note"
        note.write_text("uncommitted module work\n")

        self.assertTrue(self.key.is_file())
        self.git(self.repo, "clean", "-dfx")
        self.assertFalse(self.key.exists())
        self.assertFalse(os.path.lexists(self.repo / ".ssh"))
        self.assertFalse((self.repo / ".beads/redirect").exists())
        self.assertTrue((store / "metadata.json").is_file())
        self.assertEqual(note.read_text(), "uncommitted module work\n")

        bootstrap_checkout(self.repo, self.state)
        self.assert_installed()
        self.assertFalse(self.key.exists())
        self.assertEqual(len(self.downloads), 1)
        self.assertEqual(note.read_text(), "uncommitted module work\n")
        linked = Path((self.repo / ".beads/redirect").read_text().strip())
        self.assertEqual(linked, store)
        receipt = subprocess.check_output(["bd", "show", marker, "--json"], cwd=self.repo, text=True)
        self.assertIn("Synthetic recovery receipt", receipt)

    def test_missing_and_wrong_staged_keys_stop_before_fetch(self):
        self.key.unlink()
        with self.assertRaises(BootstrapError):
            bootstrap_checkout(self.repo, self.state)
        self.assert_unprovisioned()
        subprocess.run([self.keygen, "-o", self.key], check=True, stderr=subprocess.DEVNULL)
        with self.assertRaises(AuthError):
            bootstrap_checkout(self.repo, self.state)
        self.assert_unprovisioned()
        self.assertEqual(self.downloads, [])
        self.modules.assert_not_called()

    def test_changed_ciphertext_is_refused_before_installing_inputs(self):
        self.served = self.ciphertext[:-1] + bytes([self.ciphertext[-1] ^ 1])
        with self.assertRaisesRegex(FetchError, "SHA-256"):
            bootstrap_checkout(self.repo, self.state)
        self.assert_unprovisioned()
        self.modules.assert_not_called()

    def test_conflicting_existing_state_is_preserved_without_fetch(self):
        self.state.mkdir(mode=0o700)
        marker = self.state / "local-state"
        marker.write_text("existing controller state\n")
        with self.assertRaises(BootstrapError):
            bootstrap_checkout(self.repo, self.state)
        self.assertEqual(marker.read_text(), "existing controller state\n")
        self.assertEqual(set(self.state.iterdir()), {marker})
        self.assertEqual(self.downloads, [])
        self.modules.assert_not_called()

    def test_interrupted_module_checkout_never_publishes_state_and_can_retry(self):
        with patch("bootstrap.configure") as configure:
            self.modules.side_effect = lambda repo, access: self.clone_modules(repo, access, stop_after=MODULES[0])
            with self.assertRaisesRegex(OSError, "synthetic interrupted module checkout"):
                bootstrap_checkout(self.repo, self.state)
            self.assert_unprovisioned()
            configure.assert_not_called()
            self.assertTrue(self.key.is_file())
            edit = self.repo / MODULES[0] / "local-note"
            edit.write_text("edit saved after interruption\n")

            self.modules.side_effect = self.clone_modules
            bootstrap_checkout(self.repo, self.state)
            self.assert_installed()
            self.assertEqual(edit.read_text(), "edit saved after interruption\n")
            configure.assert_called_once_with(self.state, repo=self.repo)
