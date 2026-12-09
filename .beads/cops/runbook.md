# Runbook cop

Review the Home Assistant commands in `docs/operations/`, `docs/setup/` and
`new-hass-configs/README.md` at the supplied revision. Use
`docs/operations/sites.md` and the Home Assistant sections of `AGENTS.md` to
orient yourself. Compare each sampled instruction with command help and the
actual Justfile for the stated working directory. Resolve aliases, wrappers,
default arguments and dependencies, and follow local helpers through to the
operation. Check paths and prerequisites against the pinned inputs and setup
code.

## Preview behavior

Prioritize commands presented as checks, previews, dry runs or validation.
Trace the documented invocation through both success and failure, including a
failure during staging or transfer. Identify what builds the candidate, which
path the validator reads and when the diff baseline is taken. Follow transfers
and file operations to their destinations, and check for writes, deletions,
reloads and restarts. Distinguish isolated staging and local artifacts from
changes to active configuration. Flag any active write behind a read-only
promise, including a temporary write with rollback. Account for when cleanup
and rollback run and where a failure can bypass them.

## Site selection

Trace both Newark and Lehigh from the documented selector or default through
the recipe, guard and helper chain. Compare their target, dedicated credential,
configuration paths, readiness checks, supported arguments and deployment or
recovery strategy with `sites/registry.json` and the site runbook. Check where
site, target and identity guards run relative to authentication and whether
later prerequisites are enforced before the step that needs them. Accept a
documented site-specific strategy or a guarded single-site operation when the
instructions match the implementation. Flag examples that silently rely on
the wrong default, omit a prerequisite, or imply a capability the selected
site does not support.

## Evidence and filing

Inspect source or use an offline fixture with transport replaced. Run
operational recipes only inside those fixtures, including recipes labeled dry
run. Report gaps where the source and fixtures cannot establish a behavior.

For each actionable mismatch, cite the operator instruction and decisive recipe
or helper lines, identify the affected site and consequence, and propose a
correction with a concrete offline acceptance check. Search for equivalent
issues first and return their IDs with evidence. Follow the
[Run Cops workflow](../WORKFLOW.md#run-cops) to file uncovered findings and
report the revision, coverage and gaps.
Leave the runbooks unchanged.
