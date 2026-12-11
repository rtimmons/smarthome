# Beads autopilot

Follow [repository policy](../AGENTS.md) for Git and operational authority and the [Beads workflow](WORKFLOW.md) for issue writes and handoffs.

## Start or continue

For the timed goal in `AGENTS.md`, set the deadline from the invocation time and
the requested number of minutes. Include startup, validation, integration, and
handoff in the wall-clock budget. Check the time before assigning each batch and
reserve time for closeout.

Reconcile in-progress issues, active workers, and Git worktrees once. Preserve dirty or unmerged work. Release a claim only after confirming the owner has stopped, and record what happened.

```sh
bd list --status=in_progress
git worktree list --porcelain
bd ready --unassigned --exclude-label=gt:slot --exclude-type=epic,decision --json
```

Use the current request, Beads handoff notes, and Git to identify the active
verified handoff, its next actionable step, and the integration base. Prioritize
ready work that advances the handoff. Add `--parent <active-epic>` when querying
ready work for the active initiative's epic.

The timed goal also authorizes claiming independent work from Smarthome's
general ready queue. Use the `bd ready` command above without a parent filter
to fill spare capacity, including when the handoff is blocked or no handoff is
active. Inspect each candidate's dependencies, scope, owner, and required
approvals before claiming it.

## Local helper chats

### Decide whether to invite help

For a timed run, find or create one local run task and claim it as leader.
Record the leader actor, tracker
path and prefix, scope, integration base, UTC start, original deadline, earlier
work cutoff, available slots, invitations and state. Use `running`, `stopping`
and `stopped` in its notes. On `resume` or `keep going`, reconcile that same
run and preserve its deadline. An expired run gets closeout only.

Start solo with native workers. Count independent authorized batches that
can finish before cutoff, allowing for shared files, builds and review time.
Use the current session's actual capacity excluding the leader. If more
capacity would save time, recommend the smallest useful number of extra
local chats, at most five. Keep working if fewer or none join. Never open
helper chats automatically. Give Ryan this prompt with the run ID filled in
once, to paste unchanged into each new local Smarthome chat.

> Join Smarthome run `<run-id>` as a helper. Follow the local Beads autopilot
> instructions. Read the run and its comments, register and wait for the
> leader's assignment. Stop at its cutoff.

### Join and work

- Verify `bd where --json`, `bd show "$run"` and `bd comments "$run" --json`
  against the expected tracker, leader, state and timing. Stop on a mismatch.
  Register a unique stable actor, capacity and reviewer. Reconnect with that
  actor and last event. Only the leader admits helpers. Do not count repeated
  registrations twice. Decline excess and late joins.
- Append events with `bd --actor "$actor" comments add "$run" "$event"`.
  Start each with a unique `actor/sequence`, UTC timestamp and event name.
  Serialize short reads and writes. On contention allow for hooks and retry
  after 1, 2 and 4 seconds. Read back an uncertain write before resending.
  Use the same ID and content, process identical repeats once and stop on a
  conflicting repeat. Stop taking work if access fails.
- The leader issues and revokes numbered assignments, indicating executor,
  bead IDs, scope, worktree, base, checks and cutoff. Reserve shared outputs
  and other conflicting resources for one batch at a time. Helpers acknowledge
  before starting. A helper may delegate within its batch under the same rules
  and must record its workers. Helpers never pull work from the queue.
- Before each claim, the executor rechecks the run, latest assignment, owner
  and readiness. Use `bd --actor "$actor" update "$id" --claim` and verify
  ownership. Stop and report a conflict. Recheck after interruption and
  before changing shared state. Ignore revoked or expired assignments.
- Poll every 15 seconds when awaiting work. Leave after two minutes without
  admission or assignment. While working, check for stop at least every
  30 seconds and bound long calls by the remaining time. Leader and helpers
  check in at least every two minutes. After five minutes without contact,
  stop starting work, halt subagents and preserve unfinished work. A helper
  cannot replace a lost leader.
- Hand off the assignment number, owner, candidate SHA or preserved tree,
  checks, gaps and stopped workers. Request another batch there and leave
  the old scope alone. Once the handoff and shutdown are verified, the leader
  can take custody for integration with
  `bd --actor "$leader" update "$id" --if-assignee "$owner" --if-status in_progress --assignee "$leader"`.
  Recheck ownership before closing. Never force a transfer. To reassign
  unfinished work, first confirm the old owner and workers have stopped,
  preserve their work, revoke the assignment and release the claim with
  owner and status guards. Issue a new number. Silence never releases a claim.

### Capacity and fallback

On December 11, 2026, three fresh Desktop sessions on one trusted checkout
ran three, four and three overlapping workers with default, four-worker and
restored settings. Two workers sampled late in the middle trial. These results
show how many workers ran together. Speedup remains unmeasured. A separate
isolated rehearsal used two helper chats, one subagent and three verified
handoffs. Extra joins, disconnection and lost leader cases were simulated.

The [project setting](../.codex/config.toml) allows up to eight workers for
new sessions when supported. Eight is a planning ceiling. Four was the
largest tested count. Start fewer when appropriate. To return to solo
operation, finish any active helper assignments and omit invitations. Remove
the project worker limit and open a new chat to use the client default.

## Continuous worker pool

At the start of each run check the active approval mode and apply the
[worker selection guidance](WORKFLOW.md#worker-selection-and-approvals).
Choose the model and effort for each batch. Reuse a worker when its scope,
model and reviewer still fit. If approval settings change, reconcile affected
workers before assigning more work to them.

During timed autopilot, the primary agent sets priorities, manages dependencies,
routes approval requests, integrates results, runs combined checks and handles
the final handoff. Delegate investigation, implementation, focused testing,
documentation and signed candidate commits to workers by default.

- Fill available worker slots with independent batches of related beads.
  Start with the active handoff, then draw from the general ready queue.
  Have each worker recheck readiness and claim each bead under its own actor
  only when starting work on that bead.
- Whenever a worker finishes a batch, hands off work or becomes blocked,
  immediately assign the next eligible batch. Reuse the worker when practical
  or refill its slot. Run long checks in the background when possible so
  the coordinator can keep dispatching work and routing approvals.
- Check worker progress throughout the run and investigate stalls promptly.
  Preserve unfinished work, record the blocker on the bead and confirm the
  previous worker has stopped before reassigning its work.
- Stop assigning new work in time to validate, integrate and hand off by
  the deadline.

## Execute and integrate

Give each worker a unique Beads actor, an isolated worktree, explicit file
ownership and focused acceptance checks. Match each worker's effort to the
task's complexity and consequences. Sequence dependent work and candidates
that touch the same files or generated outputs. If the tracker uses embedded
Dolt, coordinate short `bd` calls so they do not overlap.

Use one coordinator to integrate completed work. Verify the candidate and its required evidence, recheck the integration base, and rerun affected checks when relevant inputs change. Use the standing authorization to stage scoped Beads-tracked changes and make signed commits. Record the integrated commit on its bead before closing it. Remove only clean, integrated temporary worktrees after preserving their evidence.

## Operator communication

Keep routine details in Beads. During timed runs, keep progress updates brief
and focused on meaningful changes across the pool. Summarize time remaining,
active workers, completed and blocked beads, and integration status. Flag
significant findings, actionable blockers and decisions that need the operator.
Skip narration of individual commands, test runs, debugging attempts and
intermediate implementation choices.

## Operator requests

Apply the [Human Review check](WORKFLOW.md#human-review) when a blocker or
risky assumption needs Ryan's input. Reserve `human-review` tasks for the
coordinator. When selecting work for other workers, add
`--exclude-label=human-review` to the ready query.

Batch approvals and operator-only steps that can be handled together. Identify
the affected bead and the exact decision or step. For approvals, specify the
target, proposed action, and expected impact. Offer concise, selectable choices
wherever possible. Provide copyable scripts for command-line steps and focused
forms in Safari for browser steps where appropriate. Follow the applicable
approval and browser handoff rules.

Continue independent ready work while operator requests are pending. Resume
dependent work after receiving the required approval or verifying that the
operator completed the required step.

## Stop

Begin closeout when `stop` is requested, the timed deadline requires it, or all
authorized work is complete or blocked.

For a timed run, the leader records `stopping` and requests acknowledgements.
Every chat enforces the original cutoff independently, even without tracker
access. Stop subordinate workers and acknowledge shutdown with preserved work.
Only the leader reconciles claims, routes decisions, integrates and reports.
Record `stopped` with any missing acknowledgements and unresolved owners on
the run task before closing it.

Stop workers started for the run and reconcile their final status. Commit
finished, validated changes and record their SHAs on the beads before handoff.
Preserve unfinished branches and worktrees, update their issues with the next
step and any pending operator requests, and leave unrelated claims alone. Report
verified outcomes and genuine blockers.
