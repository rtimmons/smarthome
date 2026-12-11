# Human Review

Run this interview with Ryan when he says `Human Review` or the coordinator
selects a queued `human-review` task. The goal is to resolve as many real
decisions as possible with as little of Ryan's time as possible. Follow
[repository policy](../AGENTS.md) and the [Beads workflow](WORKFLOW.md).
Limit changes to local Beads. Leave implementation for later.

## Find the questions

Use the same unique `BEADS_ACTOR` throughout. Check for a queued review first.
Claim the open, unassigned interview task if available and keep it for the
session. Avoid a second interview if one is active. Start with the cited
decisions, then cover the remaining eligible work within Ryan's requested
scope. A direct review can work from the source beads alone.

```sh
bd where
bd list --label human-review --limit 0 --json
bd list --status open,blocked --no-assignee --limit 0 --json \
  --exclude-label=gt:slot --exclude-label=cop-run --exclude-label=human-review
```

Consider every issue type. Read the latest notes, comments, dependencies,
related work and acceptance criteria with `bd show` and `bd comments`.
Check relevant sources and prior decisions. Respect explicit holds, deferrals
and instructions about when to ask. Eliminate settled questions and anything
you can resolve independently. Keep only decisions, missing facts, agreements,
approvals or reviews Ryan can advance now.

Group by the actual decision. Rank by what an answer unlocks, wasted effort it
could prevent and how many beads it informs. For example, one answer about
what must work during an outage can guide several recovery and client choices.
Keep separate choices independent, especially approvals.

## Ask and adapt

Recheck each source and remember its status. Claim only the current batch.
For an open bead use `bd update "$id" --claim`. For a blocked bead reserve it
without clearing the blocker. If ownership or status changed, recheck and
leave another actor's work alone.

```sh
bd update "$id" --if-status blocked --if-assignee '' --assignee "$BEADS_ACTOR"
```

- Use the multiple-choice input tool. Ask up to three related questions per
  round. Ask one when its answer determines what comes next or the bead
  calls for an individual interview.
- Say what changes with the answer and identify the affected beads. Give
  concise alternatives, your recommendation and the main trade-off in plain
  language. For approvals specify the exact target, action and impact.
- Include **Skip** on every question. Invite free text for another choice,
  a correction or a question such as “What do you mean by offline?” Use the
  built-in text field when available.
- Wait for actual answers. Address questions, check objections and revise
  the choices as needed. Record requested revisions as pending. Ask again
  only about what remains unclear. Never infer agreement from a default,
  silence, a question or a partial answer.
- Apply feedback across the batch and upcoming questions. Drop redundant
  questions. Confirm the scope before extending an ambiguous answer.
  **Skip** passes on that question for this session only.

## Record each round and finish

Append dated decisions, rationale, affected IDs, outstanding blockers and
next steps to each relevant bead. Recheck and reserve any newly implicated
eligible bead before updating it. Route information for active owners through
the handoff. Preserve earlier evidence and distinguish proposals from decisions.
Keep sensitive details out of the interview and notes.

Close only beads whose acceptance criteria are verified. Reuse or queue linked
follow-ups for agreed work. Release unfinished source beads after each round.
Return actionable work to `open` and keep blocked work `blocked` until its
actual blocker clears. For a skip or interruption, restore the previous status
and leave a short handoff. Guard releases against changes by other actors.

```sh
bd update "$id" --if-assignee "$BEADS_ACTOR" --if-status "$current" \
  --assignee '' --status "$next" --append-notes "$handoff"
```

Continue until Ryan stops or no actionable questions remain. Recheck the
updated beads and your claims. On a queued review, record the disposition of
each question and close the interview task when covered, including skips.
If interrupted, release the task with the remaining questions for resumption.
Summarize decisions, work unlocked, follow-up IDs and questions still open.
All separate live, publishing and operator-only approvals still apply.
