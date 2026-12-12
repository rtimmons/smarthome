"""Local, separate stores for private request content and dispatch claims."""

from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime, timedelta
import json
import os
from pathlib import Path
import sqlite3
import stat
from uuid import UUID

from .contracts import PrivateContent, StorageError


RETENTION = timedelta(days=7)
Clock = Callable[[], datetime]


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _timestamp(value: datetime) -> str:
    if not isinstance(value, datetime) or value.utcoffset() != timedelta(0):
        raise StorageError("Storage requires an aware UTC timestamp.")
    return value.astimezone(UTC).isoformat(timespec="microseconds")


def _request_key(request_id: UUID) -> str:
    if not isinstance(request_id, UUID) or request_id.version != 4:
        raise StorageError("Storage requires a UUIDv4 request ID.")
    return str(request_id)


def _database_path(directory: Path, name: str) -> Path:
    try:
        directory.mkdir(mode=0o700, exist_ok=True)
        info = directory.lstat()
        if (
            not stat.S_ISDIR(info.st_mode)
            or info.st_uid != os.getuid()
            or info.st_mode & 0o077
        ):
            raise StorageError("Storage directory must be owner-only.")
        database = directory / name
        try:
            fd = os.open(
                database, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600
            )
        except FileExistsError:
            pass
        else:
            os.close(fd)
        info = database.lstat()
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or info.st_mode & 0o077
            or info.st_nlink != 1
        ):
            raise StorageError("Storage database must be an owner-only regular file.")
        return database
    except OSError:
        raise StorageError("Could not prepare local request storage.") from None


@contextmanager
def _transaction(path: Path) -> Iterator[sqlite3.Connection]:
    try:
        with closing(sqlite3.connect(path, timeout=5, isolation_level=None)) as db:
            if db.execute("PRAGMA journal_mode").fetchone() != ("delete",):
                raise StorageError("Storage requires SQLite delete journal mode.")
            db.execute("PRAGMA synchronous=EXTRA")
            db.execute("PRAGMA temp_store=MEMORY")
            db.execute("PRAGMA foreign_keys=ON")
            if db.execute("PRAGMA secure_delete=ON").fetchone() != (1,):
                raise StorageError("SQLite secure deletion is unavailable.")
            with db:
                db.execute("BEGIN IMMEDIATE")
                yield db
    except (sqlite3.Error, OSError, UnicodeError):
        raise StorageError(
            "Could not complete local request storage operation."
        ) from None


def _write_once(previous: str | None, incoming: str | None) -> str | None:
    if previous is None:
        return incoming
    if incoming is not None and incoming != previous:
        raise StorageError("Conflicting private content snapshot.")
    return previous


class SQLiteContentStore:
    """Keep raw text for seven days from the first recorded receipt."""

    def __init__(self, directory: Path, *, clock: Clock = _utc_now) -> None:
        self._path = _database_path(directory, "content.sqlite3")
        self._clock = clock
        with _transaction(self._path) as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS receipts (
                    request_id TEXT PRIMARY KEY,
                    received_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    expired INTEGER NOT NULL DEFAULT 0
                ) WITHOUT ROWID"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS content (
                    request_id TEXT PRIMARY KEY REFERENCES receipts(request_id),
                    transcription TEXT NOT NULL,
                    prompt TEXT,
                    model_output TEXT
                ) WITHOUT ROWID"""
            )
            db.execute(
                "CREATE INDEX IF NOT EXISTS expiry ON receipts(expired, expires_at)"
            )
            self._purge(db, _timestamp(self._clock()))

    @staticmethod
    def _purge(db: sqlite3.Connection, now: str) -> int:
        deleted = db.execute(
            """DELETE FROM content WHERE request_id IN (
                SELECT request_id FROM receipts WHERE expired = 0 AND expires_at <= ?
            )""",
            (now,),
        ).rowcount
        db.execute(
            "UPDATE receipts SET expired = 1 WHERE expired = 0 AND expires_at <= ?",
            (now,),
        )
        return deleted

    def purge(self) -> int:
        """Physically purge expired payloads from the open SQLite store."""
        with _transaction(self._path) as db:
            return self._purge(db, _timestamp(self._clock()))

    def record(self, content: PrivateContent) -> None:
        request_id = _request_key(content.request_id)
        received = _timestamp(content.received_at)
        if not isinstance(content.transcription, str) or any(
            value is not None and not isinstance(value, str)
            for value in (content.prompt, content.model_output)
        ):
            raise StorageError("Invalid private content snapshot.")
        try:
            expiry = _timestamp(content.received_at + RETENTION)
        except OverflowError:
            raise StorageError("Invalid private content receipt time.") from None
        with _transaction(self._path) as db:
            now = _timestamp(self._clock())
            if received > now:
                raise StorageError("Private content receipt is in the future.")
            self._purge(db, now)
            db.execute(
                """INSERT INTO receipts (request_id, received_at, expires_at, expired)
                VALUES (?, ?, ?, ?) ON CONFLICT (request_id) DO NOTHING""",
                (request_id, received, expiry, expiry <= now),
            )
            saved, expired = db.execute(
                "SELECT received_at, expired FROM receipts WHERE request_id = ?",
                (request_id,),
            ).fetchone()
            if saved != received:
                raise StorageError("Conflicting private content receipt time.")
            if expired:
                return
            previous = db.execute(
                "SELECT transcription, prompt, model_output FROM content WHERE request_id = ?",
                (request_id,),
            ).fetchone()
            prompt, output = content.prompt, content.model_output
            if previous is not None:
                if previous[0] != content.transcription:
                    raise StorageError("Conflicting private content snapshot.")
                prompt = _write_once(previous[1], prompt)
                output = _write_once(previous[2], output)
            db.execute(
                """INSERT INTO content (request_id, transcription, prompt, model_output)
                VALUES (?, ?, ?, ?) ON CONFLICT (request_id) DO UPDATE SET
                prompt = excluded.prompt, model_output = excluded.model_output""",
                (request_id, content.transcription, prompt, output),
            )

    def inspect(self, request_id: UUID) -> PrivateContent | None:
        key = _request_key(request_id)
        with _transaction(self._path) as db:
            now = _timestamp(self._clock())
            self._purge(db, now)
            row = db.execute(
                """SELECT received_at, expires_at, transcription, prompt, model_output
                FROM content JOIN receipts USING (request_id)
                WHERE request_id = ? AND expired = 0 AND expires_at > ?""",
                (key, now),
            ).fetchone()
            if row is None:
                return None
            received, expires, transcription, prompt, output = row
            last_check = _timestamp(self._clock())
            if expires <= last_check:
                self._purge(db, last_check)
                return None
            try:
                timestamp = datetime.fromisoformat(received)
            except (TypeError, ValueError):
                raise StorageError("Invalid stored receipt timestamp.") from None
            return PrivateContent(request_id, timestamp, transcription, prompt, output)


_INSERT_CLAIM = (
    "INSERT INTO claims (request_id) VALUES (?) ON CONFLICT (request_id) DO NOTHING"
)


class SQLiteRequestLedger:
    """Store only opaque IDs. A committed claim is never deleted or reused."""

    def __init__(self, directory: Path) -> None:
        self._path = _database_path(directory, "claims.sqlite3")
        with _transaction(self._path) as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS claims (request_id TEXT PRIMARY KEY) WITHOUT ROWID"
            )

    def claim(self, request_id: UUID) -> bool:
        with _transaction(self._path) as db:
            return db.execute(_INSERT_CLAIM, (_request_key(request_id),)).rowcount == 1

    def export_metadata(self) -> bytes:
        """Return only versioned UUID claims for backups."""
        with _transaction(self._path) as db:
            ids = [
                row[0]
                for row in db.execute(
                    "SELECT request_id FROM claims ORDER BY request_id"
                )
            ]
        return json.dumps(
            {"version": 1, "request_ids": ids}, separators=(",", ":")
        ).encode("utf-8")

    def merge_metadata(self, backup: bytes) -> int:
        """Merge a metadata export without dropping more recent local claims."""
        try:
            payload = json.loads(backup)
            if (
                not isinstance(payload, dict)
                or set(payload) != {"version", "request_ids"}
                or type(payload["version"]) is not int
                or payload["version"] != 1
                or not isinstance(payload["request_ids"], list)
            ):
                raise ValueError
            ids = payload["request_ids"]
            if any(
                not isinstance(item, str) or _request_key(UUID(item)) != item
                for item in ids
            ):
                raise ValueError
        except (ValueError, TypeError, StorageError):
            raise StorageError("Invalid request ledger backup.") from None
        with _transaction(self._path) as db:
            return db.executemany(_INSERT_CLAIM, [(item,) for item in ids]).rowcount
