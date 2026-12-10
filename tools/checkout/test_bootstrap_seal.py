"""Exercise local registration with synthetic age keys and an offline Forgejo token."""

import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from bootstrap_auth import AuthError, unlock_authorization
from bootstrap_fetch import load_locator
from bootstrap_seal import AUTHORIZATION_NAME, LOCATOR_NAME, SealError, seal_registration
from state import age_tools


URL = "https://git.example.test/fixture/private/releases/download/v1/synthetic.age"
TOKEN = "f" * 40


class SealTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.age, cls.age_keygen = age_tools()

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.key = self.make_key("recovery.agekey")
        self.token = self.root / "read-token"
        self.token.write_text(TOKEN + "\n", encoding="ascii")
        self.token.chmod(0o600)
        self.destination = self.root / "registration"
        self.archive = self.root / "synthetic.age"
        recipient = subprocess.check_output([str(self.age_keygen), "-y", str(self.key)], text=True)
        self.archive.write_bytes(subprocess.check_output(
            [str(self.age), "--encrypt", "--recipient", recipient.strip()],
            input=b"synthetic bootstrap snapshot",
        ))

    def make_key(self, name):
        key = self.root / name
        subprocess.run([str(self.age_keygen), "-o", str(key)], check=True, stderr=subprocess.DEVNULL)
        return key

    def seal(self, **overrides):
        arguments = {"url": URL, "archive": self.archive, "token_file": self.token,
                     "key": self.key, "destination": self.destination,
                     "age": self.age, "age_keygen": self.age_keygen}
        return seal_registration(**{**arguments, **overrides})

    def assert_no_registration(self):
        self.assertFalse(self.destination.exists())
        self.assertEqual(list(self.root.glob(".registration-*")), [])

    def test_round_trip_pins_exact_bytes_and_url(self):
        self.assertEqual(self.seal(), self.destination)
        locator_path = self.destination / LOCATOR_NAME
        authorization_path = self.destination / AUTHORIZATION_NAME
        locator = load_locator(locator_path)
        self.assertEqual(set(json.loads(locator_path.read_bytes())), {"version", "url", "sha256", "size"})
        self.assertEqual(locator.url, URL)
        self.assertEqual(locator.sha256, hashlib.sha256(self.archive.read_bytes()).hexdigest())
        self.assertEqual(locator.size, self.archive.stat().st_size)
        self.assertEqual(unlock_authorization(authorization_path, self.key, self.age, URL), f"token {TOKEN}")
        with self.assertRaisesRegex(AuthError, "different download URL"):
            unlock_authorization(authorization_path, self.key, self.age, URL + ".other")
        self.assertNotIn(TOKEN.encode(), locator_path.read_bytes())
        self.assertNotIn(TOKEN.encode(), authorization_path.read_bytes())
        self.assertEqual(stat.S_IMODE(self.destination.stat().st_mode), 0o700)
        for path in self.destination.iterdir():
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.assertCountEqual(self.destination.iterdir(), [locator_path, authorization_path])

    def test_wrong_key_and_changed_ciphertext_leave_no_pair(self):
        with self.assertRaisesRegex(SealError, "authenticate the bootstrap ciphertext"):
            self.seal(key=self.make_key("wrong.agekey"))
        self.assert_no_registration()
        ciphertext = self.archive.read_bytes()
        self.archive.write_bytes(ciphertext[:-1] + bytes([ciphertext[-1] ^ 1]))
        with self.assertRaisesRegex(SealError, "authenticate the bootstrap ciphertext"):
            self.seal()
        self.assert_no_registration()

    def test_invalid_token_files_leave_no_pair(self):
        self.token.chmod(0o644)
        with self.assertRaisesRegex(SealError, "owner-only regular file"):
            self.seal()
        self.assert_no_registration()
        self.token.chmod(0o600)
        symlink = self.root / "symlink-token"
        symlink.symlink_to(self.token)
        with self.assertRaises(SealError):
            self.seal(token_file=symlink)
        self.assert_no_registration()
        self.token.write_text(TOKEN + "\nextra", encoding="ascii")
        with self.assertRaisesRegex(SealError, "single token") as caught:
            self.seal()
        self.assertNotIn(TOKEN, str(caught.exception))
        self.assert_no_registration()

    def test_url_must_be_direct_and_contain_no_secret(self):
        for url in (URL.replace("https:", "http:"), URL + "?tab=download", URL + TOKEN):
            with self.subTest(variant=url.split(":", maxsplit=1)[0]):
                with self.assertRaises(SealError) as caught:
                    self.seal(url=url)
                self.assertNotIn(TOKEN, str(caught.exception))
                self.assert_no_registration()

    def test_existing_output_is_preserved(self):
        self.destination.mkdir()
        marker = self.destination / "preserve"
        marker.write_bytes(b"previous state")
        with self.assertRaisesRegex(SealError, "already exists"):
            self.seal()
        self.assertEqual(marker.read_bytes(), b"previous state")
        self.assertEqual(list(self.destination.iterdir()), [marker])

    def test_second_output_error_cleans_up_the_first(self):
        original_link = os.link

        def link(source, target):
            if source.name == AUTHORIZATION_NAME:
                raise OSError("sensitive filesystem context fixture")
            return original_link(source, target)

        with patch("bootstrap_seal.os.link", side_effect=link):
            with self.assertRaises(SealError) as caught:
                self.seal()
        self.assertNotIn("sensitive", str(caught.exception))
        self.assert_no_registration()


if __name__ == "__main__":
    unittest.main()
