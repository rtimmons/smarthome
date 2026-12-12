"""Qualify local telemetry with synthetic observations and failures."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, redirect_stderr, redirect_stdout
from dataclasses import replace
from datetime import UTC, datetime, timedelta
import io
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch
from uuid import UUID, uuid4

from index_voice.contracts import (
    CommandMode,
    ModelVersion,
    Outcome,
    PrivateContent,
    ReplyCode,
    Source,
    Stage,
    StorageError,
    TraceEvent,
)
from index_voice.retention import SQLiteContentStore
from index_voice.telemetry import SQLiteTelemetrySink


MARKER = "synthetic-content-marker-3b6001"


def observation() -> TraceEvent:
    return TraceEvent(
        trace_id=uuid4(),
        source=Source.SHORTCUT,
        mode=CommandMode.EXECUTE,
        model=ModelVersion.SYNTHETIC_V1,
        outcome=Outcome.VERIFIED,
        code=ReplyCode.SETPOINTS_VERIFIED,
        timings_ms=((Stage.INFERENCE, 25), (Stage.EXECUTE, 17), (Stage.TOTAL, 42)),
        prompt_tokens=33,
        output_tokens=12,
    )


class TelemetryTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = TemporaryDirectory(prefix="index-voice-telemetry-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.history = self.root / "observations"
        self.now = datetime(2030, 5, 7, tzinfo=UTC)

    def sink(self, *, capacity: int = 128) -> SQLiteTelemetrySink:
        sink = SQLiteTelemetrySink(
            self.history, capacity=capacity, clock=lambda: self.now
        )
        self.addCleanup(sink.close)
        return sink

    def test_one_durable_trace_survives_content_expiry_and_restart(self) -> None:
        raw = SQLiteContentStore(self.root / "private", clock=lambda: self.now)
        request = PrivateContent(uuid4(), self.now, MARKER, MARKER, MARKER)
        raw.record(request)
        sink = self.sink()
        completed = observation()
        sink.emit_nowait(completed)
        sink.emit_nowait(
            replace(completed, outcome=Outcome.FAILED, code=ReplyCode.SERVICE_FAILED)
        )
        self.assertTrue(sink.close())

        self.now += timedelta(days=8)
        self.assertIsNone(raw.inspect(request.request_id))
        restarted = self.sink()
        evidence = restarted.lookup(completed.trace_id)
        self.assertEqual(
            evidence,
            {
                "trace_id": str(completed.trace_id),
                "observed_at": "2030-05-07T00:00:00.000000+00:00",
                "source": "shortcut",
                "mode": "execute",
                "model": "synthetic-v1",
                "outcome": "verified",
                "code": "setpoints_verified",
                "timings_ms": {"inference": 25, "execute": 17, "total": 42},
                "prompt_tokens": 33,
                "output_tokens": 12,
            },
        )
        export = restarted.export_json()
        self.assertEqual(json.loads(export), [evidence])
        self.assertNotIn(MARKER.encode(), export)
        self.assertNotIn(str(request.request_id).encode(), export)
        self.assertNotIn(
            MARKER.encode(), (self.history / "observations.sqlite3").read_bytes()
        )
        newer = observation()
        restarted.emit_nowait(newer)
        self.assertTrue(restarted.close())
        self.assertEqual(
            json.loads(restarted.export_json(limit=1))[0]["trace_id"],
            str(newer.trace_id),
        )
        self.assertEqual(json.loads(restarted.export_json(before=self.now)), [evidence])

    def test_untrusted_values_are_rejected_before_buffering(self) -> None:
        sink = self.sink()
        valid = observation()
        forged = (
            {"transcription": MARKER},
            replace(valid, trace_id=UUID(int=0)),
            replace(valid, source=MARKER),
            replace(valid, mode=MARKER),
            replace(valid, model=MARKER),
            replace(valid, outcome=MARKER),
            replace(valid, code=MARKER),
            replace(valid, timings_ms=((MARKER, 1),)),
            replace(valid, timings_ms=((Stage.TOTAL, MARKER),)),
            replace(valid, timings_ms=((Stage.TOTAL, -1),)),
            replace(valid, timings_ms=((Stage.TOTAL, True),)),
            replace(valid, timings_ms=((Stage.TOTAL, 86_400_001),)),
            replace(valid, timings_ms=((Stage.TOTAL, 1), (Stage.TOTAL, 2))),
            replace(valid, prompt_tokens=True),
            replace(valid, output_tokens=65_537),
        )
        stream = io.StringIO()
        with redirect_stdout(stream), redirect_stderr(stream):
            with patch.object(
                sink._queue, "put_nowait", wraps=sink._queue.put_nowait
            ) as buffered:
                for event in forged:
                    sink.emit_nowait(event)
                buffered.assert_not_called()
                sink.emit_nowait(valid)
                self.assertNotIn(MARKER.encode(), buffered.call_args.args[0])
                # Even a caller bypassing the frozen dataclass cannot change the buffered bytes.
                object.__setattr__(valid, "code", MARKER)
            self.assertTrue(sink.close())
        self.assertEqual(stream.getvalue(), "")
        self.assertEqual(sink.lookup(valid.trace_id)["code"], "setpoints_verified")

    def test_allowlist_is_rechecked_before_storage_and_export(self) -> None:
        sink = self.sink()
        valid = observation()
        forged_id = uuid4()
        sink.emit_nowait(valid)
        self.assertTrue(sink.close())
        saved = sink.lookup(valid.trace_id)
        seeded = {**saved, "trace_id": str(forged_id), "transcription": MARKER}
        payload = json.dumps(seeded).encode()
        forged_time = {**saved, "trace_id": str(uuid4()), "observed_at": MARKER}

        sink = self.sink()
        sink._queue.put_nowait(payload)
        sink._queue.put_nowait(json.dumps(forged_time).encode())
        self.assertTrue(sink.close())
        database = self.history / "observations.sqlite3"
        self.assertNotIn(MARKER.encode(), database.read_bytes())
        self.assertIsNone(sink.lookup(forged_id))

        with closing(sqlite3.connect(database)) as db, db:
            db.execute(
                "INSERT INTO observations VALUES (?, ?, ?)",
                (str(forged_id), saved["observed_at"], payload),
            )
        self.assertIn(MARKER.encode(), database.read_bytes())
        self.assertIsNone(sink.lookup(forged_id))
        self.assertEqual(json.loads(sink.export_json()), [saved])
        self.assertNotIn(MARKER.encode(), sink.export_json())

    def test_full_queue_and_failed_storage_do_not_wait_on_command(self) -> None:
        sink = self.sink(capacity=1)
        started = Event()
        release = Event()
        attempts: list[str] = []

        def fail(event: dict[str, object]) -> None:
            attempts.append(str(event["trace_id"]))
            started.set()
            release.wait(timeout=5)
            raise StorageError(MARKER)

        first, next_event, dropped = (observation() for _ in range(3))
        stream = io.StringIO()
        with (
            redirect_stdout(stream),
            redirect_stderr(stream),
            patch.object(sink, "_store", fail),
        ):
            sink.emit_nowait(first)
            try:
                self.assertTrue(started.wait(timeout=2))
                with ThreadPoolExecutor(max_workers=1) as caller:
                    caller.submit(sink.emit_nowait, next_event).result(timeout=1)
                    caller.submit(sink.emit_nowait, dropped).result(timeout=1)
                self.assertEqual(sink._queue.qsize(), 1)
                self.assertFalse(sink.close(timeout=0))
            finally:
                release.set()
                self.assertTrue(sink.close())
        self.assertEqual(stream.getvalue(), "")
        self.assertEqual(
            attempts, [str(first.trace_id)] * 2 + [str(next_event.trace_id)] * 2
        )
        self.assertEqual(json.loads(sink.export_json()), [])

    def test_unavailable_database_does_not_break_emission(self) -> None:
        self.history.write_text("synthetic unavailable directory")
        sink = self.sink()
        event = observation()
        sink.emit_nowait(event)
        self.assertTrue(sink.close())
        self.assertEqual(self.history.read_text(), "synthetic unavailable directory")
        self.history.unlink()
        available = self.sink()
        available.emit_nowait(event)
        self.assertTrue(available.close())
        self.assertIsNotNone(available.lookup(event.trace_id))

    def test_slow_failed_export_consumer_does_not_delay_local_history(self) -> None:
        sink = self.sink()
        old, new = observation(), observation()
        sink.emit_nowait(old)
        self.assertTrue(sink.close())
        sink = self.sink()
        waiting = Event()
        release = Event()

        def offline_collector(payload: bytes) -> None:
            self.assertEqual(json.loads(payload)[0]["trace_id"], str(old.trace_id))
            waiting.set()
            release.wait(timeout=5)
            raise StorageError("Synthetic collector failure.")

        with ThreadPoolExecutor(max_workers=1) as collector:
            pending = collector.submit(offline_collector, sink.export_json())
            try:
                self.assertTrue(waiting.wait(timeout=2))
                sink.emit_nowait(new)
                self.assertTrue(sink.close())
                self.assertFalse(pending.done())
                self.assertIsNotNone(sink.lookup(old.trace_id))
                self.assertEqual(
                    json.loads(sink.export_json(limit=1))[0]["trace_id"],
                    str(new.trace_id),
                )
            finally:
                release.set()
            with self.assertRaisesRegex(StorageError, "Synthetic collector failure"):
                pending.result(timeout=2)


if __name__ == "__main__":
    unittest.main()
