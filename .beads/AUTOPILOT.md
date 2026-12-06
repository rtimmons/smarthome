# Beads autopilot

Follow [repository policy](../AGENTS.md) for Git and operational authority and the [Beads workflow](WORKFLOW.md) for issue writes and handoffs.

## Start or continue

Reconcile in-progress issues, active workers, and Git worktrees once. Preserve dirty or unmerged work. Release a claim only after confirming the owner has stopped, and record what happened.

```sh
bd list --status=in_progress
git worktree list --porcelain
bd ready --unassigned --exclude-label=gt:slot --exclude-type=epic,decision --json
```

Resolve the authorized initiative and its base from the current request, accepted handoff, and Git. Add `--parent <active-epic>` only for a current initiative. Inspect each candidate's dependencies, scope, and owner. End the loop when the authorized queue is empty or a decision is needed.

## Execute and integrate

Handle localized work directly. For useful independent delegation, give each worker one claimed issue, a unique actor, an isolated worktree, explicit file ownership, and focused acceptance checks. Sequence dependent work and candidates that touch the same files or generated outputs. If the tracker uses embedded Dolt, coordinate short `bd` calls so they do not overlap.

Use one coordinator to integrate completed work. Verify the candidate and its required evidence, recheck the integration base, and rerun affected checks when relevant inputs change. Follow the repository's approval and signing rules before Git writes. Record the integrated commit when applicable. Remove only clean, integrated temporary worktrees after preserving their evidence.

## Stop

Stop workers started for this initiative and reconcile their final status. Preserve unfinished branches and worktrees, update their issues with the next step, and leave unrelated claims alone. Report verified outcomes and genuine blockers.
