import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from bootstrap_auth import AuthError, unlock_authorization
from state import age_tools


class BootstrapAuthorizationTest(unittest.TestCase):
    URL = "https://forgejo.example.invalid/api/v1/repos/recovery/test/raw/bundle.age?ref=fixture"
    TOKEN = "11" * 20

    @classmethod
    def setUpClass(cls):
        cls.age, cls.keygen = age_tools()

    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.base = Path(workspace.name)
        self.key = self.make_key("key.age")
        self.envelope = self.base / "authorization.age"

    def make_key(self, name):
        key = self.base / name
        subprocess.run([self.keygen, "-o", key], check=True, stderr=subprocess.DEVNULL)
        key.chmod(0o600)
        return key

    def seal(self, *, raw=None, **overrides):
        recipient = subprocess.check_output([self.keygen, "-y", self.key]).decode().strip()
        data = {"version": 1, "url": self.URL, "token": self.TOKEN, **overrides}
        self.envelope.write_bytes(subprocess.check_output(
            [self.age, "-r", recipient], input=raw if raw is not None else json.dumps(data).encode(),
        ))

    def test_only_exact_url_gets_authorization(self):
        self.seal()
        self.assertEqual(unlock_authorization(self.envelope, self.key, self.age, self.URL), f"token {self.TOKEN}")
        with self.assertRaisesRegex(AuthError, "different download URL"):
            unlock_authorization(self.envelope, self.key, self.age, self.URL + "2")

    def test_wrong_key_or_changed_ciphertext_fails(self):
        self.seal()
        with self.assertRaisesRegex(AuthError, "could not authenticate"):
            unlock_authorization(self.envelope, self.make_key("wrong.age"), self.age, self.URL)
        ciphertext = self.envelope.read_bytes()
        self.envelope.write_bytes(ciphertext[:-1] + bytes([ciphertext[-1] ^ 1]))
        with self.assertRaisesRegex(AuthError, "could not authenticate"):
            unlock_authorization(self.envelope, self.key, self.age, self.URL)

    def test_malformed_plaintext_reports_no_credentials(self):
        for raw in (
            b'{"version":1,"version":1}',
            b'{"token": "fixture token',
            json.dumps({"version": True, "url": self.URL, "token": self.TOKEN}).encode(),
            json.dumps({"version": 1, "url": self.URL, "token": self.TOKEN + "\n"}).encode(),
        ):
            with self.subTest(raw=raw):
                self.seal(raw=raw)
                with self.assertRaises(AuthError) as raised:
                    unlock_authorization(self.envelope, self.key, self.age, self.URL)
                self.assertNotIn(self.TOKEN, str(raised.exception))

    def test_key_and_envelope_are_regular_and_key_is_owner_only(self):
        self.seal()
        envelope_link = self.base / "envelope-link"
        envelope_link.symlink_to(self.envelope)
        with self.assertRaisesRegex(AuthError, "must be a regular file"):
            unlock_authorization(envelope_link, self.key, self.age, self.URL)
        self.key.chmod(0o644)
        with self.assertRaisesRegex(AuthError, "owner-only regular file"):
            unlock_authorization(self.envelope, self.key, self.age, self.URL)
