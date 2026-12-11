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

## Worker selection and approvals

Keep the operator's selected coordinator. For a new timed run or complex
integration, prefer GPT-6.3 Astra Max. When delegation is authorized, match
each assignment to the work using the [Codex subagent guide](https://learn.chatgpt.com/docs/agent-configuration/subagents).

| Assignment | Starting model and effort |
| --- | --- |
| Cross-service investigation, ambiguous failure or high-consequence review | Inherit the Astra coordinator for the hardest work. Use GPT-6.3 Astra High for a focused review. |
| Bounded implementation, documentation, tests or routine cop | GPT-6.2 Sol Medium. Move to High if the worker must trace complex logic. |
| Mechanical inventory, link checks or repeatable evidence collection | GPT-6 Luna High |

Use a fresh worker with a concise brief for an explicit model or effort.
Include the bead, base, scope, authority and acceptance check. Inherit context
only when it is useful and the parent's model and effort fit. If a model is
unavailable, use a capable available model and record the substitution.
Keep the coordinator responsible for review and integration.

The desktop preference is **Approve for me**, with `on-request` and
`workspace-write`. Check the active reviewer before delegating. A worker
inherits the parent settings at launch. A later change can leave existing
workers on manual review. If the mode is unclear, `./update.sh --session current`
reads only this chat's recorded settings. `./update.sh --check` checks saved
defaults separately. Treat unavailable session evidence as unknown.

If the reviewer is unexpectedly manual, tell the operator once and continue
authorized sandboxed work. Respect an intentional manual selection. After
the operator changes modes, preserve any affected worker's progress, confirm
it has stopped and use a fresh worker for its remaining work. Reconcile the
Beads claim first. Never change permissions, add broad command rules or retry
a denied operation through another agent. Keep live actions, publication
and operator-only decisions subject to their existing approval rules.

## Verify Codex approvals

Run this diagnostic only on explicit request. Use a fresh local GPT-6.3 Astra
Max chat with the normal desktop selection. Report any manual mode before
changing it. This is a read-only verification of the existing rollout bead.
Do not claim work, edit files, change settings or execute the displayed recipes.

1. Run `./update.sh --check` and `./update.sh --session coordinator`. Compare
   the saved reviewer with the initial, current and turn reviewers. If either
   check fails, report the discrepancy before making any test escalations.
2. If both pass, spawn one fresh worker per row below the coordinator.
   Use a fresh context, no nested delegation and no model override for
   `inherit`. Each participant runs `./update.sh --session ROLE` in its own
   thread. An unavailable model or missing evidence must be reported.

   | Role | Expected model and effort | Recipe to display |
   | --- | --- | --- |
   | coordinator | GPT-6.3 Astra Max | `beads-init` |
   | inherit | GPT-6.3 Astra Max | `wiki-check` |
   | sol | GPT-6.2 Sol Medium | `sites-test` |
   | luna | GPT-6 Luna High | `site-info` |

3. Each participant with passing settings checks verifies the root Justfile
   and its imports against HEAD and runs `just --no-dotenv --show RECIPE`
   normally. For this routing test only, repeat that exact display once
   with `require_escalated`, a role-specific justification and no prefix rule.
   Stop that probe on denial. Do not request any broader access.
4. Return one expected versus actual row per role. Expect `on-request`,
   `workspace-write`, `auto_review` from startup, both displays exiting 0,
   one automatic allow and zero manual prompts. Confirm the route from
   the Auto-review item or the matching local reviewer record for this run.
   Mark missing evidence unverified. Command success alone cannot identify
   who approved it. Share only the comparison and any discrepancies.

## Human Review

Say `Human Review` to [work through decisions with Ryan](HUMAN_REVIEW.md).
The coordinator handles tasks labeled `human-review` in an interactive session.
If Ryan is unavailable, leave the task ready and continue independent work.

When a new blocker depends on Ryan or an unconfirmed assumption puts planned
work at risk, apply the [Human Review cop's check](cops/human-review.md) to
the affected beads before investing more effort. Workers flag the evidence
to their coordinator. The coordinator can queue the review directly during
triage without a separate cop run. Keep discovery separate from the interview.

## Run Cops

A cop is a cold sub-agent task, script, or prompt that looks for actionable work and files its findings as beads. `Run Cops` runs every cop listed below. A request naming a cop runs just that cop. The invocation authorizes discovery and Beads triage. Fixes follow the ordinary scoped-work or autopilot workflow.

- [Runbook cop](cops/runbook.md) checks Home Assistant runbooks against the current root Justfile and site registry.
- [Version and update coverage cop](cops/version-and-update-coverage.md) checks supported versions, applicable advisories, and update ownership for repository and module pins.
- [Deployment and configuration drift cop](cops/deployment-and-configuration-drift.md) compares intended settings with dated deployment and recovery evidence for Newark, Lehigh, and hosted services.
- [Wiki and diagram accuracy cop](cops/wiki-and-diagram-accuracy.md) checks rendered guides, diagrams and first troubleshooting steps against their sources.
- [Beads and harness cop](cops/beads-and-harness.md) checks how Codex and Beads worked together and recommends changes from recent outcomes and upstream developments.
- [Human Review cop](cops/human-review.md) recommends `Human Review` and queues one P0 interview when Ryan can unblock meaningful work or prevent likely, costly rework. Say `Run Human Review cop` to run just this check.

Say `Audit Beads and harness workflows` to run just the Beads and harness cop. Use
`Beads and harness` in its run title so the next audit can find it. Pass the
coordinator's model, effort and effective reviewer when available. Include
the audit summary and coverage window in the run bead's closing notes.

Say `Run Wiki and diagram accuracy cop` to run just this cop. Use
`Wiki and diagram accuracy` in its run title so later reviews can find the
previous successful run.

### Productivity and value reviews

Use the Beads and harness cop for retrospectives. It reviews existing evidence
and recommends changes. The coordinator batches roadmap decisions for Ryan.
Keep effort, complexity, value, risk and urgency distinct. Recommendations
leave existing priorities and approvals in place.

During triage, add relevant evidence to the existing productivity and roadmap
design bead. Keep the proposal there. Show Ryan how to define and collect the
fewest useful measures, how often to review them and how much of his time
that would take. Include a worked comparison of estimates and actuals, a
sample retrospective, a reversible A/B test and a short feedback ballot
showing how an answer could change a backlog decision.

Wait for Ryan to approve the design before implementing or automating
tracking, collecting feedback, running experiments, scheduling recurring
reviews or starting a historical backfill. For an approved backfill, use a
fresh worker without inherited history. Supply only the original brief and
information available before work began. Record its work and complexity
estimates and uncertainty before revealing outcomes. Label these estimates
as retrospective. The cop has already seen outcomes and cannot act as that
estimator.

### Schedule or run a cop

When asked to schedule a run, reuse or create a `task` labeled `cop-run`. Record the cop name, prompt path, and requested scope and timing. Use `--defer` for the earliest start, `--due` for a requested deadline, and a dependency for a requested prerequisite. For example, `Schedule the runbook cop for next Monday` queues a run with `--defer 'next monday'`. The bead becomes eligible for normal queue selection when ready. When an authorized queue selects it, follow the same procedure as a direct invocation.

For each selected cop, reuse and claim its ready run bead or create and claim one for a direct run. Give the cop the checkout and revision to inspect, its prompt, the run bead ID, and any scope from the request. Use the current committed revision by default. For a prompt-based cop, start a fresh sub-agent without inherited chat history. The worker reads the repository instructions and uses its own Beads actor. Keep calls to the embedded tracker from overlapping if it is contended.

When there are more cops than available worker slots, dispatch the remaining
prompts as slots open. Account for every selected cop at handoff.

Each cop files actionable findings as open, unassigned beads labeled `cop-finding` with a `discovered-from` link to its run bead (`--deps discovered-from:<run-id>`). Include the evidence, impact, and a concrete acceptance check. Search Beads first and return existing IDs with supporting evidence when they already cover the work. The cop reports new and existing bead IDs, coverage, and any gaps. Its workspace writes are limited to filing findings in Beads.

### Triage and queue findings

Keep a `human-review` finding as a standalone P0 task for the coordinator.
Consolidate overlapping requests there. Leave it out of fix epics and preserve
the priorities, blockers and owners of the work it references.

1. The caller reviews findings from this invocation and any untriaged findings from earlier runs. Use the discovery links to recover findings from interrupted runs. Compare them with existing work across the tracker. Keep one canonical bead per fix, add new evidence there, and close redundant findings that have no active owner with the canonical ID in the reason. Preserve existing owners and work already organized under another initiative.
2. Put standalone fixes under the relevant open `epic` labeled `cop-fix`, or create one if there is work to group. Reuse findings as fix beads and group related work with parent links. Set priorities on the epic and its runnable children relative to other ready work, including non-cop epics. Add real dependencies and record any requested deferral. A run with no new fixes needs no new epic.
3. Record coverage, canonical finding IDs, and any epic or scheduling decision on the run bead. Close completed runs after triage. Record partial coverage or blockers on unfinished runs so a retry can pick up the remaining work.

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
