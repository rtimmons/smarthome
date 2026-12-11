# Beads session context

Follow `AGENTS.md` for repository policy and `.beads/WORKFLOW.md` for issue operations. Reuse this context until it is missing or stale.

- For scoped work, inspect the relevant issue and current owner, then claim one meaningful increment and record the result after validation.
- Use a distinct, stable `BEADS_ACTOR` per agent or session for every write. Use `bd show`, `bd update --claim`, and `bd close --reason`.
- Choose ready work only within the authorized initiative. Use `bd ready --unassigned --exclude-label=gt:slot --exclude-type=epic,decision --json`.
- Read `.beads/AUTOPILOT.md` for `start`, an established `resume` or `keep going`, or `stop`.
- For `Run Cops`, `Audit Beads and harness workflows` or a request to schedule a cop, read the Run Cops section of `.beads/WORKFLOW.md`.
- Keep the Dolt database, issue exports, backups, and memories private. Use `bd remember` for concise reusable context, and keep policy in versioned instructions.
- End with applicable checks, accurate issue status, Git status, and one concise handoff. Follow repository rules for Git writes and live operations.
