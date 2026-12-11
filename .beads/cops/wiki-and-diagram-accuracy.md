# Wiki and diagram accuracy cop

Review the supplied committed workspace revision and the pinned private-module
revisions. Use [wiki operations](../../docs/operations/wiki.md) and
`wiki/components.json` for the guide, runbook, diagram and source inventory.
Inspect committed content in each owning repository, including anchor targets.
Record the workspace and module SHAs and the checks you can reproduce from them.

## Select the sample

Find the last successful named cop run and its reviewed revisions. Scan the
intervening Git history and available closed Beads for behavior-changing fixes
and incidents, including fixes filed as ordinary tasks and relevant private
module history. Select changes that affect a wiki claim, diagram or operator
decision. For an initial run or missing comparison revision, record the
starting range, selection and omissions. Use any supplied pinned replay
revisions or synthetic fixtures in addition to the normal sample.

## Compare the guide with its sources

- Start from the relevant topic or symptom in the rendered wiki. Follow the
  first suggested check and owning runbook. Verify the actual destination and
  fragment in the committed or rendered target, and whether the check
  distinguishes the likely failure states.
- Compare the rendered diagram, its Mermaid source and alternative text with
  the operating path in the implementation or policy. Trace the labels,
  directions, site and managed scope, prerequisites, gates, healthy and failed
  branches, rollback and disabled paths. Follow helpers or generated mappings
  where they change the outcome.
- Distinguish intended behavior from dated observation. Check which action and
  scope the evidence proves, when it ran, and whether it was scheduled,
  triggered, simulated or a restore. Record the limit of an observation,
  including when the cause remains unknown.
- Use a checked static build from the pinned sources or run
  `just --no-dotenv wiki-check` in the prepared checkout after verifying the
  recipe and imports. Inspect the rendered page and SVG, then use existing
  offline fixtures or source traces to verify meaning. A successful build
  confirms rendering and local links. It can pass a misleading arrow or
  missing recovery step. If part of the build or history is unavailable,
  record the gap and continue with the reproducible checks.

For each sampled fix, record the symptom, invariant, guide section or diagram
edge, decisive source and output evidence, existing regression or proposed
offline check, and the scope still unverified. Include the replay revision or
fixture input, command and observed result when available. Compare earlier and
corrected cases against the same invariant.

## Record and route findings

Follow the [Run Cops workflow](../WORKFLOW.md#run-cops). Search Beads for
existing work by symptom, source path and invariant before filing. Reuse the
canonical finding for the same gap. Use the Runbook cop for command side
effects and the Deployment and configuration drift cop for gaps in live
evidence, linking the work that already owns the underlying problem.

File concrete uncovered gaps in committed material as open, unassigned
`cop-finding` beads with `discovered-from` to the run. Include a pinned source path and line, the
rendered section, link or edge, the operator impact and an offline acceptance
check. Record coverage, accepted controls, known findings, new findings and
misses in the run bead. Keep synthetic replay evidence in the run's coverage.
Leave source files unchanged. Use sanitized fixtures or dated committed
evidence. Do not run operational commands against live services or put private
evidence links in the wiki.
