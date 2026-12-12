"""Apply a validated plan through a thermostat transport and verify each target."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from enum import StrEnum
import math
from typing import Protocol

from .plan import Direction, Room, Setpoint, ValidatedPlan


_CALL_TIMEOUT = 3.0
_READBACK_ATTEMPTS = 3
_READBACK_INTERVAL = 0.5


class TransportError(RuntimeError):
    """The thermostat transport could not complete an operation."""


@dataclass(frozen=True, slots=True)
class ThermostatState:
    entity_id: str
    mode: str
    preset: str | None
    unit: str
    target: float | None
    minimum: float | None
    maximum: float | None


class ThermostatTransport(Protocol):
    async def read(self, room: Room) -> ThermostatState:
        """Return current state and bounds for this exact room's thermostat."""

    async def set_temperature(self, room: Room, fahrenheit: int) -> None:
        """Dispatch only this setpoint to this exact room, with no write retries."""


class RoomStatus(StrEnum):
    VERIFIED = "verified"
    PREFLIGHT_UNAVAILABLE = "preflight_unavailable"
    PREFLIGHT_UNSUPPORTED = "preflight_unsupported"
    NOT_ATTEMPTED = "not_attempted"
    WRITE_FAILED = "write_failed"
    READBACK_UNAVAILABLE = "readback_unavailable"
    READBACK_MISMATCH = "readback_mismatch"
    MODE_OR_PRESET_CHANGED = "mode_or_preset_changed"


@dataclass(frozen=True, slots=True)
class RoomResult:
    setpoint: Setpoint
    status: RoomStatus


class Outcome(StrEnum):
    VERIFIED = "verified"
    PARTIAL = "partial"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class ExecutionResult:
    rooms: tuple[RoomResult, ...]

    @property
    def outcome(self) -> Outcome:
        verified = sum(room.status == RoomStatus.VERIFIED for room in self.rooms)
        if not verified:
            return Outcome.FAILED
        return Outcome.VERIFIED if verified == len(self.rooms) else Outcome.PARTIAL


def _finite_temperature(value: object) -> bool:
    return type(value) is int or (type(value) is float and math.isfinite(value))


def _can_write(state: ThermostatState, target: Setpoint) -> bool:
    return (
        state.entity_id == target.room.entity_id
        and state.mode in {"heat", "cool"}
        and (not target.heat_only or state.mode == "heat")
        and state.preset in {None, "none"}
        and state.unit == "°F"
        and all(_finite_temperature(value) for value in (state.target, state.minimum, state.maximum))
        and state.minimum <= state.target <= state.maximum
        and state.minimum <= target.fahrenheit <= state.maximum
        and (target.direction != Direction.UP or target.fahrenheit >= state.target)
        and (target.direction != Direction.DOWN or target.fahrenheit <= state.target)
    )


async def _read(transport: ThermostatTransport, room: Room) -> ThermostatState | None:
    try:
        return await asyncio.wait_for(transport.read(room), timeout=_CALL_TIMEOUT)
    except (TransportError, TimeoutError):
        return None


async def _apply(
    transport: ThermostatTransport, target: Setpoint, initial: ThermostatState
) -> RoomStatus:
    if initial.target == target.fahrenheit:
        return RoomStatus.VERIFIED

    write_failed = False
    try:
        await asyncio.wait_for(
            transport.set_temperature(target.room, target.fahrenheit), timeout=_CALL_TIMEOUT
        )
    except (TransportError, TimeoutError):
        # The device may have accepted a command whose response was lost.
        write_failed = True

    status = RoomStatus.READBACK_UNAVAILABLE
    for attempt in range(_READBACK_ATTEMPTS):
        if attempt:
            await asyncio.sleep(_READBACK_INTERVAL)
        state = await _read(transport, target.room)
        if (
            state is None
            or state.entity_id != target.room.entity_id
            or state.mode in {"unknown", "unavailable"}
        ):
            continue
        if state.mode != initial.mode or state.preset != initial.preset:
            return RoomStatus.MODE_OR_PRESET_CHANGED
        if state.unit != "°F" or not _finite_temperature(state.target):
            continue
        if state.target == target.fahrenheit:
            return RoomStatus.VERIFIED
        status = RoomStatus.READBACK_MISMATCH

    return RoomStatus.WRITE_FAILED if write_failed else status


async def execute(plan: ValidatedPlan, transport: ThermostatTransport) -> ExecutionResult:
    """Preflight every thermostat, then dispatch and verify the setpoints in order."""
    states = {}
    failures = {}
    for target in plan.setpoints:
        state = await _read(transport, target.room)
        if state is None:
            failures[target.room] = RoomStatus.PREFLIGHT_UNAVAILABLE
        elif not _can_write(state, target):
            failures[target.room] = RoomStatus.PREFLIGHT_UNSUPPORTED
        else:
            states[target.room] = state

    if failures:
        return ExecutionResult(tuple(
            RoomResult(target, failures.get(target.room, RoomStatus.NOT_ATTEMPTED))
            for target in plan.setpoints
        ))

    results = []
    for target in plan.setpoints:
        status = await _apply(transport, target, states[target.room])
        results.append(RoomResult(target, status))
    return ExecutionResult(tuple(results))
