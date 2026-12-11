# How we coordinate coding agents with Beads

Can you turn on a lamp at our cabin when the internet’s down? Depends how you ask.

We [cut internet access](../operations/sites-validation.md#flowdec6-local-control-and-first-package-deployment)
to the phone, the smart plug and Home Assistant. Taps in Apple Home still
switched both outlets. Siri couldn’t find them by name.

That’s an awkward result to squeeze into a single checkbox.

Our Smarthome repo manages two Home Assistant installations. We coordinate changes
with [Beads](https://github.com/gastownhall/beads), a command-line issue
tracker that records dependencies between tasks called *beads*.

Before we make one bead block another, we ask **“Would we actually wait
for this?”** We wanted proof of local control before migrating the other
lights. Closing the plug pilot unblocked that rollout. We put a Siri retest
with shorter names on a separate bead for later.

## One queue, separate worktrees

Our lead Codex agent can start *sub-agents*, coding agents with their own
context and assignments. Each checks `bd ready --unassigned`, reads the
relevant bead and claims it under a unique name. A human still approves
each live network change.

**A claim is atomic for one bead.** Two agents can still claim different
beads that regenerate the same YAML. The lead [assigns separate Git worktrees](../../.beads/AUTOPILOT.md#execute-and-integrate)
for independent changes and serializes work that shares an output.

[`just beads-init`](../../.beads/README.md) connects the checkout and its
worktrees to one private database outside Git. After checking the combined
result, the lead adds the signed commit ID, test results and key decisions
to the bead. The next chat can pick up the work long after the worktree is gone.

## The dry run that wrote files

During a [runbook review](../../.beads/cops/runbook.md), a fresh agent
traced our Home Assistant `just check` recipe. The docs promised a preview.
The recipe copied files into the live configuration **before** validating
them. If validation passed, the files stayed there.

We linked two beads to the review with `discovered-from`. Either fix could
ship first.

```text
Dry run writes live files
├─ Fix the preview    → Do the live files stay unchanged?
└─ Improve the review → Can it catch the bug on the old code?
```

The [new preview](../../new-hass-configs/README.md#previewing-a-configuration-change)
validates a read-only copy in a local container with networking disabled.
All five live files we sampled matched before and after.

We also updated the review instructions to trace writes through helper
scripts. A replay against the old revision caught the bug again.

## Try it on one handoff

[Install Beads](https://beads.gascity.com/getting-started/installation)
and try this in a fresh shell in an empty directory outside your repo.

```sh
export BEADS_ACTOR=alex
bd init --skip-agents --skip-hooks
pilot=$(bd create 'Test both outlets offline in Apple Home' --silent)
bd create 'Plan the next batch of lights' --deps "$pilot"
bd ready --unassigned
```

Only the pilot is ready. Simulate the successful app test and check again.

```sh
bd show "$pilot"
bd update "$pilot" --claim
bd close "$pilot" --reason 'Offline taps worked. Siri missed both outlet names.'
bd ready --unassigned
```

Now the next batch is ready. When you initialize Beads in your own repo,
try one real change with a short rule in `AGENTS.md`.

> Claim the bead before editing. Before closing it, record what you verified
> and what’s still open.

The best test is a fresh chat. Give the agent just the pilot ID and ask how
to turn on the lamp offline. If it knows to tap the button in Apple Home,
the handoff worked.
