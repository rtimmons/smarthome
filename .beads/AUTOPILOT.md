# Beads autopilot

Follow [repository policy](../AGENTS.md) for Git and operational authority and the [Beads workflow](WORKFLOW.md) for issue writes and handoffs.

## Start or continue

For the timed goal in `AGENTS.md`, set the deadline from the invocation time and
the requested number of minutes. Include startup, validation, integration, and
handoff in the wall-clock budget. Check the time before claiming each batch and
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

## Execute and integrate

Claim ready issues in batches that can progress independently. Handle localized
work directly. For useful independent delegation, give each sub-agent one claimed
issue, a unique actor, an isolated worktree, explicit file ownership, and focused
acceptance checks. Match each sub-agent's effort to the task's complexity and
consequences. Sequence dependent work and candidates that touch the same files or
generated outputs. If the tracker uses embedded Dolt, coordinate short `bd` calls
so they do not overlap.

Use one coordinator to integrate completed work. Verify the candidate and its required evidence, recheck the integration base, and rerun affected checks when relevant inputs change. Use the standing authorization to stage scoped Beads-tracked changes and make signed commits. Record the integrated commit on its bead before closing it. Remove only clean, integrated temporary worktrees after preserving their evidence.

## Operator requests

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
