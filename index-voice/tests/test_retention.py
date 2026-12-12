"""Exercise receipt retention and dispatch claims with synthetic data only."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from datetime import UTC, datetime, timedelta
import io
import json
from pathlib import Path
import shutil
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest
from uuid import UUID, uuid4

from index_voice.contracts import PrivateContent, StorageError
from index_voice.retention import RETENTION, SQLiteContentStore, SQLiteRequestLedger


TRANSCRIPTION = "synthetic-raw-transcription-7f0498"
PROMPT = "synthetic-private-model-prompt-1c0394"
OUTPUT = "{ malformed synthetic-response-d01edb"
MARKERS = (TRANSCRIPTION, PROMPT, OUTPUT)


class RetentionTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = TemporaryDirectory(prefix="index-voice-retention-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.received = datetime(2030, 5, 7, 12, 0, tzinfo=UTC)
        self.now = self.received
        self.content_path = self.root / "private"
        self.ledger_path = self.root / "ledger"
        self.store = SQLiteContentStore(self.content_path, clock=self.clock)
        self.ledger = SQLiteRequestLedger(self.ledger_path)
        self.initial = PrivateContent(uuid4(), self.received, TRANSCRIPTION)
        self.request_id = self.initial.request_id

    def clock(self) -> datetime:
        return self.now

    def assert_content_erased(self, directory: Path) -> None:
        self.assertEqual(
            [path.name for path in directory.iterdir()], ["content.sqlite3"]
        )
        data = (directory / "content.sqlite3").read_bytes()
        for marker in MARKERS:
            self.assertNotIn(marker.encode(), data)

    def test_progressive_partial_and_malformed_snapshots_survive_restart(self) -> None:
        self.store.record(self.initial)
        restarted = SQLiteContentStore(self.content_path, clock=self.clock)
        self.assertEqual(restarted.inspect(self.request_id), self.initial)

        with_prompt = replace(self.initial, prompt=PROMPT)
        restarted.record(with_prompt)
        self.assertEqual(restarted.inspect(self.request_id), with_prompt)
        complete = replace(self.initial, model_output=OUTPUT)
        restarted.record(complete)
        restarted.record(self.initial)
        saved = restarted.inspect(self.request_id)
        self.assertEqual(saved, replace(with_prompt, model_output=OUTPUT))
        for marker in MARKERS:
            self.assertNotIn(marker, repr(saved))

    def test_conflicts_cannot_replace_private_fields_or_extend_expiry(self) -> None:
        original = replace(self.initial, prompt=PROMPT, model_output=OUTPUT)
        self.store.record(original)
        self.now += timedelta(days=6)
        stream = io.StringIO()
        with redirect_stdout(stream), redirect_stderr(stream):
            for changed in (
                replace(original, received_at=self.now),
                replace(original, transcription="synthetic alternate text"),
                replace(original, prompt="synthetic alternate prompt"),
                replace(original, model_output="synthetic alternate output"),
            ):
                with self.assertRaises(StorageError) as error:
                    self.store.record(changed)
                for marker in MARKERS:
                    self.assertNotIn(marker, str(error.exception))
        self.assertEqual(stream.getvalue(), "")
        self.assertEqual(self.store.inspect(self.request_id), original)
        self.now = self.received + RETENTION
        self.assertIsNone(self.store.inspect(self.request_id))
        self.assert_content_erased(self.content_path)
        with self.assertRaisesRegex(StorageError, "receipt time"):
            self.store.record(replace(original, received_at=self.now))

    def test_exact_expiry_physical_purge_and_clock_rollback(self) -> None:
        original = replace(self.initial, prompt=PROMPT * 256, model_output=OUTPUT)
        self.store.record(original)
        data = (self.content_path / "content.sqlite3").read_bytes()
        for marker in MARKERS:
            self.assertIn(marker.encode(), data)
        self.now = self.received + RETENTION - timedelta(microseconds=1)
        self.assertEqual(self.store.inspect(self.request_id), original)
        self.assertEqual(self.store.purge(), 0)
        self.now += timedelta(microseconds=1)
        self.assertEqual(self.store.purge(), 1)
        self.assertIsNone(self.store.inspect(self.request_id))
        self.assert_content_erased(self.content_path)

        self.now -= timedelta(days=1)
        restarted = SQLiteContentStore(self.content_path, clock=self.clock)
        restarted.record(original)
        self.assertIsNone(restarted.inspect(self.request_id))
        self.assert_content_erased(self.content_path)

    def test_inspection_checks_expiry_again_before_return(self) -> None:
        self.store.record(self.initial)
        expiry = self.received + RETENTION
        readings = iter((self.received, expiry - timedelta(microseconds=1), expiry))
        store = SQLiteContentStore(self.content_path, clock=lambda: next(readings))
        self.assertIsNone(store.inspect(self.request_id))
        self.assert_content_erased(self.content_path)

    def test_expired_raw_copy_is_purged_on_startup(self) -> None:
        self.store.record(replace(self.initial, prompt=PROMPT, model_output=OUTPUT))
        old = self.root / "synthetic-old-copy"
        shutil.copytree(self.content_path, old)
        self.assertIn(OUTPUT.encode(), (old / "content.sqlite3").read_bytes())
        self.now = self.received + RETENTION
        restarted = SQLiteContentStore(old, clock=self.clock)
        self.assert_content_erased(old)
        self.assertIsNone(restarted.inspect(self.request_id))

    def test_interrupted_rollback_journal_cleared_on_expired_restart(self) -> None:
        self.store.record(replace(self.initial, prompt=PROMPT, model_output=OUTPUT))
        database = self.content_path / "content.sqlite3"
        subprocess.run(
            [
                sys.executable,
                "-I",
                "-B",
                "-c",
                "import os, sqlite3, sys\n"
                "db = sqlite3.connect(sys.argv[1])\n"
                "db.execute('PRAGMA cache_size=1')\n"
                "db.execute('BEGIN IMMEDIATE')\n"
                "db.execute('DELETE FROM content')\n"
                "os._exit(0)\n",
                str(database),
            ],
            check=True,
            capture_output=True,
            timeout=10,
        )
        journal = database.with_name("content.sqlite3-journal")
        self.assertIn(OUTPUT.encode(), journal.read_bytes())
        self.assertEqual(stat.S_IMODE(journal.stat().st_mode), 0o600)
        self.now = self.received + RETENTION
        restarted = SQLiteContentStore(self.content_path, clock=self.clock)
        self.assertIsNone(restarted.inspect(self.request_id))
        self.assert_content_erased(self.content_path)

    def test_independent_connections_can_claim_an_id_once(self) -> None:
        workers = 8
        barrier = Barrier(workers)

        def claim() -> bool:
            barrier.wait(timeout=8)
            return SQLiteRequestLedger(self.ledger_path).claim(self.request_id)

        with ThreadPoolExecutor(max_workers=workers) as pool:
            outcomes = list(pool.map(lambda _: claim(), range(workers)))
        self.assertEqual(outcomes.count(True), 1)
        self.assertFalse(SQLiteRequestLedger(self.ledger_path).claim(self.request_id))
        self.assertIsNone(self.store.inspect(self.request_id))

    def test_metadata_export_and_merge_keep_claims_and_exclude_content(self) -> None:
        self.assertTrue(self.ledger.claim(self.request_id))
        self.store.record(replace(self.initial, prompt=PROMPT, model_output=OUTPUT))
        old = self.ledger.export_metadata()
        self.assertEqual(
            json.loads(old), {"version": 1, "request_ids": [str(self.request_id)]}
        )
        newer = uuid4()
        self.assertTrue(self.ledger.claim(newer))

        self.assertEqual(self.ledger.merge_metadata(old), 0)
        self.assertFalse(self.ledger.claim(newer))
        recovered = SQLiteRequestLedger(self.root / "recovered-ledger")
        backup = self.ledger.export_metadata()
        self.assertEqual(recovered.merge_metadata(backup), 2)
        self.assertFalse(recovered.claim(self.request_id))
        self.assertFalse(recovered.claim(newer))
        self.assertEqual(recovered.merge_metadata(backup), 0)

        old_data = (self.ledger_path / "claims.sqlite3").read_bytes()
        for marker in MARKERS:
            self.assertNotIn(marker.encode(), old_data)
            self.assertNotIn(marker.encode(), old)
            self.assertNotIn(marker.encode(), backup)
        unrelated = uuid4()
        with self.assertRaisesRegex(StorageError, "Invalid request ledger backup"):
            recovered.merge_metadata(
                json.dumps(
                    {"version": 1, "request_ids": [str(unrelated), OUTPUT]},
                ).encode()
            )
        self.assertTrue(recovered.claim(unrelated))

    def test_owner_only_files_and_refusal_of_unsafe_store(self) -> None:
        for directory, filename in (
            (self.content_path, "content.sqlite3"),
            (self.ledger_path, "claims.sqlite3"),
        ):
            self.assertEqual(stat.S_IMODE(directory.stat().st_mode), 0o700)
            self.assertEqual(stat.S_IMODE((directory / filename).stat().st_mode), 0o600)
        insecure = self.root / "insecure"
        insecure.mkdir()
        insecure.chmod(0o755)
        with self.assertRaisesRegex(StorageError, "owner-only"):
            SQLiteContentStore(insecure, clock=self.clock)
        alternate = self.root / "alternate"
        alternate.mkdir(mode=0o700)
        target = self.root / "sentinel"
        target.write_text("synthetic sentinel")
        (alternate / "claims.sqlite3").symlink_to(target)
        with self.assertRaisesRegex(StorageError, "regular file"):
            SQLiteRequestLedger(alternate)
        self.assertEqual(target.read_text(), "synthetic sentinel")
        with self.assertRaisesRegex(StorageError, "UUIDv4"):
            self.ledger.claim(UUID(int=0))


if __name__ == "__main__":
    unittest.main()
