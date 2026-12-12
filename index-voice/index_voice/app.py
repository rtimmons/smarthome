"""Authenticated in-process boundary for typed commands and Shortcut JSON."""

from __future__ import annotations

import asyncio
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
import hmac
from http import HTTPStatus
import json
import re
from time import monotonic_ns
from uuid import UUID, uuid4

from .contracts import (
    CommandMode,
    ContentStore,
    LocalModel,
    ModelError,
    ModelVersion,
    Outcome,
    PrivateContent,
    ReplyCode,
    RequestLedger,
    Source,
    Stage,
    StorageError,
    TelemetrySink,
    TraceEvent,
)
from .execution import RoomStatus, ThermostatTransport, execute
from .plan import MAX_TRANSCRIPTION_LENGTH, RejectedPlan, Room, validate_plan


_MAX_BODY_BYTES = 4096
_MODEL_TIMEOUT = 60.0
_BEARER_TOKEN = re.compile(r"[A-Za-z0-9._~+/-]+=*")
_FIELDS = {"transcription", "request_id", "mode", "source"}
_MESSAGES = {
    ReplyCode.UNAUTHORIZED: "Authentication required.",
    ReplyCode.INVALID_REQUEST: "The request is invalid.",
    ReplyCode.DUPLICATE_REQUEST: "This request ID has already been used.",
    ReplyCode.STORAGE_UNAVAILABLE: "Request storage is unavailable.",
    ReplyCode.INFERENCE_UNAVAILABLE: "The local model is unavailable.",
    ReplyCode.PLAN_REJECTED: "This request could not be validated.",
    ReplyCode.PLAN_VALIDATED: "Dry run validated.",
    ReplyCode.SETPOINTS_VERIFIED: "All requested setpoints were verified.",
    ReplyCode.SETPOINTS_PARTIAL: "Some requested setpoints were verified.",
    ReplyCode.SETPOINTS_UNVERIFIED: "The requested setpoints could not be verified.",
    ReplyCode.SERVICE_FAILED: "The command could not be completed.",
}
_HTTP_STATUS = {
    ReplyCode.UNAUTHORIZED: HTTPStatus.UNAUTHORIZED,
    ReplyCode.INVALID_REQUEST: HTTPStatus.BAD_REQUEST,
    ReplyCode.DUPLICATE_REQUEST: HTTPStatus.CONFLICT,
}


@dataclass(frozen=True, slots=True)
class RoomReply:
    room: Room
    fahrenheit: int
    verification: RoomStatus | None = None


@dataclass(frozen=True, slots=True)
class CommandReply:
    outcome: Outcome
    code: ReplyCode
    request_id: UUID | None = None
    mode: CommandMode | None = None
    rooms: tuple[RoomReply, ...] = ()
    trace_id: UUID | None = None

    @property
    def http_status(self) -> HTTPStatus:
        return _HTTP_STATUS.get(self.code, HTTPStatus.OK)

    def as_dict(self) -> dict[str, object]:
        return {
            "request_id": str(self.request_id) if self.request_id else None,
            "trace_id": str(self.trace_id) if self.trace_id else None,
            "mode": self.mode,
            "status": self.outcome,
            "code": self.code,
            "message": _MESSAGES[self.code],
            "rooms": [
                {"room": room.room, "fahrenheit": room.fahrenheit, "verification": room.verification}
                for room in self.rooms
            ],
        }


@dataclass(frozen=True, slots=True)
class _Request:
    request_id: UUID
    transcription: str = field(repr=False)
    mode: CommandMode
    source: Source


@dataclass(slots=True)
class _Measurements:
    durations: dict[Stage, int] = field(default_factory=dict)
    prompt_tokens: int | None = None
    output_tokens: int | None = None

    @contextmanager
    def time(self, stage: Stage):
        started = monotonic_ns()
        try:
            yield
        finally:
            self.durations[stage] = self.durations.get(stage, 0) + monotonic_ns() - started


def _parse_uuid(value: object) -> UUID:
    if not isinstance(value, str) or len(value) != 36:
        raise ValueError("Expected a canonical UUIDv4 request ID.")
    result = UUID(value)
    if result.version != 4 or str(result) != value:
        raise ValueError("Expected a canonical UUIDv4 request ID.")
    return result


def _parse_request(data: object) -> _Request:
    if not isinstance(data, dict) or not data.keys() <= _FIELDS:
        raise ValueError("Invalid request fields.")
    transcription = data.get("transcription")
    if (
        not isinstance(transcription, str)
        or not 0 < len(transcription) <= MAX_TRANSCRIPTION_LENGTH
        or not transcription.strip()
    ):
        raise ValueError("Invalid transcription.")
    transcription.encode("utf-8")
    mode = CommandMode(data.get("mode"))
    # A retry after a lost response must carry the same ID as the first dispatch.
    if mode is CommandMode.EXECUTE and "request_id" not in data:
        raise ValueError("Execution requires a request ID.")
    return _Request(
        request_id=_parse_uuid(data["request_id"]) if "request_id" in data else uuid4(),
        transcription=transcription,
        mode=mode,
        source=Source(data.get("source", Source.TYPED)),
    )


def _unique_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("Duplicate request field.")
    return data


def _authorized(authorization: str | None, expected_token: str) -> bool:
    if not isinstance(authorization, str) or not authorization.isascii():
        return False
    scheme, _, token = authorization.partition(" ")
    return scheme.lower() == "bearer" and hmac.compare_digest(token, expected_token)


def _token_count(value: object) -> int | None:
    return value if type(value) is int and 0 <= value <= 65536 else None


class CommandApp:
    def __init__(
        self,
        *,
        command_token: str,
        inspection_token: str,
        ledger: RequestLedger,
        content: ContentStore,
        model: LocalModel,
        thermostats: ThermostatTransport,
        telemetry: TelemetrySink,
    ):
        if (
            not _BEARER_TOKEN.fullmatch(command_token)
            or not _BEARER_TOKEN.fullmatch(inspection_token)
            or hmac.compare_digest(command_token, inspection_token)
        ):
            raise ValueError("Configure distinct command and inspection bearer tokens.")
        model_version = model.version
        if not isinstance(model_version, ModelVersion):
            raise ValueError("Configure an allowlisted model version.")
        self._command_token = command_token
        self._inspection_token = inspection_token
        self._ledger = ledger
        self._content = content
        self._model = model
        self._model_version = model_version
        self._thermostats = thermostats
        self._telemetry = telemetry
        self._execution_lock = asyncio.Lock()

    async def submit_text(
        self,
        authorization: str | None,
        transcription: str,
        *,
        mode: CommandMode | str,
        request_id: str | None = None,
    ) -> CommandReply:
        if not _authorized(authorization, self._command_token):
            return CommandReply(Outcome.REJECTED, ReplyCode.UNAUTHORIZED)
        fields = {"transcription": transcription, "mode": mode}
        if request_id is not None:
            fields["request_id"] = request_id
        return await self._submit_authenticated(fields)

    async def submit_json(self, authorization: str | None, body: bytes) -> CommandReply:
        if not _authorized(authorization, self._command_token):
            return CommandReply(Outcome.REJECTED, ReplyCode.UNAUTHORIZED)
        if not isinstance(body, bytes) or len(body) > _MAX_BODY_BYTES:
            return CommandReply(Outcome.REJECTED, ReplyCode.INVALID_REQUEST)
        try:
            fields = json.loads(body.decode("utf-8"), object_pairs_hook=_unique_fields)
        except (ValueError, RecursionError):
            return CommandReply(Outcome.REJECTED, ReplyCode.INVALID_REQUEST)
        return await self._submit_authenticated(fields)

    async def inspect(self, authorization: str | None, request_id: str) -> PrivateContent | None:
        if not _authorized(authorization, self._inspection_token):
            raise PermissionError("Private inspection requires authentication.")
        try:
            canonical_id = _parse_uuid(request_id)
        except ValueError:
            return None
        try:
            return await asyncio.to_thread(self._content.inspect, canonical_id)
        except StorageError:
            raise StorageError("Private request content is unavailable.") from None

    async def _submit_authenticated(self, fields: object) -> CommandReply:
        started = monotonic_ns()
        received_at = datetime.now(UTC)
        try:
            request = _parse_request(fields)
        except (ValueError, TypeError):
            return CommandReply(Outcome.REJECTED, ReplyCode.INVALID_REQUEST)
        receipt = PrivateContent(request.request_id, received_at, request.transcription)
        measures = _Measurements()
        trace_id = uuid4()
        reply = CommandReply(Outcome.FAILED, ReplyCode.SERVICE_FAILED, request.request_id, request.mode)
        try:
            reply = await self._process(request, receipt, measures)
        except StorageError:
            reply = replace(reply, code=ReplyCode.STORAGE_UNAVAILABLE)
        except ModelError:
            reply = replace(reply, code=ReplyCode.INFERENCE_UNAVAILABLE)
        except Exception:
            # Keep dependency errors and their payloads out of public replies and traces.
            pass
        finally:
            measures.durations[Stage.TOTAL] = monotonic_ns() - started
            self._report(trace_id, request, reply, measures)
        return replace(reply, trace_id=trace_id)

    async def _process(
        self, request: _Request, receipt: PrivateContent, measures: _Measurements
    ) -> CommandReply:
        request_id, mode = request.request_id, request.mode
        with measures.time(Stage.RESERVE):
            claimed = await asyncio.to_thread(self._ledger.claim, request_id)
        if not claimed:
            return CommandReply(Outcome.REJECTED, ReplyCode.DUPLICATE_REQUEST, request_id, mode)

        with measures.time(Stage.RETAIN):
            await asyncio.to_thread(self._content.record, receipt)
        with measures.time(Stage.INFERENCE):
            prompt = self._model.prepare(request.transcription)
        receipt = replace(receipt, prompt=prompt)
        with measures.time(Stage.RETAIN):
            await asyncio.to_thread(self._content.record, receipt)
        try:
            with measures.time(Stage.INFERENCE):
                inference = await asyncio.wait_for(self._model.infer(prompt), timeout=_MODEL_TIMEOUT)
        except TimeoutError:
            raise ModelError() from None
        except ModelError as error:
            if error.partial_output is not None:
                with measures.time(Stage.RETAIN):
                    await asyncio.to_thread(
                        self._content.record, replace(receipt, model_output=error.partial_output)
                    )
            raise
        measures.prompt_tokens = _token_count(inference.prompt_tokens)
        measures.output_tokens = _token_count(inference.output_tokens)
        with measures.time(Stage.RETAIN):
            await asyncio.to_thread(
                self._content.record, replace(receipt, model_output=inference.proposal)
            )
        with measures.time(Stage.VALIDATE):
            try:
                plan = validate_plan(request.transcription, inference.proposal)
            except RejectedPlan:
                return CommandReply(Outcome.REJECTED, ReplyCode.PLAN_REJECTED, request_id, mode)

        if mode == CommandMode.DRY_RUN:
            rooms = tuple(RoomReply(item.room, item.fahrenheit) for item in plan.setpoints)
            return CommandReply(Outcome.VERIFIED, ReplyCode.PLAN_VALIDATED, request_id, mode, rooms)

        with measures.time(Stage.EXECUTE):
            async with self._execution_lock:
                result = await execute(plan, self._thermostats)
        code = {
            Outcome.VERIFIED: ReplyCode.SETPOINTS_VERIFIED,
            Outcome.PARTIAL: ReplyCode.SETPOINTS_PARTIAL,
            Outcome.FAILED: ReplyCode.SETPOINTS_UNVERIFIED,
        }[result.outcome]
        rooms = tuple(
            RoomReply(item.setpoint.room, item.setpoint.fahrenheit, item.status)
            for item in result.rooms
        )
        return CommandReply(result.outcome, code, request_id, mode, rooms)

    def _report(
        self, trace_id: UUID, request: _Request, reply: CommandReply, measures: _Measurements
    ) -> None:
        event = TraceEvent(
            trace_id=trace_id,
            source=request.source,
            mode=request.mode,
            model=self._model_version,
            outcome=reply.outcome,
            code=reply.code,
            timings_ms=tuple((stage, ns // 1_000_000) for stage, ns in measures.durations.items()),
            prompt_tokens=measures.prompt_tokens,
            output_tokens=measures.output_tokens,
        )
        try:
            self._telemetry.emit_nowait(event)
        except Exception:
            # The sink is outside the command result.
            pass
