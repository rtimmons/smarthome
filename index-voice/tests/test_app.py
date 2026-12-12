import asyncio
from dataclasses import asdict, replace
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
import unittest
from unittest.mock import patch
from uuid import uuid4

from index_voice.app import CommandApp
from index_voice.contracts import (
    CommandMode,
    InferenceResult,
    ModelError,
    ModelVersion,
    Outcome,
    ReplyCode,
    Source,
    Stage,
    StorageError,
)
from index_voice.execution import RoomStatus, ThermostatState, TransportError
from index_voice.plan import Room
from index_voice.retention import RETENTION, SQLiteContentStore, SQLiteRequestLedger


_COMMAND = "SYNTHETIC_COMMAND_TOKEN"
_INSPECTION = "SYNTHETIC_INSPECTION_TOKEN"
_AUTH = f"Bearer {_COMMAND}"
_INSPECT = f"Bearer {_INSPECTION}"
_TRANSCRIPTION = "Turn kitchen thermometer to 72 and bedroom to 71"
_PROPOSAL = '[{"Kitchen": 72}, {"Bedroom": 71}]'


class MemoryLedger:
    def __init__(self):
        self.ids = set()
        self.lock = Lock()
        self.unavailable = False

    def claim(self, request_id):
        with self.lock:
            if self.unavailable:
                raise StorageError("SYNTHETIC_STORAGE_ERROR")
            if request_id in self.ids:
                return False
            self.ids.add(request_id)
            return True


class MemoryContent:
    def __init__(self):
        self.snapshots = {}
        self.fail_on_output = False

    def record(self, content):
        if self.fail_on_output and content.model_output is not None:
            raise StorageError("SYNTHETIC_STORAGE_ERROR")
        self.snapshots[content.request_id] = content

    def inspect(self, request_id):
        return self.snapshots.get(request_id)


class SyntheticModel:
    version = ModelVersion.SYNTHETIC_V1

    def __init__(self):
        self.result = InferenceResult(_PROPOSAL, 152, 14)
        self.prompts = []
        self.failure = None

    def prepare(self, transcription):
        return f"Synthetic system instructions.\n{transcription}"

    async def infer(self, prompt):
        self.prompts.append(prompt)
        if self.failure:
            raise self.failure
        return self.result


class SyntheticThermostats:
    def __init__(self):
        self.calls = []
        self.failing_room = None
        self.before_write = None
        self.states = {
            room: ThermostatState(room.entity_id, "heat", None, "°F", 68, 45, 90)
            for room in (Room.KITCHEN, Room.BEDROOM)
        }

    async def read(self, room):
        self.calls.append(("read", room))
        return self.states[room]

    async def set_temperature(self, room, fahrenheit):
        self.calls.append(("write", room, fahrenheit))
        if self.before_write:
            await self.before_write(room)
        if room == self.failing_room:
            raise TransportError("SYNTHETIC_TRANSPORT_ERROR")
        self.states[room] = replace(self.states[room], target=fahrenheit)

    @property
    def writes(self):
        return [call[1:] for call in self.calls if call[0] == "write"]


class SyntheticTelemetry:
    def __init__(self):
        self.events = []
        self.unavailable = False

    def emit_nowait(self, event):
        if self.unavailable:
            raise RuntimeError("SYNTHETIC_COLLECTOR_ERROR")
        self.events.append(event)


class AppTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.ledger = MemoryLedger()
        self.content = MemoryContent()
        self.model = SyntheticModel()
        self.thermostats = SyntheticThermostats()
        self.telemetry = SyntheticTelemetry()
        self.app = CommandApp(
            command_token=_COMMAND,
            inspection_token=_INSPECTION,
            ledger=self.ledger,
            content=self.content,
            model=self.model,
            thermostats=self.thermostats,
            telemetry=self.telemetry,
        )
        no_poll_delay = patch("index_voice.execution._READBACK_INTERVAL", 0)
        no_poll_delay.start()
        self.addCleanup(no_poll_delay.stop)

    async def shortcut(self, **overrides):
        fields = {"transcription": _TRANSCRIPTION, "mode": "execute", "source": "shortcut"}
        fields.update(overrides)
        if fields["mode"] == "execute":
            fields.setdefault("request_id", str(uuid4()))
        return await self.app.submit_json(_AUTH, json.dumps(fields).encode())

    async def test_typed_and_shortcut_dry_run_share_the_same_validation(self):
        typed = await self.app.submit_text(_AUTH, _TRANSCRIPTION, mode=CommandMode.DRY_RUN)
        shortcut = await self.shortcut(mode="dry_run")

        for reply in (typed, shortcut):
            self.assertEqual(reply.outcome, Outcome.VERIFIED)
            self.assertEqual(reply.code, ReplyCode.PLAN_VALIDATED)
            self.assertEqual(reply.mode, CommandMode.DRY_RUN)
            self.assertEqual(reply.request_id.version, 4)
            self.assertEqual([room.verification for room in reply.rooms], [None, None])
            self.assertEqual(reply.http_status, HTTPStatus.OK)
        self.assertNotEqual(typed.request_id, shortcut.request_id)
        self.assertEqual(typed.rooms, shortcut.rooms)
        self.assertEqual(self.thermostats.calls, [])
        self.assertEqual([event.source for event in self.telemetry.events], [Source.TYPED, Source.SHORTCUT])

    async def test_live_requires_saved_prompt_and_output_before_writing(self):
        request_id = uuid4()

        async def check_saved(room):
            snapshot = self.content.inspect(request_id)
            self.assertEqual(snapshot.transcription, _TRANSCRIPTION)
            self.assertEqual(snapshot.prompt, self.model.prompts[0])
            self.assertEqual(snapshot.model_output, _PROPOSAL)
            self.assertEqual(snapshot.received_at.utcoffset(), timedelta(0))

        self.thermostats.before_write = check_saved
        reply = await self.shortcut(request_id=str(request_id))
        wire = json.loads(json.dumps(reply.as_dict()))
        self.assertEqual(wire, {
            "request_id": str(request_id),
            "trace_id": str(reply.trace_id),
            "mode": "execute",
            "status": "verified",
            "code": "setpoints_verified",
            "message": "All requested setpoints were verified.",
            "rooms": [
                {"room": "Kitchen", "fahrenheit": 72, "verification": "verified"},
                {"room": "Bedroom", "fahrenheit": 71, "verification": "verified"},
            ],
        })
        self.assertEqual(self.thermostats.writes, [(Room.KITCHEN, 72), (Room.BEDROOM, 71)])
        self.assertEqual(self.ledger.ids, {request_id})
        event, = self.telemetry.events
        self.assertEqual(event.trace_id, reply.trace_id)
        self.assertNotEqual(event.trace_id, request_id)
        self.assertEqual(event.mode, CommandMode.EXECUTE)
        self.assertEqual(event.model, ModelVersion.SYNTHETIC_V1)
        self.assertEqual(event.outcome, Outcome.VERIFIED)
        self.assertEqual((event.prompt_tokens, event.output_tokens), (152, 14))
        self.assertEqual(set(dict(event.timings_ms)), set(Stage))
        self.assertTrue(all(elapsed >= 0 for _, elapsed in event.timings_ms))

    async def test_unauthenticated_requests_touch_no_dependencies(self):
        for auth in (None, "Bearer wrong", _INSPECT, f"Bearer {_COMMAND} ", "Bearer ø"):
            with self.subTest(auth=auth):
                reply = await self.app.submit_json(auth, b"not even JSON")
                self.assertEqual(reply.http_status, HTTPStatus.UNAUTHORIZED)
                self.assertIsNone(reply.request_id)
                self.assertEqual(reply.code, ReplyCode.UNAUTHORIZED)
        self.assertEqual(self.ledger.ids, set())
        self.assertEqual(self.model.prompts, [])
        self.assertEqual(self.content.snapshots, {})
        self.assertEqual(self.telemetry.events, [])
        self.assertEqual(self.thermostats.calls, [])

    async def test_protocol_requires_explicit_mode_and_rejects_ambiguous_fields(self):
        request = {"transcription": _TRANSCRIPTION, "mode": "execute"}
        malformed = (
            b'{',
            b'{"transcription":"one","transcription":"two","mode":"execute"}',
            b'{"transcription":"one","mode":"execute","mode":"dry_run"}',
            b'{"transcription":"one","mode":"execute","request_id":null}',
            b'{"transcription":"","mode":"execute"}',
            br'{"transcription":"\ud800","mode":"execute"}',
            b'{"transcription":"one","mode":true}',
            b'{"transcription":"one"}',
            b'{"transcription":"one","mode":"live"}',
            b'{"transcription":"one","mode":"execute","live":true}',
            b'{"transcription":"one","mode":"execute","source":"SYNTHETIC_FREE_TEXT"}',
            b'{"transcription":"one","mode":"execute","request_id":"not-a-uuid"}',
            b'{"transcription":"one","mode":"execute","request_id":"12345678-1234-1234-8234-123456789012"}',
            b'["transcription","mode"]',
            b' ' * 4097,
            json.dumps(request | {"request_id": str(uuid4()).upper()}).encode(),
            json.dumps(request | {"transcription": "a" * 321}).encode(),
        )
        for body in malformed:
            with self.subTest(body=body):
                reply = await self.app.submit_json(_AUTH, body)
                self.assertEqual(reply.http_status, HTTPStatus.BAD_REQUEST)
                self.assertEqual(reply.code, ReplyCode.INVALID_REQUEST)
                self.assertIsNone(reply.request_id)
        self.assertFalse(self.ledger.ids or self.content.snapshots or self.model.prompts)
        self.assertEqual(self.thermostats.calls, [])

    async def test_execution_without_a_retry_id_never_reaches_the_model(self):
        body = json.dumps({"mode": "execute", "transcription": _TRANSCRIPTION}).encode()
        replies = (
            await self.app.submit_text(_AUTH, _TRANSCRIPTION, mode="execute"),
            await self.app.submit_json(_AUTH, body),
            await self.app.submit_json(_AUTH, body),
        )
        for reply in replies:
            self.assertEqual(reply.code, ReplyCode.INVALID_REQUEST)
        self.assertFalse(self.ledger.ids or self.content.snapshots or self.model.prompts)
        self.assertEqual(self.thermostats.calls, [])

    async def test_expiry_and_restart_never_reopen_an_executed_request(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        now = None

        def restart():
            self.app = CommandApp(
                command_token=_COMMAND,
                inspection_token=_INSPECTION,
                ledger=SQLiteRequestLedger(root / "ledger"),
                content=SQLiteContentStore(root / "private", clock=lambda: now or datetime.now(UTC)),
                model=self.model,
                thermostats=self.thermostats,
                telemetry=self.telemetry,
            )

        restart()
        request_id = str(uuid4())
        initial = self.thermostats.states.copy()
        first = await self.shortcut(request_id=request_id)
        self.assertEqual(first.code, ReplyCode.SETPOINTS_VERIFIED)
        receipt = await self.app.inspect(_INSPECT, request_id)
        self.assertEqual(receipt.model_output, _PROPOSAL)
        self.thermostats.states = initial
        now = receipt.received_at + RETENTION
        restart()
        self.assertIsNone(await self.app.inspect(_INSPECT, request_id))
        retry = await self.app.submit_text(
            _AUTH, _TRANSCRIPTION, mode="execute", request_id=request_id
        )
        self.assertEqual(retry.code, ReplyCode.DUPLICATE_REQUEST)
        self.assertEqual(len(self.model.prompts), 1)
        self.assertEqual(len(self.thermostats.writes), 2)

    async def test_request_ids_are_reserved_for_only_one_concurrent_submission(self):
        request_id = str(uuid4())
        left, right = await asyncio.gather(
            self.shortcut(request_id=request_id),
            self.shortcut(request_id=request_id),
        )
        self.assertEqual({left.code, right.code}, {ReplyCode.SETPOINTS_VERIFIED, ReplyCode.DUPLICATE_REQUEST})
        duplicate = left if left.code == ReplyCode.DUPLICATE_REQUEST else right
        self.assertEqual(duplicate.http_status, HTTPStatus.CONFLICT)
        self.assertEqual(self.thermostats.writes, [(Room.KITCHEN, 72), (Room.BEDROOM, 71)])
        self.assertEqual(len(self.model.prompts), 1)
        self.assertEqual(len({event.trace_id for event in self.telemetry.events}), 2)

    async def test_live_dispatch_is_serialized_across_distinct_ids(self):
        write_started = asyncio.Event()
        release = asyncio.Event()

        async def block_first_write(room):
            if len(self.thermostats.writes) == 1:
                write_started.set()
                await release.wait()

        self.thermostats.before_write = block_first_write
        first = asyncio.create_task(self.shortcut())
        try:
            await asyncio.wait_for(write_started.wait(), timeout=1)
            second = asyncio.create_task(self.shortcut())
            with self.assertRaises(TimeoutError):
                await asyncio.wait_for(asyncio.shield(second), timeout=0.03)
        finally:
            release.set()
        left, right = await asyncio.gather(first, second)
        self.assertNotEqual(left.request_id, right.request_id)
        self.assertEqual(left.outcome, Outcome.VERIFIED)
        self.assertEqual(right.outcome, Outcome.VERIFIED)
        self.assertEqual(self.thermostats.writes, [(Room.KITCHEN, 72), (Room.BEDROOM, 71)])

    async def test_upstream_exception_cannot_reopen_an_id_after_a_write_attempt(self):
        async def broken_adapter(room):
            raise RuntimeError("SYNTHETIC_UNEXPECTED_TRANSPORT_ERROR")

        self.thermostats.before_write = broken_adapter
        request_id = str(uuid4())
        reply = await self.shortcut(request_id=request_id)
        self.assertEqual(reply.code, ReplyCode.SERVICE_FAILED)
        self.assertEqual(self.thermostats.writes, [(Room.KITCHEN, 72)])
        self.assertNotIn("SYNTHETIC", json.dumps(reply.as_dict()))
        duplicate = await self.shortcut(request_id=request_id)
        self.assertEqual(duplicate.code, ReplyCode.DUPLICATE_REQUEST)
        self.assertEqual(self.thermostats.writes, [(Room.KITCHEN, 72)])

    async def test_model_rejection_keeps_inspectable_raw_output_without_telemetry_content(self):
        markers = "SYNTHETIC_MALFORMED_MODEL_OUTPUT"
        self.model.result = InferenceResult(markers, True, "SYNTHETIC_NOT_A_TOKEN_COUNT")
        reply = await self.shortcut()

        self.assertEqual(reply.outcome, Outcome.REJECTED)
        self.assertEqual(reply.code, ReplyCode.PLAN_REJECTED)
        self.assertEqual(self.thermostats.calls, [])
        with self.assertRaises(PermissionError):
            await self.app.inspect(_AUTH, str(reply.request_id))
        content = await self.app.inspect(_INSPECT, str(reply.request_id))
        self.assertEqual(content.transcription, _TRANSCRIPTION)
        self.assertEqual(content.prompt, self.model.prompts[0])
        self.assertEqual(content.model_output, markers)
        self.assertNotIn(markers, repr(content))
        self.assertIsNone(await self.app.inspect(_INSPECT, str(uuid4())))
        self.assertIsNone(await self.app.inspect(_INSPECT, "invalid-id"))
        event, = self.telemetry.events
        self.assertIsNone(event.prompt_tokens)
        self.assertIsNone(event.output_tokens)
        event_text = repr(asdict(event))
        serialized = event_text + json.dumps(reply.as_dict())
        for private in (markers, _TRANSCRIPTION, _COMMAND, _INSPECTION):
            self.assertNotIn(private, serialized)
        self.assertNotIn(str(reply.request_id), event_text)

    async def test_inference_failure_retains_prompt_and_any_partial_output(self):
        self.model.failure = ModelError("SYNTHETIC_INTERRUPTED_OUTPUT")
        request_id = str(uuid4())
        reply = await self.shortcut(request_id=request_id)
        self.assertEqual(reply.outcome, Outcome.FAILED)
        self.assertEqual(reply.code, ReplyCode.INFERENCE_UNAVAILABLE)
        content = await self.app.inspect(_INSPECT, request_id)
        self.assertEqual(content.prompt, self.model.prompts[0])
        self.assertEqual(content.model_output, "SYNTHETIC_INTERRUPTED_OUTPUT")
        self.assertEqual(self.thermostats.calls, [])
        retried = await self.shortcut(request_id=request_id)
        self.assertEqual(retried.code, ReplyCode.DUPLICATE_REQUEST)
        self.assertEqual(len(self.model.prompts), 1)

    async def test_unavailable_storage_prevents_live_execution(self):
        self.ledger.unavailable = True
        reply = await self.shortcut()
        self.assertEqual(reply.code, ReplyCode.STORAGE_UNAVAILABLE)
        self.assertEqual(self.model.prompts, [])

        self.ledger.unavailable = False
        self.content.fail_on_output = True
        reply = await self.shortcut()
        self.assertEqual(reply.code, ReplyCode.STORAGE_UNAVAILABLE)
        self.assertEqual(self.thermostats.calls, [])
        self.assertNotIn("SYNTHETIC_STORAGE_ERROR", json.dumps(reply.as_dict()))

    async def test_resending_preview_id_cannot_upgrade_it_to_live(self):
        preview = await self.shortcut(mode="dry_run")
        execute = await self.shortcut(request_id=str(preview.request_id))
        self.assertEqual(execute.code, ReplyCode.DUPLICATE_REQUEST)
        self.assertEqual(self.thermostats.calls, [])

    async def test_partial_result_and_collector_failure_are_independent(self):
        self.thermostats.failing_room = Room.BEDROOM
        self.telemetry.unavailable = True
        reply = await self.shortcut()
        self.assertEqual(reply.outcome, Outcome.PARTIAL)
        self.assertEqual(reply.code, ReplyCode.SETPOINTS_PARTIAL)
        self.assertEqual(
            [room.verification for room in reply.rooms],
            [RoomStatus.VERIFIED, RoomStatus.WRITE_FAILED],
        )
        self.assertNotIn("SYNTHETIC", json.dumps(reply.as_dict()))

    async def test_inference_timeout_leaves_a_receipt_with_the_actual_prompt(self):
        async def hang(prompt):
            self.model.prompts.append(prompt)
            await asyncio.Future()

        self.model.infer = hang
        with patch("index_voice.app._MODEL_TIMEOUT", 0.01):
            reply = await self.shortcut()
        self.assertEqual(reply.code, ReplyCode.INFERENCE_UNAVAILABLE)
        content = await self.app.inspect(_INSPECT, str(reply.request_id))
        self.assertEqual(content.prompt, self.model.prompts[0])
        self.assertIsNone(content.model_output)
        self.assertEqual(self.thermostats.calls, [])
