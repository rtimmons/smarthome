# Beads workflow

[Repository policy](../AGENTS.md) defines authority, verification, and live-operation rules. Track all repository work in Beads and reuse hook-loaded context. Run `bd prime` when that context is missing or stale, and `bd where` to confirm which tracker is active.

## Scoped work

Inspect the issue, existing owner, active checkout, and expected changes. Use one issue per meaningful increment. Create one only when no existing issue fits, with a bounded description and a decisive acceptance check.

Before the first write, choose a unique actor such as `codex-<session-id>-<worker>`. Keep the same identity through claim, updates, and closure. Use `BEADS_ACTOR` or pass `--actor` on every write when shells do not retain exports. Each worker gets its own actor. A reviewer leaves the implementation claim with its owner.

```sh
bd show <id>
bd --actor <actor> update <id> --claim
```

Use focused checks that exercise the changed behavior. Delegate only for useful independent progress or to resolve a concrete review question. Give each worker explicit ownership, a candidate or base when relevant, and the expected evidence. Choose the model and effort according to the uncertainty and consequences. Reuse checks on the same candidate unless its relevant environment changed or a concrete concern calls for another run.

## Commit and close out

Scoped Beads-tracked work carries standing permission to stage changes and
create signed commits. Review the explicit paths, staged diff, and commit
message under the repository policy. Commit completed, validated changes
before closing the bead or handing off a finished increment on an open bead.
Record the commit SHA and the checks in the bead. Close work with no Git
changes with evidence of the verified result.

```sh
bd --actor <actor> close <id> --reason="Completed: result and acceptance evidence"
```

Record one concise handoff in the existing issue notes. Include the outcome, actor, changed paths, and relevant base or candidate. Capture any material decision and why it was made. Say what was last verified, how, and when. Use the date and add the time if it matters. For unresolved decisions, note what is still open and who or what can resolve it, if known. Include the next step for unfinished work.

For delegated work or review, add why it was needed and what it established. File follow-ups for concrete work that remains. Close finished issues with evidence and leave in-progress work with an accurate owner and next step.

## Durable context

Keep tasks and execution history in issue notes. Use `bd remember --key <key> "…"` for short reusable facts and distinguish dated observations from current state. Preserve important prior context before condensing it, then check that `bd prime` still includes current memories. Keep binding policy in the repository instructions.

Use [autopilot](AUTOPILOT.md) when explicitly starting or continuing an initiative. Regular scoped work ends after focused validation and handoff.
