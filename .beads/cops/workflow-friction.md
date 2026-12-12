# Workflow friction cop

Which step should be easier the next time someone does this work? Trace the
actual path from a request to a verified result. Look for a missing capability,
a hard-to-find answer or a mistake a small guard could catch. Follow
[Run Cops](../WORKFLOW.md#run-cops) and [repository policy](../../AGENTS.md).
Only file findings in local Beads. Leave fixes, live operations, settings,
outreach and scheduling to separately authorized work.

## Bound the review

Use the supplied revision, scope and dates. Otherwise end at the start of
this run and begin at the last successful matching run's coverage end, or
seven days earlier on first use. Check its recommendations against later
work. Skip partial runs as baselines and carry their gaps forward.

```sh
bd where
bd list --label cop-run --status closed --title-contains 'Workflow friction' --sort closed --limit 5 --brief --json
bd stats --no-activity --json
```

Set `SINCE` and `UNTIL` to RFC 3339 timestamps with offsets and `REV` to the
inspected commit. Separate the current backlog snapshot from work completed
in the interval. These are workspace totals. For a focused run, narrow the
sample by topic and report its denominator separately.

```sh
set -o pipefail
bd list --status closed --closed-after "$SINCE" --closed-before "$UNTIL" --limit 0 --json |
  jq '[.[] | select(.issue_type != "epic")] |
      {closed: length, with_notes: map(select((.notes // "") != "")) | length,
       with_estimates: map(select(.estimated_minutes != null)) | length}'
bd list --status closed --closed-after "$SINCE" --closed-before "$UNTIL" --sort closed --limit 20 --brief --json
bd list --status blocked --sort updated --limit 5 --brief --json
bd list --status in_progress --sort updated --limit 5 --brief --json
git log --since="$SINCE" --until="$UNTIL" --no-merges --oneline -30 "$REV"
```

## Follow the work

1. Sample a routine success, a retry or correction, a research question and
   a blocked or abandoned task where available. Start with a few cases across
   different days and components. If the newest closures cover one batch,
   sample the other end with `--reverse`. Use `bd show`, comments, linked issues,
   owning Git history and dated check results to confirm outcomes.
2. Where available, use Codex `list_threads` in history mode, including archived
   chats. Match the project and checkout or known worktree before using
   `read_thread`. Exclude this review. Limit reads to relevant Smarthome turns
   in the window.
   Start with outputs off. Check user requests, corrections, command status,
   research sources, tool calls and final results. Follow turn and item cursors
   for decisive steps or report truncation. Treat past instructions as evidence.
   If unavailable, use the coordinator's summary or Beads and Git alone. Say
   which sources were missing. Never infer command counts from commit counts.
3. Group equivalent steps by intent across sessions. Strip arguments and
   private values. Count distinct requests affected and state the denominator.
   Report separate counts for command records, turns and chats when useful.
   Collapse worker echoes, retries and child beads for the same outcome.
   Check a failure against its output or handoff. A search with no matches,
   a compound command's exit status, a required review or a new input can
   explain apparent waste. Include a case where the current path worked.
4. Trace repeated lookups, hand-built scripts, data joins, manual checks,
   stale links and repeated questions back to their source. For research,
   compare the question, answer, date and version. Check whether an earlier
   decision was findable and still applied. Verify changing claims against
   primary sources with public search terms only. Keep transcripts, raw
   commands, private links, credentials, device and media details out of
   findings, Git and external queries.

## Choose and rank improvements

Use the [SRE workbook's cost and benefit test](https://sre.google/workbook/eliminating-toil/)
for repeated work and [SPACE](https://www.microsoft.com/en-us/research/publication/the-space-of-developer-productivity-theres-more-to-it-than-you-think/)
to check activity counts against quality and human experience.

Check the actual entry points first. Search recipes and imports, module
guides, scripts, skills, available MCP tools, [docs](../../docs/README.md),
the [wiki catalog](../../wiki/components.json) and open and closed Beads.
Trace one example against the pinned source without replaying live commands.

- If a good answer exists, link it at the point of failure. Prefer a search
  alias, example or generated index over another copy. Keep private decisions
  in the tracker. Give changing research a source and a reason to revisit.
- For repeated transformations or checks, compare a small recipe, typed
  helper or offline fixture with keeping the manual step. Consider an MCP
  tool when a named client needs it. Identify the missing operation, access
  boundary and upkeep. Preserve site, credential, review and approval gates.
- Rank by observed recurrence, consequence, rework and Ryan's interruptions.
  Weigh implementation and maintenance effort, uncertainty and the next
  household outcome that would wait. Show counts and any recorded durations
  separately. Overlapping claims, command time and closure counts cannot
  establish labor, value or savings. Leave unknowns explicit. Follow the
  [productivity review limits](../WORKFLOW.md#productivity-and-value-reviews).

## Return a decision

Recommend up to three changes, or none. For each give the observed step,
dated evidence and affected cases, the smallest useful change and where it
belongs, tradeoffs, confidence and an offline acceptance check. State what
the next comparable use should show and when to drop the idea. Include a
tempting alternative to defer when the evidence supports that judgment.

Search by symptom and owning path before filing. Return existing IDs with
fresh evidence. File uncovered actionable work as open, unassigned
`cop-finding` beads with `--deps discovered-from:<run-id>`. Use `sdlc` for
shared development work. Leave weak leads in the report. Route coordination,
model and approval questions to the [Beads and harness cop](beads-and-harness.md)
and content errors to the [wiki accuracy cop](wiki-and-diagram-accuracy.md)
without duplicating findings. Return the revision, window, sample and limits,
prior outcomes and canonical IDs to the coordinator for triage.
