"""Storage, inference, and observability boundaries for Index Voice."""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum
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


class CommandMode(StrEnum):
    DRY_RUN = "dry_run"
    EXECUTE = "execute"


class Source(StrEnum):
    TYPED = "typed"
    SHORTCUT = "shortcut"


class Outcome(StrEnum):
    VERIFIED = "verified"
    REJECTED = "rejected"
    PARTIAL = "partial"
    FAILED = "failed"


class ReplyCode(StrEnum):
    UNAUTHORIZED = "unauthorized"
    INVALID_REQUEST = "invalid_request"
    DUPLICATE_REQUEST = "duplicate_request"
    STORAGE_UNAVAILABLE = "storage_unavailable"
    INFERENCE_UNAVAILABLE = "inference_unavailable"
    PLAN_REJECTED = "plan_rejected"
    PLAN_VALIDATED = "plan_validated"
    SETPOINTS_VERIFIED = "setpoints_verified"
    SETPOINTS_PARTIAL = "setpoints_partial"
    SETPOINTS_UNVERIFIED = "setpoints_unverified"
    SERVICE_FAILED = "service_failed"


class ModelVersion(StrEnum):
    QWEN_3_5_2B_Q4_K_M = "qwen3.5-2b-q4_k_m"
    SYNTHETIC_V1 = "synthetic-v1"


class ModelError(RuntimeError):
    def __init__(self, partial_output: str | None = None):
        super().__init__("Local inference failed.")
        self.partial_output = partial_output


@dataclass(frozen=True, slots=True)
class InferenceResult:
    proposal: str = field(repr=False)
    prompt_tokens: int | None = None
    output_tokens: int | None = None


class LocalModel(Protocol):
    @property
    def version(self) -> ModelVersion:
        """Identify the configured local model from the telemetry allowlist."""

    def prepare(self, transcription: str) -> str:
        """Render the exact prompt, including instructions and transcription."""

    async def infer(self, prompt: str) -> InferenceResult:
        """Run the prepared prompt locally and return the raw model proposal."""


class Stage(StrEnum):
    RESERVE = "reserve"
    RETAIN = "retain"
    INFERENCE = "inference"
    VALIDATE = "validate"
    EXECUTE = "execute"
    TOTAL = "total"


@dataclass(frozen=True, slots=True)
class TraceEvent:
    trace_id: UUID
    source: Source
    mode: CommandMode
    model: ModelVersion
    outcome: Outcome
    code: ReplyCode
    timings_ms: tuple[tuple[Stage, int], ...]
    prompt_tokens: int | None
    output_tokens: int | None


class TelemetrySink(Protocol):
    def emit_nowait(self, event: TraceEvent) -> None:
        """Enqueue the allowlisted event or drop it when the bounded queue is full."""
