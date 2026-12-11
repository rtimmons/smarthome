# Trying Beads in your repo

We got an extra commit when we tested `bd init` in a throwaway repo.
We'd even passed `--skip-hooks` and `--skip-agents`.

In Smarthome we run that command outside the checkout. We'll do that
here too, so you can review the changes before committing.

This is for a local Git checkout with a POSIX shell and
[Beads installed](https://beads.gascity.com/getting-started/installation).
We tested with `bd` 1.3.4. One coding agent is enough.

## Give the agent this file

Open a chat in the repo, attach this guide and replace `porch` in the
prompt with a short project name. Pick something unique on this machine
and stick to lowercase letters.

```text
I'd like to try Beads on porch. Do just the setup, starting with
“Before editing anything.” Keep our existing rules and settings.
Use my project name in the shell snippet. Stop after checking
bd where, bd prime and Git status. Show me the diff and new files
for review. Don't commit, delegate or start the exercises.
```

## Before editing anything

Whether you're doing this yourself or using an agent, start at the repo
root. Read the project rules, check `git status` and run `bd where`.
If it finds a tracker, `.beads` already exists, `BEADS_DIR` is set or the
project has conflicting instructions, stop here. This is a first install.

## What goes into Git

### Append to `AGENTS.md`

Create it if needed. We use Codex. If your agent reads a different
instruction file, put this paragraph there and adjust the filename in
`PRIME.md`.

```md
## Tracking work

Run `bd prime` when you start or lose context. Follow its instructions
for each task. Our usual tests, Git rules and approvals still apply.
Work solo unless asked to delegate.
```

### Append to `.gitignore`

```gitignore
/.beads.gate.lock
/.beads/*
!/.beads/PRIME.md
!/.beads/config.yaml
```

### Create `.beads/PRIME.md`

This is what our agents get from `bd prime`. The lead and the workers
read the same instructions. We assign roles in the prompt.

```md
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
```

### Create `.beads/config.yaml`

```yaml
dolt:
  local-only: true
  auto-push: false
backup:
  enabled: false
  git-push: false
export:
  auto: false
  git-add: false
hooks:
  manage: false
gitignore:
  manage: false
prime:
  max-memory-chars: 3000
no-git-ops: true
```

## One-time setup

Run this from the project root after writing the files. If you're doing
it by hand, change `project=porch` here.

```sh
(
  set -euC
  umask 077
  project=porch
  base="$HOME/.local/share/${project}-beads"
  store="$base/.beads"
  test -z "${BEADS_DIR:-}"
  test ! -e .beads/redirect
  git check-ignore -q .beads/redirect
  mkdir -p "$HOME/.local/share"
  mkdir "$base"
  if git -C "$base" rev-parse --git-dir >/dev/null 2>&1; then
    echo "Choose a location outside any Git repo." >&2
    exit 1
  fi
  mkdir "$store"
  cp .beads/config.yaml .beads/PRIME.md "$store/"
  (
    cd "$base"
    BEADS_DIR="$store" BD_DOLT_LOCAL_ONLY=true \
      bd init --non-interactive --skip-agents --skip-hooks --prefix "$project"
  )
  printf '%s\n' "$store" > .beads/redirect
  bd where
  bd prime
  git status --short --untracked-files=all
)
```

For `porch`, `bd where` should point to `~/.local/share/porch-beads/.beads`
and `bd prime` should print “Working on a bead”. Compare Git status to
where you started. You should see only the four intended changes. Review
and commit them under your usual rules before creating worktrees.

Back up the private directory separately. If you edit `PRIME.md` or
`config.yaml`, copy the new version to the store too.

If the snippet stops before creating the directory, check that `BEADS_DIR`
is unset, the redirect doesn't already exist and Git will ignore it.
Resolve any conflict first.

If setup stops halfway through, keep what it created. The plain `mkdir`
calls will refuse a second run. Check `bd where` and `bd list` inside
`~/.local/share/porch-beads` (use your project name). If the tracker works,
pick up at the missing redirect or the verification steps. If it never
initialized, retry just the shell block with a fresh name.

## Can the next chat pick up the work?

Try this on a project with a test command in the README. Substitute any
documented command if yours doesn't have one.

```text
Check the first test command in our README. Trace it to the code
without running it. I need to know where to run it and which tests
it skips. Record what you can establish from source on a bead and
file any mismatch as a linked follow-up. Leave the code alone and
give me the review bead ID.
```

Open a fresh chat in the same checkout.

```text
Read bead <ID>. Where do I run that command? What does it skip?
Did anyone actually run it? Show me the evidence in the bead.
```

Our test repo had a two-line Makefile. Here's enough for a handoff.

> Run `make test` from the root. It only discovers `tests/unit`
> (Makefile, line 2). Read the rule, didn't run it.

### If the last chat stopped mid-task

A claim survives the chat. Check the old worktree for uncommitted changes
and make sure the owner has stopped. If you're responsible for reassigning
that work, record what you found on the bead. To release that one claim,
substitute the ID and the previous actor below, with your own
`BEADS_ACTOR` set.

```console
bd update ID --if-status in_progress --if-assignee OLD --assignee '' --status open
```

If either check fails, reread the bead. Otherwise the next agent can
confirm it's ready, claim it and continue in the preserved checkout.

## The first time you delegate

Pick a different bead with a real diff. In [Codex](https://learn.chatgpt.com/docs/agent-configuration/subagents),
ask the lead to “Send the following to one fresh sub-agent without our
chat history.” In a single-agent tool, paste the same assignment directly
into a second chat.

```text
Review the diff for <ID> against <base SHA> in <checkout>. What
failure could the tests miss? Point to the line and give me a way
to reproduce it. If you found nothing, tell me what you checked.
Leave the files and the tracker untouched.
```

For parallel edits you'll need separate worktrees. In our test, a linked
worktree found the main checkout's tracker automatically. A separate
clone on the same machine needed a copy of the ignored `.beads/redirect`.
Only copy it into a fresh clone with no tracker. If the paths disagree,
check `BEADS_DIR` and the redirects before handing out work.

Here's what we'd ask the lead when two jobs look independent.

```text
Can you split <ID A> and <ID B> between two sub-agents? Check they're
ready and tell me if they touch the same outputs. If so, do them in
order. Generated files count.

Give each worker a worktree, a base revision, the paths they own and
a test to pass. Have them compare bd where and bd prime with the main
checkout before claiming anything. You're responsible for integrating
and testing the combined change. Leave anything unfinished open.
```

If two agents contend for the local database, take turns running `bd`.
They can keep coding in parallel.
