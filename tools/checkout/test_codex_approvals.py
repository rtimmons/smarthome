import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

import codex_approvals as approvals


ROOT = Path(__file__).resolve().parents[2]
ORIGINAL = b"""model = "gpt-6.3-astra"
model_reasoning_effort = "max"
approvals_reviewer = 'user'  # default
approval_policy = "on-request"
sandbox_mode = "workspace-write"
[sandbox_workspace_write]
network_access = true
writable_roots = ["/synthetic/cache"]
[apps._default]
approvals_reviewer = "user"
[extra]
token = "fixture-value-never-log"
""".replace(b"\n", b"\r\n")


class CodexApprovalsTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.path = self.home / "config.toml"
        self.path.write_bytes(ORIGINAL)
        self.thread = str(uuid4())

    def invoke(self, *args, code=0):
        result = subprocess.run(
            [str(ROOT / "update.sh"), *args], cwd=self.home, capture_output=True, text=True,
            env={**os.environ, "CODEX_HOME": str(self.home), "TMPDIR": str(self.home),
                 "CODEX_THREAD_ID": self.thread},
        )
        self.assertNotIn("fixture-value-never-log", result.stdout + result.stderr)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        if args:
            return json.loads(result.stdout)
        line, output = result.stdout.split("\n", 1)
        report = Path(line.removeprefix("Diagnostics at "))
        self.assertEqual(report.parent.resolve(), self.home.resolve())
        self.assertEqual(report.stat().st_mode & 0o777, 0o600)
        self.assertEqual(report.read_text().strip(), output.strip())
        return json.loads(output)

    def test_install_and_repeat(self):
        self.assertEqual(self.invoke("--check", code=1)["status"], "MISMATCH")
        self.assertEqual(list(self.home.iterdir()), [self.path])
        result = self.invoke()
        self.assertEqual(result["status"], "PASS")
        self.assertTrue(result["changed"])
        backup = Path(result["backup"])
        self.assertEqual(backup.read_bytes(), ORIGINAL)
        self.assertEqual(self.path.read_bytes(), ORIGINAL.replace(b"'user'", b"'auto_review'"))
        for path in (self.path, backup):
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.invoke("--check")["status"], "PASS")
        inode = self.path.stat().st_ino
        self.assertFalse(self.invoke()["changed"])
        self.assertEqual(self.path.stat().st_ino, inode)
        self.assertEqual(list(self.home.glob("config.toml.before-*")), [backup])

    def test_refuse_unexpected_configuration(self):
        for content in (
            b"invalid = 'fixture-value-never-log",
            ORIGINAL.replace(b"workspace-write", b"read-only"),
            ORIGINAL.replace(b"on-request", b"never"),
            ORIGINAL.replace(b"'user'", b"'unknown'"),
            ORIGINAL.replace(b"approvals_reviewer = 'user'", b"unrelated = 'user'"),
            b'profile = "other"\n' + ORIGINAL,
            b"note = '''\napprovals_reviewer = 'user'\n'''\n" + ORIGINAL,
        ):
            with self.subTest(content=content[:12]):
                self.path.write_bytes(content)
                self.assertFalse(self.invoke(code=2)["changed"])
                self.assertEqual(self.path.read_bytes(), content)
        self.assertFalse(list(self.home.glob("config.toml.before-*")))

    def test_refuse_symlink(self):
        other = self.path.rename(self.home / "other")
        self.path.symlink_to(other)
        self.assertFalse(self.invoke(code=2)["changed"])
        self.assertEqual(other.read_bytes(), ORIGINAL)

    def test_preserve_concurrent_edit(self):
        copy = approvals.private_copy

        def competing_editor(*args):
            self.path.write_bytes(ORIGINAL + b"# changed\n")
            return copy(*args)

        with patch.object(approvals, "private_copy", competing_editor):
            with self.assertRaises(approvals.CheckError):
                approvals.configuration(self.home, True, {})
        self.assertEqual(self.path.read_bytes(), ORIGINAL + b"# changed\n")
        self.assertFalse(list(self.home.glob(".beads-review-*")))

    def test_active_and_stale_worker(self):
        self.assertEqual(self.invoke("--session", "sol", code=2)["status"], "UNVERIFIED")
        folder = self.home / "sessions/2026/12/11"
        folder.mkdir(parents=True)
        log = folder / f"rollout-test-{self.thread}.jsonl"

        def event(reviewer):
            return json.dumps({"type": "event_msg", "payload": {
                "type": "thread_settings_applied", "thread_settings": {
                    "model": "gpt-6.2-sol", "reasoning_effort": "medium",
                    "approvals_reviewer": reviewer, "approval_policy": "on-request"}}})

        turn = json.dumps({"type": "turn_context", "payload": {
            "sandbox_policy": {"type": "workspace-write"}, "approvals_reviewer": "auto_review"}})
        log.write_text(turn + "\n" + event("auto_review") + "\n")
        self.assertEqual(self.invoke("--session", "sol")["status"], "PASS")
        self.assertEqual(self.invoke("--session", "inherit", code=1)["status"], "MISMATCH")
        log.write_text(event("user") + "\n" + turn + "\n" + event("auto_review"))
        result = self.invoke("--session", "sol", code=1)
        self.assertEqual(result["actual"]["initial_reviewer"], "user")
        self.assertEqual(result["actual"]["approvals_reviewer"], "auto_review")
        self.assertEqual(self.path.read_bytes(), ORIGINAL)
