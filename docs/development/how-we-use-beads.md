# How we coordinate coding agents with Beads

Siri failed our [offline test](../operations/sites-validation.md#flowdec6-local-control-and-first-package-deployment)
at the cabin. We went ahead with the lighting migration anyway.

We'd blocked internet access for a smart plug, an iPhone and Home Assistant.
Siri couldn't find the outlets by name. But we could still switch both of
them by tapping in Apple Home. We were trying to get the lights working
locally, and we could live with tapping a button during an outage.

We use [Beads](https://github.com/gastownhall/beads), a command-line issue
tracker, to keep decisions like that straight across coding sessions.
The rollout depended on the plug pilot. Closing the pilot issue, or
*bead*, cleared that dependency in `bd ready`, the list of work we can
start. We deferred a separate bead to try shorter outlet names with Siri.

## Two changes that look independent

For a small change we use one agent and one bead. For a bigger job we can
ask Codex to start *sub-agents*, each a coding agent with its own context
and a specific assignment.

Suppose one agent changes a dimmer in `devices.ts` while another edits a
lighting scene in `scenes.ts`. Both would run [our generator](../../new-hass-configs/config-generator/src/generate.ts)
and rewrite the same file.

```text
devices.ts ──┐
             ├── generate.ts ──► generated/scripts.yaml
scenes.ts ───┘
```

Beads can stop two workers from claiming the same issue. It has no idea
where our generator writes. The lead checks for that overlap before
assigning work and holds the second change until the first lands.

For independent jobs we give each worker a Git worktree. All of them
[share a private tracker](../../.beads/README.md) outside the checkout.
Each worker checks that its bead is ready, claims it and hands back a
signed commit with test results. The lead checks the combined change and
records the result on the bead. A human still has to approve any live
network change.

## The dry run that wrote files

One of our regular jobs is to have a fresh agent [read a runbook](../../.beads/cops/runbook.md)
and follow the commands through the code. Our Home Assistant docs said
`just check` was a dry run. Halfway through the recipe, `rsync` copied
the proposed files into the live `/config` directory. If the check
passed, we deleted the backup and left the files there.

We filed one bead to fix the preview and another to improve the review.
Both linked back to the original investigation with `discovered-from`,
so neither had to wait for the other.

The [preview](../../new-hass-configs/README.md#previewing-a-configuration-change)
now validates a read-only copy in a local container. The five live files
we sampled matched before and after.

We also changed the review instructions to trace writes through helper
scripts, even on the success path. We ran the revised review against the
old code and it caught the bug again.

## What to leave for the next chat

Here's how we'd write up the plug test for the next agent.

> Go ahead with the lighting rollout. With internet blocked, both outlets
> worked from Apple Home. Siri couldn't find them by name. We can try
> shorter names separately.

Give a fresh chat just the bead ID and ask what passed, what failed and
whether the rollout can proceed. If it can answer all three, you've got
a useful handoff.

The [starter guide](adopt-beads.md) includes the prompts and files for
trying this in your repo. Our [Codex hooks](../../.codex/hooks.json)
load the instructions automatically. The starter just asks the agent to
run `bd prime`.
