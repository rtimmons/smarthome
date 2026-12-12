"""Validate a model proposal against an independently parsed transcription."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
import json
import re


MAX_TRANSCRIPTION_LENGTH = 320


class Room(StrEnum):
    KITCHEN = "Kitchen"
    BEDROOM = "Bedroom"
    OFFICE = "Office"
    LIVING_ROOM = "Living Room"

    @property
    def entity_id(self) -> str:
        return "climate." + self.value.lower().replace(" ", "_")


class Direction(StrEnum):
    UP = "up"
    DOWN = "down"


@dataclass(frozen=True, slots=True)
class Setpoint:
    room: Room
    fahrenheit: int
    heat_only: bool = False
    direction: Direction | None = None


@dataclass(frozen=True, slots=True)
class ValidatedPlan:
    setpoints: tuple[Setpoint, ...]


class Rejection(StrEnum):
    UNSUPPORTED_TRANSCRIPTION = "unsupported_transcription"
    INVALID_PROPOSAL = "invalid_proposal"
    MODEL_DECLINED = "model_declined"
    PLAN_MISMATCH = "plan_mismatch"


class RejectedPlan(ValueError):
    def __init__(self, reason: Rejection):
        super().__init__(reason.value)
        self.reason = reason


_SMALL_NUMBERS = (
    "zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
    "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen",
    "seventeen", "eighteen", "nineteen",
)
_TENS = ("twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety")
_SPOKEN = {word: value for value, word in enumerate(_SMALL_NUMBERS)}
for tens, tens_word in enumerate(_TENS, start=2):
    _SPOKEN[tens_word] = 10 * tens
    for ones, ones_word in enumerate(_SMALL_NUMBERS[1:10], start=1):
        _SPOKEN[f"{tens_word} {ones_word}"] = 10 * tens + ones

_ROOMS_BY_NAME = {room.value.lower(): room for room in Room}
_ROOM = "(?:" + "|".join(_ROOMS_BY_NAME) + ")"
_PLACE = rf"(?:(?:the|my) )?(?P<room>{_ROOM})"
_ONES = "|".join(_SMALL_NUMBERS[1:10])
_SPOKEN_TENS = "|".join(_TENS)
_SPOKEN_SMALL = "|".join(reversed(_SMALL_NUMBERS))
_NUMBER = rf"(?P<number>[0-9]{{1,2}}|(?:{_SPOKEN_TENS})(?:[ -](?:{_ONES}))?|{_SPOKEN_SMALL})"
_UNIT = r"(?: degrees?(?: fahrenheit| f)?| fahrenheit| f| ?° ?f?)?"
_TEMPERATURE = _NUMBER + _UNIT
_ROOM_FIRST = (
    rf"{_PLACE}(?: thermostat| thermometer| temperature)?"
    rf"(?:(?: (?P<direction>up|down))? (?P<to>to)| at)? {_TEMPERATURE}"
)
_TEMPERATURE_FIRST = rf"{_TEMPERATURE} in {_PLACE}"
_ACTION = r"(?:set|turn|(?P<requires_to>get|bring)|i want|i'd like|i would like) "
_TEMPERATURE_ACTION = r"(?:make it |set (?:(?:the|my) )?(?:(?P<heat>heat)|temperature|thermostat) to )"
_POLITE_QUESTION = re.compile(r"^(?:can|could|will|would) you (?:please )?")
_SUFFIX = re.compile(r"(?: (?:right )?now)?(?:,? please)?$")
_CONNECTOR = re.compile(r"(?:, (?:and )?| and )")
_BARE_ROOM_FIRST = re.compile(_ROOM_FIRST)
_CLAUSES = (
    (re.compile(_TEMPERATURE_ACTION + _TEMPERATURE_FIRST), True),
    (re.compile(_ACTION + _ROOM_FIRST), True),
    (_BARE_ROOM_FIRST, False),
    (re.compile(_TEMPERATURE_FIRST), False),
)
_SMART_PUNCTUATION = str.maketrans({"’": "'", "‐": "-", "‑": "-"})


def _parse_transcription(transcription: str) -> tuple[Setpoint, ...]:
    def unsupported() -> RejectedPlan:
        return RejectedPlan(Rejection.UNSUPPORTED_TRANSCRIPTION)

    if not isinstance(transcription, str) or not 0 < len(transcription) <= MAX_TRANSCRIPTION_LENGTH:
        raise unsupported()
    if not transcription.isprintable():
        raise unsupported()

    text = re.sub(r" +", " ", transcription.translate(_SMART_PUNCTUATION).lower().strip(" "))
    question = text.endswith("?")
    if text[-1:] in {".", "!", "?"}:
        text = text[:-1]
    polite_question = _POLITE_QUESTION.match(text)
    if question and not polite_question:
        raise unsupported()
    text = text[polite_question.end():] if polite_question else text.removeprefix("please ")
    text = _SUFFIX.sub("", text)

    targets: dict[Room, Setpoint] = {}
    position = 0
    explicit = False
    heat_only = False
    while position < len(text):
        for pattern, has_action in _CLAUSES:
            match = pattern.match(text, position)
            if match and (match.end() == len(text) or text[match.end()] in " ,"):
                break
        else:
            raise unsupported()

        if not targets:
            explicit = has_action
        parts = match.groupdict()
        direction = parts.get("direction")
        if not explicit and (polite_question or pattern is not _BARE_ROOM_FIRST or direction):
            raise unsupported()
        if parts.get("requires_to") and not parts.get("to"):
            raise unsupported()
        if has_action:
            heat_only = parts.get("heat") is not None
        room = _ROOMS_BY_NAME[match["room"]]
        if room in targets:
            raise unsupported()
        number = match["number"].replace("-", " ")
        fahrenheit = int(number) if number.isascii() and number.isdecimal() else _SPOKEN[number]
        targets[room] = Setpoint(
            room, fahrenheit, heat_only, Direction(direction) if direction else None
        )

        position = match.end()
        if position == len(text):
            break
        connector = _CONNECTOR.match(text, position)
        if connector:
            position = connector.end()
        elif not explicit and text[position] == " ":
            # Dictation can omit punctuation between terse room/value pairs.
            position += 1
        else:
            raise unsupported()
        if position == len(text):
            raise unsupported()

    if not targets or (not explicit and len(targets) < 2):
        raise unsupported()
    return tuple(targets.values())


def _unique_keys(entries: list[tuple[str, object]]) -> dict[str, object]:
    result = {}
    for key, value in entries:
        if key in result:
            raise RejectedPlan(Rejection.INVALID_PROPOSAL)
        result[key] = value
    return result


def _parse_proposal(proposal: str) -> dict[Room, int]:
    if not isinstance(proposal, str) or not 0 < len(proposal) <= 512:
        raise RejectedPlan(Rejection.INVALID_PROPOSAL)
    try:
        data = json.loads(proposal, object_pairs_hook=_unique_keys)
    except (ValueError, RecursionError):
        raise RejectedPlan(Rejection.INVALID_PROPOSAL) from None
    if not isinstance(data, list) or len(data) > len(Room):
        raise RejectedPlan(Rejection.INVALID_PROPOSAL)
    if not data:
        raise RejectedPlan(Rejection.MODEL_DECLINED)

    targets = {}
    for item in data:
        if not isinstance(item, dict) or len(item) != 1:
            raise RejectedPlan(Rejection.INVALID_PROPOSAL)
        name, value = next(iter(item.items()))
        if name not in Room or type(value) is not int or not 0 <= value <= 99:
            raise RejectedPlan(Rejection.INVALID_PROPOSAL)
        room = Room(name)
        if room in targets:
            raise RejectedPlan(Rejection.INVALID_PROPOSAL)
        targets[room] = value
    return targets


def validate_plan(transcription: str, proposal: str) -> ValidatedPlan:
    """Accept a complete agreement on the supported room/temperature pairs."""
    expected = _parse_transcription(transcription)
    actual = _parse_proposal(proposal)
    if actual != {target.room: target.fahrenheit for target in expected}:
        raise RejectedPlan(Rejection.PLAN_MISMATCH)
    return ValidatedPlan(expected)
