# Beads and harness cop

Which parts of the workflow earn the time Ryan and the agents spend? Where
could the same effort deliver more value? Review the supplied checkout and
revision under the [Run Cops workflow](../WORKFLOW.md#run-cops).
Read [AGENTS.md](../../AGENTS.md), [worker selection](../WORKFLOW.md#worker-selection-and-approvals)
and [autopilot](../AUTOPILOT.md). Respect the requested scope and time window.
Only write new findings to local Beads. Leave settings, assignments, source,
live systems and schedules alone. Do not launch workers or approval probes.

## Sample actual work

Find the last completed audit with coverage notes. Compare its recommendations
and follow-up IDs against what shipped and the results since then. Default to
the period since that audit's coverage ended, or the last 14 days on first use.
Use an explicit date or RFC 3339 timestamp for `SINCE`.

```sh
bd where
bd --version
bd list --label cop-run --status closed --title-contains 'Beads and harness' --sort closed --limit 3 --brief --json
bd list --status closed --closed-after "$SINCE" --sort closed --limit 20 --brief --json
bd list --status blocked --sort updated --limit 5 --brief --json
bd list --status in_progress --sort updated --limit 5 --brief --json
```

If the newest 20 closures cluster in one batch, repeat the closed-work query
with `--reverse --limit 5` in place of `--limit 20` to sample the other end
of the window. Deduplicate IDs and exclude the audit itself.
Use `bd show` on a few contrasting cases. Include an ordinary success,
a delegated batch and a retry, delay or operator handoff where available.
Cross-check the notes against the owning Git history, validation results
and dated receipts. Apply the rules in force at the time of each decision.
Distinguish candidate and integrated commits, work with
no Git changes and legitimate operator waits. Report the sample size, limits
and gaps. With sparse history, audit current controls and label what is unknown.

## Compare outcomes and effort

For the sampled cases, use only evidence already recorded. Compare expected
and realized value. Identify who benefited and what they actually confirmed.
Distinguish delivered results from activity counts. Missing feedback or
measurements are unknown. A closed bead alone cannot establish satisfaction.

Where the evidence allows, compare estimates of work and complexity with
actual effort and observed complexity. Preserve the original forecast, flag scope
changes and separate retrospective estimates. Distinguish elapsed time from
combined worker effort. Include retries, review time, interruptions and
decisions Ryan had to make. A faster run can cost more human attention.
Do not invent scores, reconstruct estimates from outcomes or request new
ratings. Follow the [productivity review boundaries](../WORKFLOW.md#productivity-and-value-reviews).

## Compare intent with evidence

- **Execution.** Trace readiness, ownership, dependencies, scope, worker
  briefs, worktree isolation, shared outputs, signed integration, validation
  and closeout. Look for repeated setup, idle workers with eligible work,
  duplicate checks on identical inputs, lost context after compaction and
  handoffs that needed reconstruction. Check `.codex/hooks.json`, `bd prime`
  and the relevant skills, wrappers or tools when they explain a pattern.
- **Model and effort.** Refresh the available model and effort list with
  `list_agent_models` if available. Compare the role guidance, explicit user
  choices and actual coordinator and worker settings. Check whether the work
  warranted the model, context and effort. Look for avoidable rework, slow
  routine checks or jobs needing deeper review. Use comparable tasks and
  recorded time or usage where available. Do not infer cost from a model name.
- **Permissions.** Verify the helper and wrapper match the supplied revision.
  Use only `./update.sh --check` and `./update.sh --session current`. The first checks
  saved defaults. The second describes this cop's own thread. Compare initial,
  turn and current reviewers, sandbox and policy with the parent's evidence
  and recent worker results. Distinguish automatic decisions, manual dialogs,
  denials, deliberate overrides and operator consent. Confirm the route from
  reviewer evidence. If proof is missing, suggest the separate
  [verification procedure](../WORKFLOW.md#verify-codex-approvals) when useful.
  Preserve least privilege, site rules, signing controls and human gates.
- **Changes since the last audit.** Check the installed desktop, runtime and
  Beads versions separately. Consult the [Codex changelog](https://learn.chatgpt.com/docs/changelog),
  [subagent guidance](https://learn.chatgpt.com/docs/agent-configuration/subagents),
  [approval guide](https://learn.chatgpt.com/docs/sandboxing/auto-review) and
  [Beads releases](https://github.com/gastownhall/beads/releases). Follow
  relevant changes to documentation or tests. Check local availability and
  known limitations before recommending adoption or retiring a workaround.
  Treat community reports as leads. Cite dated sources and flag unavailable
  evidence. Keep private project details out of external searches.

## Recommend and report

Look for a reusable improvement even when every check passed. For example,
if several workers rebuilt the same artifact, compare their revisions,
environments and inputs. Consider sharing a verified result only where they
match and independent review adds no coverage. A new feature alone is
insufficient reason to switch.

Return a concise report for the coordinator to record in the run bead.

1. Give the date, revision, window, sample IDs and versions. Summarize expected
   versus observed behavior, what to keep, prior recommendations resolved or
   still open, and evidence gaps.
2. Rank the most useful changes or trials by likely value for the work
   involved. Explain risk, urgency and the effect on Ryan's attention. For
   each, cite the relevant beads or sources, identify the exact workflow step
   or file, explain the tradeoff and propose a small reversible test. Give a
   baseline, success measure and stop condition that protect quality and
   operator control. Flag decisions for the coordinator to batch. Say what
   evidence or feedback would change the recommendation. Note weak
   comparisons and explain when keeping the current workflow makes sense.
3. Search for existing issues first. Return matching IDs with fresh evidence.
   File uncovered actionable findings per [Run Cops](../WORKFLOW.md#run-cops).
   Keep unsupported hypotheses in the report. Include only sanitized evidence,
   never raw transcripts, credentials, private media details or config dumps.
