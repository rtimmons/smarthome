"""Private storage contracts for Index Voice request processing."""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Protocol
from uuid import UUID


class StorageError(RuntimeError):
    """The request store could not safely complete an operation."""


@dataclass(frozen=True, slots=True)
class PrivateContent:
    request_id: UUID
    received_at: datetime
    transcription: str = field(repr=False)
    prompt: str | None = field(default=None, repr=False)
    model_output: str | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        if not isinstance(self.request_id, UUID) or self.request_id.version != 4:
            raise ValueError("Expected a UUIDv4 request ID.")
        if self.received_at.utcoffset() != timedelta(0):
            raise ValueError("Expected an aware UTC receipt time.")


class ContentStore(Protocol):
    def record(self, content: PrivateContent) -> None:
        """Durably save a progressive snapshot without extending its expiry."""

    def inspect(self, request_id: UUID) -> PrivateContent | None:
        """Return private content only before its seven-day expiry."""


class RequestLedger(Protocol):
    def claim(self, request_id: UUID) -> bool:
        """Atomically reserve a metadata-only ID. Return false on every replay."""
