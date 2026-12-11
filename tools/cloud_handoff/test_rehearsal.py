"""Rehearse a two-task handoff locally using only synthetic inputs."""

from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


GIT_ENV = {
    "PATH": os.defpath,
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_TERMINAL_PROMPT": "0",
    "GIT_AUTHOR_NAME": "Synthetic Worker",
    "GIT_AUTHOR_EMAIL": "worker@example.invalid",
    "GIT_COMMITTER_NAME": "Synthetic Worker",
    "GIT_COMMITTER_EMAIL": "worker@example.invalid",
}
CHECK_NAME = "fixture-state"
TRUSTED_CHECK = """
import ast
from pathlib import Path

assignment, = ast.parse(Path("fixture.py").read_text()).body
assert isinstance(assignment, ast.Assign)
target, = assignment.targets
assert isinstance(target, ast.Name) and target.id == "state"
assert ast.literal_eval(assignment.value) == "ready"
"""


def packet_bytes(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")


def digest(value):
    return sha256(value).hexdigest()


def git(repo, *args, data=None):
    return subprocess.run(
        ["git", "-c", "core.hooksPath=" + os.devnull, "-c", "protocol.allow=never",
         "-c", "commit.gpgsign=false", "-C", str(repo), *args],
        env=GIT_ENV, input=data, capture_output=True, check=True, timeout=15,
    ).stdout


def identity(packet):
    task = json.loads(packet)
    return {**{key: task[key] for key in ("attempt", "base", "kind")},
            "packet_id": digest(packet)}


def matching_result(packet, result):
    if len(result) > 16_384:
        raise ValueError("result exceeds the rehearsal size limit")
    receipt = json.loads(result)
    expected = identity(packet)
    if not isinstance(receipt, dict) or type(receipt.get("attempt")) is not int:
        raise ValueError("invalid result envelope")
    if any(receipt.get(key) != value for key, value in expected.items()):
        raise ValueError("result does not match the packet")
    fields = {"code": {"check", "paths", "patch", "patch_sha256"},
              "cop": {"path", "line", "evidence", "source_sha256"}}
    if receipt.keys() - expected.keys() != fields[expected["kind"]]:
        raise ValueError("unexpected result fields")
    return receipt


class Exchange:
    """In-memory stand-in for a private exchange, with dummy authorization only."""

    def __init__(self):
        self._grants = {}
        self._revoked = set()
        self._results = {}

    def grant(self, capability, packet, expires):
        packet = bytes(packet)
        if capability in self._grants or any(saved == packet for saved, _ in self._grants.values()):
            raise ValueError("capability already issued")
        self._grants[capability] = (packet, expires)

    def revoke(self, capability):
        self._revoked.add(capability)

    def read(self, capability, packet_id, now):
        if capability not in self._grants or capability in self._revoked:
            raise ValueError("unknown or revoked capability")
        packet, expires = self._grants[capability]
        if now >= expires or digest(packet) != packet_id:
            raise ValueError("expired or out-of-scope capability")
        return packet

    def deposit(self, capability, packet_id, result, now):
        packet = self.read(capability, packet_id, now)
        matching_result(packet, result)
        saved = self._results.setdefault(packet_id, result)
        if saved != result:
            raise ValueError("conflicting result")
        return digest(saved)

    def read_result(self, packet_id):
        return self._results[packet_id]


def review_patch(repo, task, receipt):
    if receipt.get("check") != CHECK_NAME or task["checks"] != [CHECK_NAME]:
        raise ValueError("unexpected check")
    if not isinstance(receipt.get("patch"), str):
        raise ValueError("invalid patch format")
    patch = receipt["patch"].encode("utf-8")
    if digest(patch) != receipt.get("patch_sha256"):
        raise ValueError("patch digest mismatch")

    paths = sorted(path.encode("utf-8") for path in task["paths"])
    if receipt.get("paths") != sorted(task["paths"]):
        raise ValueError("reported paths do not match the packet")
    stats = git(repo, "apply", "--numstat", "-z", data=patch).split(b"\0")[:-1]
    changes = [entry.split(b"\t", 2) for entry in stats]
    if any(len(change) != 3 or not all(n.isdigit() for n in change[:2]) for change in changes):
        raise ValueError("unsupported patch format")
    if sorted(change[2] for change in changes) != paths:
        raise ValueError("patch paths do not match the packet")
    if git(repo, "apply", "--summary", data=patch):
        raise ValueError("patch changes file types, modes, or names")

    git(repo, "apply", "--check", "--index", data=patch)
    try:
        git(repo, "apply", "--index", data=patch)
        git(repo, "diff", "--cached", "--check")
        staged = git(repo, "diff", "--cached", "--name-only", "-z").split(b"\0")[:-1]
        if sorted(staged) != paths:
            raise ValueError("staged paths do not match the packet")
        for path, mode in task["paths"].items():
            actual = git(repo, "ls-files", "--stage", "--", path).split()[0].decode()
            if actual != mode:
                raise ValueError("staged file mode changed")

        check = subprocess.run(
            [sys.executable, "-I", "-B", "-c", TRUSTED_CHECK], cwd=repo,
            env={"PATH": os.defpath}, capture_output=True, timeout=15,
        )
        if check.returncode:
            raise ValueError("trusted check failed")
    except (ValueError, subprocess.SubprocessError):
        git(repo, "restore", "--source=HEAD", "--staged", "--worktree", "--", *task["paths"])
        raise
    return "verified patch"


def review_finding(repo, task, receipt):
    expected_path, = task["paths"]
    if receipt.get("path") != expected_path:
        raise ValueError("finding path does not match the packet")
    source = git(repo, "show", f"{task['base']}:{expected_path}")
    expected_line = 2
    expected_text = "status: pending"
    if (receipt.get("line") != expected_line or receipt.get("evidence") != expected_text
            or receipt.get("source_sha256") != digest(source)
            or source.decode().splitlines()[expected_line - 1] != expected_text):
        raise ValueError("finding evidence does not match the assigned source")
    return "verified finding"


class Coordinator:
    def __init__(self):
        self.active = {}
        self.receipts = {}

    def claim(self, packet):
        task = json.loads(packet)
        attempt, _ = self.active.get(task["bead"], (0, None))
        if task["attempt"] != attempt + 1:
            raise ValueError("attempt must advance once")
        self.active[task["bead"]] = (task["attempt"], digest(packet))

    def review(self, repo, packet, result):
        task = json.loads(packet)
        packet_id = digest(packet)
        if self.active.get(task["bead"]) != (task["attempt"], packet_id):
            raise ValueError("stale attempt")
        if git(repo, "rev-parse", "HEAD").decode().strip() != task["base"]:
            raise ValueError("stale base")
        receipt = matching_result(packet, result)
        if packet_id in self.receipts:
            saved_digest, accepted, disposition = self.receipts[packet_id]
            if digest(result) != saved_digest:
                raise ValueError("conflicting result")
            if not accepted:
                raise ValueError(disposition)
            return disposition
        if git(repo, "status", "--porcelain"):
            raise ValueError("review requires a clean checkout")
        try:
            if task["kind"] == "code":
                disposition = review_patch(repo, task, receipt)
            else:
                disposition = review_finding(repo, task, receipt)
        except (ValueError, subprocess.CalledProcessError) as error:
            reason = str(error) if isinstance(error, ValueError) else "Git rejected patch"
            self.receipts[packet_id] = (digest(result), False, reason)
            raise ValueError(reason) from error
        self.receipts[packet_id] = (digest(result), True, disposition)
        return disposition


class HandoffRehearsal(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory(prefix="cloud-handoff-rehearsal-")
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        self.source = root / "source"
        self.source.mkdir()
        git(self.source, "init", "-q", "--template=")
        (self.source / "fixture.py").write_bytes(b'state = "waiting"\n')
        (self.source / "rules.txt").write_bytes(b"synthetic rule\nstatus: pending\n")
        git(self.source, "add", "--", "fixture.py", "rules.txt")
        git(self.source, "commit", "-qm", "Create synthetic source")
        self.base = git(self.source, "rev-parse", "HEAD").decode().strip()
        self.worker = root / "code-worker"
        self.review = root / "review"
        for repo in (self.worker, self.review):
            git(self.source, "worktree", "add", "-q", "--detach", str(repo), self.base)
        task = {"repository": "synthetic-repository", "attempt": 1, "base": self.base}
        self.code = packet_bytes({**task, "bead": "synthetic-code", "kind": "code",
                                  "paths": {"fixture.py": "100644"}, "checks": [CHECK_NAME]})
        self.cop = packet_bytes({**task, "bead": "synthetic-cop", "kind": "cop",
                                 "paths": {"rules.txt": "100644"}, "checks": []})
        self.exchange = Exchange()
        self.coordinator = Coordinator()
        for capability, packet in (("code-grant", self.code), ("cop-grant", self.cop)):
            draft = bytearray(packet)
            self.exchange.grant(capability, draft, expires=10)
            draft.clear()
            self.coordinator.claim(packet)

    def code_result(self, packet=None, **fields):
        git(self.worker, "add", "--", "fixture.py", "rules.txt")
        patch = git(self.worker, "diff", "--cached", "--binary", "--full-index")
        report = {**identity(self.code if packet is None else packet), "check": CHECK_NAME,
                  "paths": ["fixture.py"],
                  "patch_sha256": digest(patch), "patch": patch.decode("utf-8")}
        return packet_bytes({**report, **fields})

    def cop_result(self, packet=None, **fields):
        packet = self.cop if packet is None else packet
        task = json.loads(packet)
        path, = task["paths"]
        source = git(self.source, "show", f"{task['base']}:{path}")
        report = {**identity(packet), "path": path, "line": 2,
                  "evidence": source.decode().splitlines()[1], "source_sha256": digest(source)}
        return packet_bytes({**report, **fields})

    def ready_patch(self, packet=None):
        packet = self.code if packet is None else packet
        path, = json.loads(packet)["paths"]
        (self.worker / path).write_bytes(b'state = "ready"\n')
        return self.code_result(packet)

    def assert_rejected_result(self, repo, packet, result, reason):
        coordinator = Coordinator()
        coordinator.claim(packet)
        for _ in range(2):
            with self.assertRaisesRegex(ValueError, reason):
                coordinator.review(repo, packet, result)
        self.assertEqual(coordinator.receipts[digest(packet)], (digest(result), False, reason))
        self.assertEqual(git(repo, "status", "--porcelain"), b"")

    def test_independent_round_trips_reconcile_identical_retries(self):
        for capability, packet, perform_task, repo, expected in (
            ("code-grant", self.code, self.ready_patch, self.review, "verified patch"),
            ("cop-grant", self.cop, self.cop_result, self.source, "verified finding"),
        ):
            packet_id = digest(packet)
            received_packet = self.exchange.read(capability, packet_id, now=1)
            result = perform_task(received_packet)
            for _ in range(2):
                self.assertEqual(self.exchange.read(capability, packet_id, now=2), packet)
                self.assertEqual(self.exchange.deposit(capability, packet_id, result, now=2),
                                 digest(result))
                received = self.exchange.read_result(packet_id)
                self.assertEqual(self.coordinator.review(repo, packet, received), expected)
        self.assertEqual(len(self.coordinator.receipts), 2)
        self.assertEqual(git(self.review, "show", ":fixture.py"), b'state = "ready"\n')
        self.assertEqual(git(self.source, "status", "--porcelain"), b"")
        with self.assertRaisesRegex(ValueError, "conflicting"):
            self.coordinator.review(self.source, self.cop, self.cop_result(evidence="other text"))

    def test_exchange_rejects_wrong_expired_revoked_and_conflicting_returns(self):
        packet_id = digest(self.cop)
        result = self.cop_result()
        with self.assertRaisesRegex(ValueError, "already issued"):
            self.exchange.grant("other-cop-grant", self.cop, expires=20)
        with self.assertRaisesRegex(ValueError, "out-of-scope"):
            self.exchange.read("code-grant", packet_id, now=2)
        with self.assertRaisesRegex(ValueError, "out-of-scope"):
            self.exchange.deposit("cop-grant", packet_id, result, now=10)
        with self.assertRaisesRegex(ValueError, "does not match"):
            self.exchange.deposit("cop-grant", packet_id, self.ready_patch(), now=9)
        self.exchange.deposit("cop-grant", packet_id, result, now=9)
        with self.assertRaisesRegex(ValueError, "conflicting"):
            self.exchange.deposit("cop-grant", packet_id, self.cop_result(line=1), now=9)
        self.exchange.revoke("cop-grant")
        with self.assertRaisesRegex(ValueError, "revoked"):
            self.exchange.read("cop-grant", packet_id, now=9)
        with self.assertRaisesRegex(ValueError, "revoked"):
            self.exchange.deposit("cop-grant", packet_id, result, now=9)
        self.assertEqual(self.exchange.read_result(packet_id), result)

    def test_coordinator_rejects_wrong_task_stale_attempt_and_stale_base(self):
        with self.assertRaisesRegex(ValueError, "does not match"):
            self.coordinator.review(self.review, self.code, self.cop_result())
        revised = packet_bytes({**json.loads(self.code), "attempt": 2, "base": "0" * len(self.base)})
        self.coordinator.claim(revised)
        with self.assertRaisesRegex(ValueError, "stale attempt"):
            self.coordinator.review(self.review, self.code, self.ready_patch())
        with self.assertRaisesRegex(ValueError, "stale base"):
            self.coordinator.review(self.review, revised, packet_bytes(identity(revised)))
        self.assertEqual(self.coordinator.receipts, {})

    def test_coordinator_rejects_corrupt_patch_paths_modes_and_binary_data(self):
        self.ready_patch()
        cases = [
            (self.worker / "rules.txt", b"unowned change\n", 0o644,
             "patch paths do not match the packet"),
            (self.worker / "fixture.py", b'state = "ready"\n', 0o755,
             "patch changes file types, modes, or names"),
            (self.worker / "fixture.py", b"\0", 0o644, "unsupported patch format"),
        ]
        self.assert_rejected_result(self.review, self.code, self.code_result(patch_sha256="bad"),
                                    "patch digest mismatch")
        for path, content, mode, expected in cases:
            with self.subTest(path=path.name, mode=mode, expected=expected):
                path.write_bytes(content)
                path.chmod(mode)
                self.assert_rejected_result(self.review, self.code, self.code_result(), expected)
                git(self.worker, "reset", "--hard", self.base)

    def test_coordinator_uses_fixed_check_and_verifies_finding_evidence(self):
        self.assert_rejected_result(self.source, self.cop, self.cop_result(source_sha256="bad"),
                                    "finding evidence does not match the assigned source")
        patch = self.ready_patch()
        unexpected_field = packet_bytes({**json.loads(patch), "commands": ["worker supplied command"]})
        with self.assertRaisesRegex(ValueError, "unexpected result fields"):
            self.coordinator.review(self.review, self.code, unexpected_field)
        false_check = packet_bytes({**json.loads(patch), "check": "worker supplied command"})
        self.assert_rejected_result(self.review, self.code, false_check, "unexpected check")
        (self.worker / "fixture.py").write_bytes(b'state = "incorrect"\n')
        self.assert_rejected_result(self.review, self.code, self.code_result(), "trusted check failed")


if __name__ == "__main__":
    unittest.main()
