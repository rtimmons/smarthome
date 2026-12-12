# Index Voice command core

This offline component accepts a narrow set of English requests to change Newark
thermostat setpoints immediately. Supported rooms are the kitchen, bedroom,
office, and living room. Each room needs its own whole Fahrenheit value. The
parser accepts digits, common English number words, and coordinated requests
with or without repeated verbs.

`validate_plan(transcription, proposal)` is the dry-run entry point. It takes
the compact format from the local benchmark, such as
`[{"Office": 68}, {"Bedroom": 72}]`. It compares the entire JSON proposal with
an independent parse of the transcription. Unknown rooms, ambiguous or
unsupported phrasing, negations, mixed actions, queries, scheduled commands,
duplicate rooms, and missing or changed values reject the whole plan.

`execute(plan, transport)` preflights the entire validated plan against exact
thermostat identities, single-setpoint heat or cool mode, preset state,
Fahrenheit units, and current temperature bounds. Heating-only language
requires heat mode. A specified direction must agree with the current
setpoint. The executor sends only the
setpoint. It verifies observed setpoints and reports each room's outcome. It
skips matching targets, retries observations after a write, and leaves a lost
write response for readback to resolve. The test transport simulates all state
and failures in memory.

From this directory, use the repository's pinned Python to run the tests.

```sh
PYENV_VERSION="$(cat ../.python-version)" pyenv exec python -B -m unittest discover -s tests
```

A production service needs local inference, authenticated dry-run and live
routes, durable request deduplication and serialization, a Newark MCP adapter
qualified for exact target selection and readback, private request retention,
and content-free telemetry. The transport contract requires the exact entity
ID, mode, preset, unit, target, and bounds. The benchmark established target
readback from MCP. Adapter qualification must check the remaining fields.
