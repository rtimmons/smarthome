import type { HAScript } from "./scene-generation";

export const ADJUST_BOTH_ROOMS_SCRIPT_ID = "adjust_both_rooms";

const rooms = [
  { key: "kitchen", name: "Kitchen", entityId: "climate.kitchen", field: "kitchen_f" },
  { key: "bedroom", name: "Bedroom", entityId: "climate.bedroom", field: "bedroom_f" },
] as const;

type Room = (typeof rooms)[number];

function attribute(room: Room, name: string): string {
  return `state_attr('${room.entityId}', '${name}')`;
}

function finiteNumber(value: string): string {
  return `(${value} is number and ${value} is not boolean and is_number(${value}))`;
}

function readyMode(room: Room): string {
  return `is_state('${room.entityId}', 'heat')
    and ${attribute(room, "preset_mode")} in (none, 'none')
    and ${attribute(room, "temperature_unit")} == '°F'`;
}

function targetChecks(room: Room) {
  const snapshot = `{% set current = ${attribute(room, "temperature")} %}
{% set lower = ${attribute(room, "min_temp")} %}
{% set upper = ${attribute(room, "max_temp")} %}`;
  const ready = `${readyMode(room)}
    and ${finiteNumber("current")} and ${finiteNumber("lower")} and ${finiteNumber("upper")}
    and lower <= current <= upper`;
  return { snapshot, ready, inRange: `lower <= ${room.field} <= upper` };
}

function preflight(room: Room): string {
  const { snapshot, ready, inRange } = targetChecks(room);
  return `${snapshot}
{{ 'not_ready' if not (${ready}) else 'ready' if ${inRange} else 'outside_bounds' }}`;
}

function dispatch(room: Room) {
  const { snapshot, ready, inRange } = targetChecks(room);
  return {
    sequence: [
      {
        if: `${snapshot}\n{{ ${ready} and ${inRange} and current != ${room.field} }}`,
        then: [
          {
            action: "climate.set_temperature",
            target: { entity_id: room.entityId },
            data: { temperature: `{{ ${room.field} }}` },
            continue_on_error: true,
          },
        ],
      },
    ],
  };
}

function readback(room: Room): string {
  return `{% set current = ${attribute(room, "temperature")} %}
{{ current if ${readyMode(room)} and ${finiteNumber("current")} else none }}`;
}

function returnResult(reason: string, result: string | Record<string, unknown>) {
  return [
    { variables: { result } },
    { stop: reason, response_variable: "result" },
  ];
}

export function generateAdjustBothRoomsScript(): HAScript {
  const invalidInputs = rooms
    .map(
      ({ field }) =>
        `${field} is not defined or not ${finiteNumber(field)} or ${field} != (${field} | int)`
    )
    .join("\n   or ");

  return {
    alias: "Adjust Both Rooms",
    description: "Verify whole Fahrenheit heat setpoints for the kitchen and bedroom.",
    mode: "single",
    fields: Object.fromEntries(
      rooms.map(({ field, name }) => [
        field,
        {
          name: `${name} setpoint`,
          description: "Whole degrees Fahrenheit",
          required: true,
          selector: { number: { mode: "box", step: 1, unit_of_measurement: "°F" } },
        },
      ])
    ),
    sequence: [
      {
        if: `{{ ${invalidInputs} }}`,
        then: returnResult("Invalid room targets.", {
          status: "rejected",
          message: "Enter a whole Fahrenheit setpoint for both rooms.",
          kitchen: { status: "not_attempted", requested_f: null, observed_f: null },
          bedroom: { status: "not_attempted", requested_f: null, observed_f: null },
        }),
      },
      {
        variables: Object.fromEntries(rooms.map((room) => [`${room.key}_preflight`, preflight(room)])),
      },
      {
        if: "{{ kitchen_preflight != 'ready' or bedroom_preflight != 'ready' }}",
        then: returnResult(
          "The two rooms did not pass preflight.",
          `{{ {
  'status': 'rejected',
  'message': 'No setpoints changed. Check Heat mode, Eco and the thermostat bounds.',
  'kitchen': {'status': 'not_attempted' if kitchen_preflight == 'ready' else kitchen_preflight,
              'requested_f': kitchen_f, 'observed_f': none},
  'bedroom': {'status': 'not_attempted' if bedroom_preflight == 'ready' else bedroom_preflight,
              'requested_f': bedroom_f, 'observed_f': none}
} }}`
        ),
      },
      { parallel: rooms.map(dispatch) },
      {
        wait_template: `{{ ${rooms
          .map(
            (room) =>
              `(${readyMode(room)} and ${attribute(room, "temperature")} == ${room.field})`
          )
          .join("\n   and ")} }}`,
        timeout: { seconds: 5 },
        continue_on_timeout: true,
      },
      {
        variables: Object.fromEntries(rooms.map((room) => [`${room.key}_observed`, readback(room)])),
      },
      ...returnResult(
        "Room setpoint readback complete.",
        `{% set kitchen_ok = kitchen_observed == kitchen_f %}
{% set bedroom_ok = bedroom_observed == bedroom_f %}
{% set kitchen_message = ('Kitchen verified at ' ~ (kitchen_f | int) ~ ' degrees.')
  if kitchen_ok else 'Kitchen setpoint unconfirmed.' %}
{% set bedroom_message = ('Bedroom verified at ' ~ (bedroom_f | int) ~ ' degrees.')
  if bedroom_ok else 'Bedroom setpoint unconfirmed.' %}
{{ {
  'status': 'verified' if kitchen_ok and bedroom_ok else 'partial' if kitchen_ok or bedroom_ok else 'failed',
  'message': kitchen_message ~ ' ' ~ bedroom_message,
  'kitchen': {'status': 'verified' if kitchen_ok else 'unconfirmed',
              'requested_f': kitchen_f, 'observed_f': kitchen_observed},
  'bedroom': {'status': 'verified' if bedroom_ok else 'unconfirmed',
              'requested_f': bedroom_f, 'observed_f': bedroom_observed}
} }}`
      ),
    ],
  };
}
