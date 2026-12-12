import asyncio
from collections import deque
from dataclasses import replace
import unittest
from unittest.mock import patch

from index_voice.execution import (
    Outcome,
    RoomStatus,
    ThermostatState,
    TransportError,
    execute,
)
from index_voice.plan import Room, validate_plan


def thermostat(room, target=66):
    return ThermostatState(room.entity_id, "heat", None, "°F", target, 45, 90)


class SimulatedTransport:
    def __init__(self, *rooms):
        self.states = {room: thermostat(room) for room in rooms}
        self.calls = []
        self.next_reads = {}
        self.write_hook = {}

    async def read(self, room):
        self.calls.append(("read", room))
        pending = self.next_reads.get(room)
        result = pending.popleft() if pending else self.states[room]
        if isinstance(result, TransportError):
            raise result
        return result

    async def set_temperature(self, room, fahrenheit):
        self.calls.append(("write", room, fahrenheit))
        hook = self.write_hook.get(room)
        if hook:
            await hook()
        else:
            self.states[room] = replace(self.states[room], target=fahrenheit)

    @property
    def writes(self):
        return [call[1:] for call in self.calls if call[0] == "write"]


class ExecutionTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.transport = SimulatedTransport(Room.KITCHEN, Room.BEDROOM)
        self.plan = validate_plan(
            "Turn the kitchen thermometer to 73 and bedroom to 71",
            '[{"Bedroom": 71}, {"Kitchen": 73}]',
        )
        no_poll_delay = patch("index_voice.execution._READBACK_INTERVAL", 0)
        no_poll_delay.start()
        self.addCleanup(no_poll_delay.stop)

    async def test_checks_all_rooms_before_writing_and_verifies_each(self):
        result = await execute(self.plan, self.transport)
        self.assertEqual(result.outcome, Outcome.VERIFIED)
        self.assertEqual(
            self.transport.calls,
            [
                ("read", Room.KITCHEN),
                ("read", Room.BEDROOM),
                ("write", Room.KITCHEN, 73),
                ("read", Room.KITCHEN),
                ("write", Room.BEDROOM, 71),
                ("read", Room.BEDROOM),
            ],
        )
        self.assertEqual(
            self.transport.states,
            {Room.KITCHEN: thermostat(Room.KITCHEN, 73), Room.BEDROOM: thermostat(Room.BEDROOM, 71)},
        )

    async def test_already_matching_targets_do_not_write_again(self):
        await execute(self.plan, self.transport)
        self.transport.calls.clear()
        result = await execute(self.plan, self.transport)
        self.assertEqual(result.outcome, Outcome.VERIFIED)
        self.assertEqual(self.transport.writes, [])

    async def test_any_unsupported_preflight_blocks_the_entire_plan(self):
        variants = (
            {"entity_id": "climate.other"},
            {"mode": "unavailable"},
            {"mode": "off"},
            {"mode": "heat_cool"},
            {"mode": "auto"},
            {"preset": "eco"},
            {"unit": "°C"},
            {"target": None},
            {"target": float("nan")},
            {"target": True},
            {"minimum": None},
            {"minimum": 80},
            {"maximum": 70},
        )
        for updates in variants:
            with self.subTest(updates=updates):
                transport = SimulatedTransport(Room.KITCHEN, Room.BEDROOM)
                transport.states[Room.BEDROOM] = replace(thermostat(Room.BEDROOM), **updates)
                result = await execute(self.plan, transport)
                self.assertEqual(result.outcome, Outcome.FAILED)
                self.assertEqual([room.status for room in result.rooms], [
                    RoomStatus.NOT_ATTEMPTED,
                    RoomStatus.PREFLIGHT_UNSUPPORTED,
                ])
                self.assertEqual(transport.writes, [])

    async def test_request_for_heat_is_unavailable_in_cool_mode(self):
        self.transport.states[Room.BEDROOM] = replace(
            thermostat(Room.BEDROOM), mode="cool"
        )
        plan = validate_plan(
            "Set the heat to 73 in the kitchen and 71 in the bedroom",
            '[{"Kitchen": 73}, {"Bedroom": 71}]',
        )
        result = await execute(plan, self.transport)
        self.assertEqual(result.outcome, Outcome.FAILED)
        self.assertEqual(result.rooms[1].status, RoomStatus.PREFLIGHT_UNSUPPORTED)
        self.assertEqual(self.transport.writes, [])

    async def test_direction_must_agree_with_current_setpoint(self):
        plan = validate_plan(
            "Get the kitchen up to 73 and bring the bedroom down to 71",
            '[{"Kitchen": 73}, {"Bedroom": 71}]',
        )
        result = await execute(plan, self.transport)
        self.assertEqual(result.outcome, Outcome.FAILED)
        self.assertEqual(result.rooms[1].status, RoomStatus.PREFLIGHT_UNSUPPORTED)
        self.assertEqual(self.transport.writes, [])

        self.transport.states[Room.BEDROOM] = thermostat(Room.BEDROOM, 74)
        result = await execute(plan, self.transport)
        self.assertEqual(result.outcome, Outcome.VERIFIED)
        self.assertEqual(self.transport.writes, [(Room.KITCHEN, 73), (Room.BEDROOM, 71)])

    async def test_preflight_transport_failure_blocks_the_entire_plan(self):
        self.transport.next_reads[Room.KITCHEN] = deque([TransportError("SYNTHETIC_SECRET")])
        result = await execute(self.plan, self.transport)
        self.assertEqual(result.outcome, Outcome.FAILED)
        self.assertEqual([room.status for room in result.rooms], [
            RoomStatus.PREFLIGHT_UNAVAILABLE,
            RoomStatus.NOT_ATTEMPTED,
        ])
        self.assertEqual(self.transport.writes, [])
        self.assertNotIn("SYNTHETIC_SECRET", repr(result))

    async def test_lost_response_can_still_verify_without_retrying_write(self):
        async def lose_response_after_apply():
            self.transport.states[Room.KITCHEN] = thermostat(Room.KITCHEN, 73)
            raise TransportError("SYNTHETIC_SECRET")

        self.transport.write_hook[Room.KITCHEN] = lose_response_after_apply
        result = await execute(self.plan, self.transport)
        self.assertEqual(result.outcome, Outcome.VERIFIED)
        self.assertEqual(self.transport.writes, [(Room.KITCHEN, 73), (Room.BEDROOM, 71)])
        self.assertNotIn("SYNTHETIC_SECRET", repr(result))

    async def test_write_failure_reports_partial_and_keeps_independent_progress(self):
        async def fail_write():
            raise TransportError("SYNTHETIC_SECRET")

        self.transport.write_hook[Room.KITCHEN] = fail_write
        result = await execute(self.plan, self.transport)
        self.assertEqual(result.outcome, Outcome.PARTIAL)
        self.assertEqual([room.status for room in result.rooms], [
            RoomStatus.WRITE_FAILED,
            RoomStatus.VERIFIED,
        ])
        self.assertEqual(self.transport.writes, [(Room.KITCHEN, 73), (Room.BEDROOM, 71)])

    async def test_successful_write_with_readback_mismatch_is_not_verified(self):
        async def accept_without_applying():
            pass

        self.transport.write_hook[Room.KITCHEN] = accept_without_applying
        result = await execute(self.plan, self.transport)
        self.assertEqual(result.outcome, Outcome.PARTIAL)
        self.assertEqual(result.rooms[0].status, RoomStatus.READBACK_MISMATCH)
        self.assertEqual(self.transport.calls.count(("read", Room.KITCHEN)), 4)
        self.assertEqual(self.transport.writes.count((Room.KITCHEN, 73)), 1)

    async def test_readback_retries_transient_failures_and_stale_reads(self):
        async def apply_with_delayed_readback():
            self.transport.next_reads[Room.KITCHEN] = deque([
                TransportError("SYNTHETIC_SECRET"),
                thermostat(Room.KITCHEN),
                thermostat(Room.KITCHEN, 73),
            ])

        self.transport.write_hook[Room.KITCHEN] = apply_with_delayed_readback
        result = await execute(self.plan, self.transport)
        self.assertEqual(result.outcome, Outcome.VERIFIED)
        self.assertEqual(self.transport.calls.count(("read", Room.KITCHEN)), 4)

    async def test_successful_write_with_unavailable_readback(self):
        async def make_readback_unavailable():
            self.transport.next_reads[Room.KITCHEN] = deque([
                replace(thermostat(Room.KITCHEN, 73), mode="unavailable"),
                thermostat(Room.BEDROOM, 73),
                replace(thermostat(Room.KITCHEN, 73), unit="°C"),
            ])

        self.transport.write_hook[Room.KITCHEN] = make_readback_unavailable
        result = await execute(self.plan, self.transport)
        self.assertEqual(result.outcome, Outcome.PARTIAL)
        self.assertEqual(result.rooms[0].status, RoomStatus.READBACK_UNAVAILABLE)
        self.assertEqual(self.transport.writes.count((Room.KITCHEN, 73)), 1)

    async def test_mode_change_is_detected_even_if_the_target_matches(self):
        async def change_mode_and_target():
            self.transport.states[Room.KITCHEN] = replace(
                thermostat(Room.KITCHEN, 73), mode="cool"
            )

        self.transport.write_hook[Room.KITCHEN] = change_mode_and_target
        result = await execute(self.plan, self.transport)
        self.assertEqual(result.outcome, Outcome.PARTIAL)
        self.assertEqual(result.rooms[0].status, RoomStatus.MODE_OR_PRESET_CHANGED)

    async def test_hung_transport_has_a_bounded_call(self):
        async def hang():
            await asyncio.Future()

        self.transport.write_hook[Room.KITCHEN] = hang
        with patch("index_voice.execution._CALL_TIMEOUT", 0.01):
            result = await execute(self.plan, self.transport)
        self.assertEqual(result.outcome, Outcome.PARTIAL)
        self.assertEqual(result.rooms[0].status, RoomStatus.WRITE_FAILED)
        self.assertEqual(self.transport.writes.count((Room.KITCHEN, 73)), 1)
