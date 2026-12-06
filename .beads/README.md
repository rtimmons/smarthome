# Local Beads tracker

With `bd` installed, run `just beads-init`. It initializes embedded Dolt under `~/.local/share/smarthome/tree/.beads` (or `$SMARTHOME_STATE_DIR/tree/.beads`) and connects the checkout with an ignored redirect. Rerun it after cleaning a checkout, restoring workstation state, or changing the versioned Beads config. It reuses the same database and refreshes the configuration and fallback startup text.

```sh
bd where
bd ready --unassigned --exclude-label=gt:slot --exclude-type=epic,decision
bd show <id>
```

Linked Git worktrees of a prepared checkout use its tracker. A separate clone needs its own `just beads-init`. Serialize tracker calls if parallel workers encounter embedded-store contention. The database is included in new encrypted workstation snapshots. Keep Beads idle while taking a snapshot. See [workstation recovery](../docs/setup/disposable-checkout.md) for backup and restore.

Issue and memory data stay local. Automatic export, staging, Dolt sync, and Beads-managed Git hooks are disabled. Native Codex lifecycle hooks load [startup context](PRIME.md) when the session trusts the project hooks. The [workflow](WORKFLOW.md) covers scoped tasks, and [autopilot](AUTOPILOT.md) covers `start`, `resume`, `keep going`, and `stop`. Root [repository policy](../AGENTS.md) governs Git writes and live operations.
