# Human Review cop

Would a short conversation with Ryan unblock important work or prevent
substantial rework? Follow [Run Cops](../WORKFLOW.md#run-cops) at the supplied
revision. In [ordinary triage](../WORKFLOW.md#human-review), the coordinator
uses the same test on the affected work. Discovery ends with a recommendation
and a queued review when warranted. Leave the interview, source beads, code
and live systems alone.

## Decide whether to interrupt

Run the listing commands in
[Find the questions](../HUMAN_REVIEW.md#find-the-questions) without claiming anything.
Check unassigned open and blocked beads, including ordinary tasks and bugs.
Trace dependencies in both directions. Look at current plans and active work
for evidence of assumptions that hinge on those decisions. Check the latest
owner instructions, comments, linked evidence and prior review outcomes.

Name the exact question Ryan can answer now. Require evidence of **either**
condition before recommending a P0.

- **Meaningful work is blocked.** Identify the outcome at a standstill, the
  missing decision, input, agreement or review, and the next step an answer
  enables. One important blocked outcome is enough.
- **A wrong assumption is likely to waste significant effort.** Cite the
  unsupported or conflicting premise, plausible alternative answers and the
  concrete work that would be redone or discarded. For example, two planned
  migrations may assume different recovery requirements. Check before either
  team builds around that assumption.

Exclude explicit holds and deferrals, settled decisions, facts an agent can
verify, purely technical waits and speculative improvements. A status, age,
priority or mention of approval alone is insufficient. If neither condition
holds, report coverage and gaps without creating a review task.

## Queue one interview

Group qualifying questions by decision and rank by impact. Check for an
existing review immediately before filing. Search by label and title, including
active sessions and recent closed reviews.

```sh
bd list --label human-review --limit 0 --json
bd list --title-contains 'Human Review' --all --limit 0 --brief --json
```

Distinguish actual interviews from cop runs and work on this prompt.
Respect held reviews. Drop unchanged questions Ryan already skipped from
automatic scheduling. A direct review can revisit them. Stop if none remain.

Reuse a pending interview across runs. Return its ID and any new evidence
to the coordinator, who adds only missing questions and links to the open,
unassigned P0. Route additions to an active owner.

If there is no pending interview, file **one open, unassigned P0 task**. Set
`brief` to the instruction to run `Human Review` with Ryan using
`.beads/HUMAN_REVIEW.md`, followed by each question, affected IDs, dated
evidence and the outcome at stake. Use `related` links for the affected beads
so the review stays runnable even when they are blocked.

```sh
bd create 'Human Review' --type task --priority 0 --labels human-review,cop-finding \
  --deps "discovered-from:$run_id,$related_links" --description "$brief" \
  --acceptance 'Record decisions, skips and next steps on the affected beads, queue agreed follow-ups, release review claims and summarize the outcome.'
```

Use your own `BEADS_ACTOR`, the supplied cop run ID as `run_id`, and a
comma-separated `related:<id>` list for `related_links`. For inline triage
use the coordinator's actor, just the `human-review` label and
`--deps "$related_links"` without a cop run.

Verify the ID, links and priority with `bd show` and check the new task appears
in `bd ready --unassigned --label human-review --json`. Report coverage, gaps
and the new or existing ID. The coordinator reconciles any duplicates under
[triage](../WORKFLOW.md#triage-and-queue-findings) and recommends `Human Review`
to Ryan with the highest-impact question and why it matters now. Preserve
source priorities and claims. Never start the interview during discovery.
