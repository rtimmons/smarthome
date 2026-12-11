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

Stop workers started for the run and reconcile their final status. Commit
finished, validated changes and record their SHAs on the beads before handoff.
Preserve unfinished branches and worktrees, update their issues with the next
step and any pending operator requests, and leave unrelated claims alone. Report
verified outcomes and genuine blockers.
