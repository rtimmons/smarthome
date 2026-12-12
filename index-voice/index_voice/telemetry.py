"""Bounded, local persistence for content-free observations."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
import json
from pathlib import Path
from queue import Full, Queue, ShutDown
import sqlite3
from threading import Thread
from uuid import UUID

from .contracts import (
    CommandMode,
    ModelVersion,
    Outcome,
    ReplyCode,
    Source,
    Stage,
    StorageError,
    TraceEvent,
)
from .retention import Clock, _database_path, _timestamp, _transaction, _utc_now


_ENUMS = {
    "source": Source,
    "mode": CommandMode,
    "model": ModelVersion,
    "outcome": Outcome,
    "code": ReplyCode,
}
_VALUES = {
    field: frozenset(item.value for item in enum) for field, enum in _ENUMS.items()
}
_STAGES = frozenset(stage.value for stage in Stage)
_FIELDS = {
    *_ENUMS,
    "trace_id",
    "observed_at",
    "timings_ms",
    "prompt_tokens",
    "output_tokens",
}
_MAX_DURATION_MS = 24 * 60 * 60 * 1_000
_MAX_TOKENS = 65_536
_MAX_EXPORT = 1_000


def _valid_trace_id(value: object) -> bool:
    if type(value) is not str or len(value) != 36:
        return False
    try:
        parsed = UUID(value)
    except ValueError:
        return False
    return parsed.version == 4 and str(parsed) == value


def _allowlisted(value: object) -> dict[str, object] | None:
    if type(value) is not dict or set(value) != _FIELDS:
        return None
    if not _valid_trace_id(value["trace_id"]):
        return None
    observed_at = value["observed_at"]
    if type(observed_at) is not str or len(observed_at) != 32:
        return None
    try:
        if _timestamp(datetime.fromisoformat(observed_at)) != observed_at:
            return None
    except (ValueError, StorageError):
        return None
    for field, allowed in _VALUES.items():
        item = value[field]
        if type(item) is not str or item not in allowed:
            return None
    timings = value["timings_ms"]
    if type(timings) is not dict or not timings.keys() <= _STAGES:
        return None
    if any(
        type(duration) is not int or not 0 <= duration <= _MAX_DURATION_MS
        for duration in timings.values()
    ):
        return None
    for field in ("prompt_tokens", "output_tokens"):
        count = value[field]
        if count is not None and (
            type(count) is not int or not 0 <= count <= _MAX_TOKENS
        ):
            return None
    return value


def _snapshot(event: TraceEvent, observed_at: str) -> bytes | None:
    if type(event) is not TraceEvent or type(event.trace_id) is not UUID:
        return None
    record: dict[str, object] = {
        "trace_id": str(event.trace_id),
        "observed_at": observed_at,
        "prompt_tokens": event.prompt_tokens,
        "output_tokens": event.output_tokens,
    }
    for field, enum in _ENUMS.items():
        item = getattr(event, field)
        if type(item) is not enum:
            return None
        record[field] = item.value
    if type(event.timings_ms) is not tuple or len(event.timings_ms) > len(_STAGES):
        return None
    timings = {}
    for item in event.timings_ms:
        if type(item) is not tuple or len(item) != 2:
            return None
        stage, duration = item
        if type(stage) is not Stage or stage.value in timings:
            return None
        timings[stage.value] = duration
    record["timings_ms"] = timings
    if _allowlisted(record) is None:
        return None
    try:
        return _encode(record)
    except ValueError:
        return None


def _encode(value: object) -> bytes:
    return json.dumps(value, separators=(",", ":")).encode("utf-8")


def _read_payload(payload: object) -> dict[str, object] | None:
    if type(payload) is not bytes:
        return None
    try:
        value = json.loads(payload)
    except (ValueError, RecursionError):
        return None
    return _allowlisted(value)


class SQLiteTelemetrySink:
    """Emit without I/O and keep validated observations in a local SQLite history."""

    def __init__(
        self, directory: Path, *, capacity: int = 128, clock: Clock = _utc_now
    ) -> None:
        if type(capacity) is not int or capacity < 1:
            raise ValueError("Telemetry queue capacity must be positive.")
        self._directory = directory
        self._clock = clock
        self._queue: Queue[bytes] = Queue(maxsize=capacity)
        self._worker = Thread(
            target=self._drain, name="index-voice-telemetry", daemon=True
        )
        self._worker.start()

    def emit_nowait(self, event: TraceEvent) -> None:
        try:
            payload = _snapshot(event, _timestamp(self._clock()))
        except StorageError:
            return
        if payload is None:
            return
        try:
            self._queue.put_nowait(payload)
        except (Full, ShutDown):
            pass

    def close(self, *, timeout: float = 5) -> bool:
        """Stop accepting observations and wait at most timeout seconds for the worker."""
        self._queue.shutdown()
        self._worker.join(timeout)
        return not self._worker.is_alive()

    def _drain(self) -> None:
        while True:
            try:
                payload = self._queue.get()
            except ShutDown:
                return
            try:
                observation = _read_payload(payload)
                if observation is not None:
                    for _ in range(2):
                        try:
                            self._store(observation)
                        except StorageError:
                            continue
                        break
            finally:
                self._queue.task_done()

    @contextmanager
    def _history(self) -> Iterator[sqlite3.Connection]:
        path = _database_path(self._directory, "observations.sqlite3")
        with _transaction(path) as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS observations (
                    trace_id TEXT NOT NULL UNIQUE,
                    observed_at TEXT NOT NULL,
                    payload BLOB NOT NULL
                )"""
            )
            db.execute(
                "CREATE INDEX IF NOT EXISTS observation_time ON observations(observed_at)"
            )
            yield db

    def _store(self, observation: dict[str, object]) -> None:
        with self._history() as db:
            db.execute(
                """INSERT INTO observations (trace_id, observed_at, payload)
                VALUES (?, ?, ?) ON CONFLICT (trace_id) DO NOTHING""",
                (
                    observation["trace_id"],
                    observation["observed_at"],
                    _encode(observation),
                ),
            )

    def lookup(self, trace_id: UUID) -> dict[str, object] | None:
        if type(trace_id) is not UUID or trace_id.version != 4:
            return None
        with self._history() as db:
            row = db.execute(
                "SELECT observed_at, payload FROM observations WHERE trace_id = ?",
                (str(trace_id),),
            ).fetchone()
        if row is None:
            return None
        observed_at, payload = row
        observation = _read_payload(payload)
        if (
            observation is None
            or observation["trace_id"] != str(trace_id)
            or observation["observed_at"] != observed_at
        ):
            return None
        return observation

    def export_json(self, *, limit: int = 100, before: datetime | None = None) -> bytes:
        """Return a bounded recent snapshot for a caller outside the command path."""
        if type(limit) is not int or not 1 <= limit <= _MAX_EXPORT:
            raise ValueError("Telemetry export limit must be between 1 and 1000.")
        cutoff = _timestamp(before) if before is not None else None
        with self._history() as db:
            rows = db.execute(
                """SELECT trace_id, observed_at, payload FROM observations
                WHERE (? IS NULL OR observed_at < ?)
                ORDER BY observed_at DESC, rowid DESC LIMIT ?""",
                (cutoff, cutoff, limit),
            ).fetchall()
        observations = []
        for trace_id, observed_at, payload in rows:
            observation = _read_payload(payload)
            if (
                observation is not None
                and observation["trace_id"] == trace_id
                and observation["observed_at"] == observed_at
            ):
                observations.append(observation)
        return _encode(observations)
