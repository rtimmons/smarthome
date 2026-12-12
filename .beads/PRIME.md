# Working on a bead

Read AGENTS.md for the scope, permissions and checks that apply here.
Confirm the tracker with `bd where`. Keep its data and exports private.
Set a unique `BEADS_ACTOR` per agent before writing. Keep it for the task,
using `--actor NAME` on each write if the shell resets.

**Picking up work.** Search for an existing issue. Use `bd create` for a
new task with one outcome and a way to check it. Look at
`bd ready --unassigned` within the agreed scope. Read `bd show ID` and
check the checkout, owner and dependencies before `bd update ID --claim`.
If someone else owns it, leave the claim alone and report back.

**Dependencies.** If B must wait for A, use `bd dep add B --blocked-by A`.
For a finding uncovered by A, use `--deps discovered-from:A` at creation.

**When asked to delegate.** The lead checks for overlap and sequences edits
to the same files or generated outputs. Each writer gets a bead, actor,
worktree and acceptance check. Reviewers leave claims with the authors.
The lead verifies the combined change.

**Handoff.** Use `bd update ID --append-notes "…"` for a dated decision,
its rationale, evidence and revision if any. For unfinished work, record
the owner, blocker and next step. Follow the project's commit rules before
closing verified work with `bd close ID --reason "…"`.
