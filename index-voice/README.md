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

A production service still needs local inference, authenticated HTTP routes,
and a Newark MCP adapter qualified for exact target selection and readback.
The transport contract requires the exact entity
ID, mode, preset, unit, target, and bounds. The benchmark established target
readback from MCP. Adapter qualification must check the remaining fields.

## Local request boundary

`CommandApp.submit_text` and `CommandApp.submit_json` accept a command bearer
token and use the same validation and dispatch logic. Pass the token in the
Authorization header when connecting a transport. Before requesting execution,
generate one lowercase UUIDv4 and keep it for all retries of that request.
If the response is lost, reusing that ID prevents a second dispatch. Only a
dry run can omit the ID. Use a new ID to apply a previously previewed plan.
The [local request ledger](retention.md) keeps the claim after private
content expires.

This synthetic Shortcut payload previews a transcription.

```json
{
  "transcription": "Set the kitchen to 71 and the bedroom to 69",
  "request_id": "812d8d4b-abb2-4db7-91e8-dd8b3b67ea0e",
  "mode": "dry_run",
  "source": "shortcut"
}
```

Select `execute` explicitly to run preflight and dispatch. In dry run
responses, `verified` with the code `plan_validated` confirms the plan and
each room's verification field is empty. For execution, the response includes
the readback result for every room. The short `message` can be read aloud.
The response includes a separately generated `trace_id` for operational
lookup and the `request_id` for private inspection.

An operator can inspect a request through `CommandApp.inspect` using its ID
and a distinct inspection token. Storage adapters must enforce seven days
from the original UTC receipt time and save the transcription, actual prompt,
and model output as they become available. The command requires each storage
operation to succeed before proceeding. Operational events carry typed source,
model, mode, outcome, timings, and token counts through a nonblocking sink.
