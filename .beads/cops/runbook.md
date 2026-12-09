# Runbook cop

Review the Home Assistant runbooks in `docs/operations/` and `docs/setup/` at the supplied checkout and revision. Use `docs/operations/sites.md` and the Home Assistant sections of `AGENTS.md` to orient yourself. Compare the documented commands, site selection and targeting, paths, and prerequisites with the current root Justfile and `sites/registry.json`. Follow recipe definitions into their local helpers where needed to confirm behavior. Inspect local files without running operational commands or contacting live systems.

File a bead for each actionable mismatch. Cite the stale instruction and current source of truth by path and line or section. Explain what would happen if an operator followed the instruction, what should change, and how to verify the correction. Follow the [Run Cops workflow](../WORKFLOW.md#run-cops) for Beads searches, filing, and reporting. Leave the runbooks unchanged.
