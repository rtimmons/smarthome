# Agents Guide

Repository-wide constraints; component `AGENTS.md` files add local guidance.

## Ground rules
- Durable controller inputs now live outside Git at `~/.local/share/smarthome/tree/`.
  Run `just checkout-prepare` on a fresh/clean checkout before standalone tools;
  deployment does this automatically. Existing `.ssh/` and infrastructure paths
  are compatibility links to those same dedicated keys, not new identities.
  Preserve the separate master `~/.config/smarthome/recovery.agekey`; see
  `docs/setup/disposable-checkout.md`. Never clean the external state directory.
- Default to `just` recipes and the provided env wrappers (`.venv`, `nvm`) instead of ad-hoc commands.
- Ryan authorizes read-only commands and already-committed `just` recipes
  for the requested work without another confirmation. Check the recipe and
  its imports against `HEAD` in the owning repositories. This permission
  covers running the command. Separate approvals for live changes, publishing
  and operator-only steps still apply.
- Use the sandbox first. For uv-based checks that need a writable cache,
  run from the workspace root with `UV_CACHE_DIR="$PWD/build/wiki/uv-cache"`.
  Reuse approved command prefixes when escalation is necessary.
- You start in a sandbox. Authorized Beads-tracked work carries standing
  permission to stage its scoped changes and create signed commits, including
  the Git locks those operations take. Ask before taking a Git lock outside
  that scope. Use the applicable sandbox mechanism for Git writes.
- Agent commits must use the dedicated, Git-ignored SSH signing key `.ssh/id_ed25519_codex_git_signing`, never Ryan's personal signing identity or SSH agent. From the repository root, use `git -c gpg.format=ssh -c gpg.ssh.program=ssh-keygen -c user.signingkey="$PWD/.ssh/id_ed25519_codex_git_signing" -c commit.gpgsign=true commit ...` (apply the same overrides to other operations that create signed commits). Preserve the user's normal Git configuration and author metadata. If this key is missing, create a dedicated Ed25519 signing key there; never fall back to a personal key or reuse infrastructure access keys. Keep its private key untracked.
- Runtimes are pinned by `.nvmrc` (Node) and `.python-version` (Python); use the self-contained nvm/pyenv installed by `just setup`.
- “Prepare to commit” means stage the scoped changes, run `just test`, and drop the proposed commit message in `./msg` without staging that file.

## Beads workflow

- Track all repository work in local Beads. Start each meaningful increment
  with an existing or new bead, and record blockers and handoffs there. Follow
  the [Beads workflow](.beads/WORKFLOW.md). Keep canonical runbooks and
  configuration in their existing locations. Use `bd remember` for a small
  amount of reusable working context, and date any operational observation.
- Commit completed, validated repository changes before closing a bead or
  handing off a finished increment on an open bead. Record the signed commit
  SHA and validation in the bead. For work with no Git changes, close the bead
  with its verified result.
- Run `just beads-init` on first use or after cleaning or restoring a checkout. Reuse hook-loaded context, or run `bd prime` if it is missing or stale. The local Dolt store is authoritative and private. Keep its issues, memories, exports, and backups out of Git and off remotes. The tracker covers this workspace. Independent modules retain their own issue and Git policies.
- Use an ordinary scoped request for one meaningful increment. `start` enables
  [autopilot](.beads/AUTOPILOT.md) within the current authorized initiative.
  `resume` or `keep going` continues that initiative. `stop` reconciles it for
  handoff.
- For delegated work, follow the [worker selection and approval checks](.beads/WORKFLOW.md#worker-selection-and-approvals).
  Prefer GPT-6.3 Astra Max for complex coordination, GPT-6.2 Sol Medium for
  bounded implementation and GPT-6 Luna High for narrow, repeatable checks.
  Honor explicit model choices. Check the parent's reviewer before dispatch.
  Use the normal sandbox first. Automatic review never grants operator consent.
- **Timed autopilot goal.** `Pursue the goal in the agent instructions for X minutes`
  starts or resumes Smarthome Beads autopilot for the stated wall-clock budget.
  Prioritize the active verified handoff, then use spare capacity to claim
  independent work from Smarthome's general ready queue. Delegate independent
  batches to sub-agents at suitable effort levels and batch operator requests
  while continuing work that can proceed independently. Follow the
  [autopilot guide](.beads/AUTOPILOT.md) to integrate and hand off by the deadline.
  Apply the repository's Git scope, signing, module sequencing, and
  live-operation authorization rules to every autopilot invocation.
  During timed runs, the primary agent coordinates workers, integrates results
  and routes decisions to the operator. Keep the worker pool full whenever
  independent authorized work fits before closeout. Prefer native workers.
  For optional local chats, follow the [helper procedure](.beads/AUTOPILOT.md#local-helper-chats).
  A helper takes assignments only from the run leader.
- `Run Cops` invokes the [Beads discovery workflow](.beads/WORKFLOW.md#run-cops). Schedule cop runs as Beads tasks when requested. The caller triages findings and queues fixes alongside other work.
- `Run Workflow friction cop` runs only the [workflow friction cop](.beads/cops/workflow-friction.md).
  Use recent Smarthome chats, commands, research and Beads outcomes to rank
  practical improvements to tools and documentation.
- `Human Review` starts the [interactive decision review](.beads/HUMAN_REVIEW.md).
  `Run Human Review cop` runs only the [discovery cop](.beads/cops/human-review.md).
  When work stalls on Ryan's input or a questionable assumption risks costly
  rework, use the [same check during triage](.beads/WORKFLOW.md#human-review)
  to recommend and queue a P0 review.
- `Audit Beads and harness workflows` runs only the [Beads and harness cop](.beads/cops/beads-and-harness.md)
  through that workflow. Weigh recent outcomes against agent work and Ryan's
  time and attention. Review model and effort choices, permissions and new
  capabilities. Propose improvements without applying them. Follow the
  [productivity design and review process](.beads/WORKFLOW.md#productivity-and-value-reviews).
- Use the checkout that safely owns the requested files. Use an isolated worktree when edits overlap with another session or a review needs an independent checkout. Prepare private modules and controller links as applicable before running their checks.

## Paired printer repository and private infrastructure modules
- `workspace-modules` lists the independent private repositories and Forgejo
  origins for `printer/`, `usenet-infra/`, and `identity-infra/`. Clone each at
  its listed workspace path. Smarthome ignores the checkouts. Never force-add a
  module as source or a submodule. Preserve each `.git` and local state.
- The workspace owns shared tools, build and deployment orchestration. Modules
  own their source, tests and deployments. Read the affected module's `AGENTS.md`
  and compare Git status before and after. `just module <name> <recipe>` invokes
  its Justfile. `directory` is the Home Assistant add-on path and symlinks to the
  complete add-on inside `identity-infra`.
- For shared changes, validate the combined working trees with `just test` and
  the affected module's checks. The standing staging and commit permission
  covers scoped private-module changes tracked in a workspace bead. Stage
  explicit paths and review the complete diff, filenames and proposed message
  in each repo for credentials and media identifiers. When preparing messages,
  preserve any existing untracked `msg`.
- When commits are authorized, sign each with the repository-local agent key
  described above. For modules use `git -C <module>` and the same absolute
  signing-key path. Commit affected private modules first and reference their
  SHAs in the smarthome commit. Skip empty companion commits. When pushes are
  requested, publish the private commits to their Forgejo origins first and
  report all SHAs. Never push private modules to GitHub. Do not rewrite unrelated
  history or use `git clean -ff` to remove nested repositories.

## Media privacy
- Never commit specific movie/show/episode/song/program titles, artists, albums, release names, media filenames, artwork URLs, or identifying catalog links/IDs from live content. This applies across the repository, including wiki sources, code examples, fixtures, receipts, filenames, and commit messages.
- Use neutral aliases (`media-001`) for operational evidence and clearly synthetic metadata (`Synthetic Track`, `Fixture Artist`) in tests. Preserve parser syntax and relationships without copying real content. Exact operational names and replacement maps belong only in ignored private evidence.
- Configured radio stations and music favorites are an explicit exception: preserve the exact names/identifiers needed to select playback sources. This exception does not extend to incidental now-playing metadata or live response dumps.
- Before committing, inspect the complete staged diff, added/renamed paths, and proposed commit message for content identifiers. Secret scanning alone does not establish media privacy. For a history audit, inspect all branches/tags and commit messages, including deleted files; cleaning the current tree alone is insufficient. Rewrites must also account for remote refs, stashes/reflogs, and old backup clones without changing immutable private recovery snapshots.

## Root workflows (Justfile-aligned)
- Bootstrap everything: `just setup` (installs pinned Node/Python, builds `talos` if needed).
- Create the ignored, repository-local Home Assistant SSH key with `just ha-ssh-key-create`. A human installs it on Home Assistant once with `just ha-ssh-key-copy`; agents must not run the copy recipe.
- Run the whole stack locally: `just dev`; free conflicting ports with `just kill`. Read the relevant add-on’s `AGENTS.md`; manifests and the generated wiki service reference own ports and dependencies.
- Build add-ons: `just ha-addon [addon]`; list discovered add-ons with `just addons` (discovery is by `*/addon.yaml`).
- Deploy: `SITE=newark just deploy [addon]` builds via `talos` and deploys, then rolls out `new-hass-configs`. Use `just printer-image` to preflight the printer container build.
- Tests: `just test [addon]` runs add-on tests plus container build checks.
- `talos` lives at `talos/build/bin/talos`; build it with `./talos/build.sh` if a recipe complains.

## Reference repos
- Upstream Home Assistant references live under `reference-repos/` as submodules; see `reference-repos/AGENTS.md` for purposes, doc entry points, and refresh commands.

## Home Assistant configuration
- `SITE` is `newark` by default; use `SITE=lehigh just ...` or `just SITE=lehigh ...` for the cabin. Read `docs/operations/sites.md` and `just site-info` before live work. Never infer the destination from the current LAN. `sites/registry.json` owns targets and per-site paths. Lehigh HA remains blocked until its Lenovo identity, booted OS and endpoint are verified.
- Newark configuration lives under `new-hass-configs`; cabin configuration belongs under `sites/lehigh/home-assistant`. Existing deployment, fetch, HomeKit reconciliation and private infrastructure modules remain Newark-only and reject `SITE=lehigh`. From the repo root, use the site-aware `just ha-state <entity_id>`, `just ha-call <domain.service> <entity_id>`, and `just ha-inventory` commands to inspect or operate the selected system; they do not depend on the Python-based `hass-cli` package.
- **SSH access**: For Newark, use `ssh -i .ssh/id_ed25519_codex_smarthome -o IdentitiesOnly=yes root@hass.home.arpa`. For Lehigh, use only the dedicated identity and verified hostname printed by `SITE=lehigh just site-info` after commissioning. `homeassistant.local` is ambiguous across sites and must not be used as an operational target. Do not use 1Password or another SSH-agent identity for agent access. The remote `ha` command manages Core/Supervisor lifecycle, logs, backups, and host services; it does not expose entity state or service-call commands, so use the repository API client for those. The entity registry is at `/config/.storage/core.entity_registry` for advanced device discovery.
- **SSH key setup and failures**: Newark retains its Git-ignored `/.ssh/` compatibility link; Lehigh's key is separate in external site state. If the selected keypair is missing, run `SITE=<site> just ha-ssh-key-create`, then stop and ask Ryan to run the human-only `SITE=<site> just ha-ssh-key-copy`. If the dedicated key exists but authentication fails, stop the Home Assistant workflow immediately and ask Ryan to rerun that site's copy command; do not retry repeatedly or fall back to 1Password, another site's credentials, another host, an IP address, a browser session, or an API token.
- **Hostname failures are not authentication failures**: The Codex sandbox can fail to resolve a site's hostname. Where permitted, retry the same hostname-based command with the same dedicated identity once outside the sandbox; do not substitute an IP address. If it still cannot resolve, stop and report the DNS/network failure rather than changing credentials. A DNS answer outside the registered site target also stops access.

## Operational notes
- The device-specific lighting, Z-Wave and Zigbee rules below describe Newark.
- Lifecycle hooks live in `local-dev/hooks/` per add-on and are documented in `docs/addon-development/hooks-guide.md`; `node-sonos-http-api` checks Sonos multicast reachability and `printer` validates cairo/pkg-config for label rendering.
- Sonos reliability patches are in `node-sonos-http-api/patches` and are applied during container builds; adjust those patches if you change upstream Sonos behavior.
- RGBW scenes use the aggregate endpoint 1 exactly once for white, color, and all-channel off. White scenes send an explicit `rgbw_color: [0, 0, 0, level]` plus matching brightness; `_white` endpoint entities are diagnostic-only because they can report on without energizing the installed strips. Never auto-expand a target to multiple endpoints. Node 7's aggregate curtain entity also has proven optimistic false matches, so its device uses `fastSceneForceOnDispatch: true` to send turn-on commands during both initial and convergence passes; off remains mismatch-only. Do not apply that extra traffic to other devices without the same live evidence. Repo-owned Z-Wave JS priority configs under `new-hass-configs/zwave-device-configs/` request `disableAutoRefresh` for the installed RGBW controller models; deploy them with `just zwave-deploy-device-configs`. A `User-provided device config loaded` message proves only that the file parsed: node 3 still ran an endpoint-sensor refresh afterward, so verify behavior in the persistent log rather than assuming the flag took effect.
- Operational lighting must use `script.fast_scene_<scene_id>`, never native `scene.turn_on`; wrappers record per-target-scope intent so disjoint rooms remain additive, overlapping targets use the newest request, and `all_off` overrides every scope. Per-room restart dispatchers feed one global queued 500-ms-paced Z-Wave gate while preserving health/mismatch filtering, error isolation, skipped-target reporting, and convergence. Central Scene automations pass `origin_entity_id` so the local load is suppressed on the initial pass and a short RF quiet window protects the trigger. Non-Z-Wave and Z-Wave branches start together. Compatible dimmer hardware uses isolated CC38 `zwave_js.set_value` with `wait_for_result: false` and a zero-second transition. Multicast is currently forbidden for every device because repeated normal-operation failures invalidated the former Minoston MP22ZD allowlist. See `docs/operations/zwave-scene-ops.md`.
- Newark's component `just check` regenerates the deployment candidate, compares it with live configuration, and validates it in an isolated, network-disabled local Core container. The check only reads Newark over SSH. Prepare local Podman or Docker before running it.
- `new-hass-configs/scripts.yaml` is a generated, ignored deployment artifact. Edit generator sources, review `new-hass-configs/generated/scripts.yaml`, and let `just generate`, `just check`, or deployment prechecks rebuild it; do not commit or reconcile the root file.
- Outlets powering smart lights must set both `includeInAllOff: false` and `allowSceneTurnOff: false`; generated scenes must control the bulb entity and never cut its power.
- The Closet light is the on/off MOES Zigbee relay on endpoint 1, operated by the bottom button. Keep `light.light_closet_main` on that endpoint and the two spare channels out of scenes. The former Z-Wave node 22 was removed on 2026-11-09; do not restore its route preference. Zigbee scene dispatch is already parallel, and the tested stagger did not reliably improve delivery. The lower Edison still uses the right vanity bulb as its parent; the two Edisons share a switch, so defer a targeted reset until the lower bulb can be isolated. See `docs/operations/sonoff-zigbee-thread.md`.
- Former Z-Wave node 2 (`living_palm`) was permanently retired on 2026-10-16; do not restore it to the device registry or scenes. Node 16 (`outdoor_cafe`) was intentionally removed on 2026-08-21 and retains its desired entity ID in `devices.ts` with `inventoryStatus: "temporarily_removed"`; preserve that marker while absent, then clear it only after re-inclusion and restoration of the same entity ID. If failed-node removal is accepted but its completion event times out, do not submit it again: restart only Z-Wave JS once, then verify the fresh controller node list and Home Assistant registries.
- Z-Wave nodes 23 (`guestbathroom_overhead`) and 28 (`living_sillleftpower`) are temporarily excluded from every generated scene through `sceneStatus: "temporarily_excluded"`. Node 23 remains usable as a Central Scene trigger and changes its local load, but repeatedly times out during command acknowledgement. Node 11 (`kitchen_dining_nook`, also called the living nook) returned on 2026-09-01 and is active in scenes again; preserve the remaining exclusions until node 28 is repaired and node 23 is excluded/re-included or replaced.

## Docs map
- The smarthome wiki is built from `wiki/` and explicitly imported canonical runbooks. For behavioral changes, update the corresponding explanation and run `just wiki-check`. Review changed component fingerprints with `just wiki-review <component> '<specific reason>'`; do not acknowledge unfamiliar changes merely to bypass the check. Supported deployments publish once after success; use `just wiki-deploy` for documentation-only changes. See `docs/operations/wiki.md` and `docs/operations/home-dns.md`.
- NAS storage migration: start with `docs/plan-nas-storage-and-access.md`, the single current execution plan. It links the access/protection policies and dated evidence; do not replay obsolete proposals from historical reports. Read `usenet-infra/AGENTS.md` and `usenet-infra/docs/validation.md` for operational constraints and checks. The current private-library move allows temporary dataset backup exclusion and prefers a NAS-side same-filesystem rename; it does not authorize other storage redesign or premature B2 deletion.
- Start with `docs/README.md` for the index; `docs/setup/dev-setup.md` and `docs/development/local-development.md` cover local workflows.

## UniFi changes
- Prefer the UniFi MCP integration for supported operations. When the UniFi
  web UI is required, use Safari.
- Before any UniFi mutation through MCP, UI, API, SSH or automation, read and
  follow `network-infra/unifi-mcp/POLICY.md`. Every live change requires explicit
  user approval of the concrete target and change; enabling write tools is not
  approval to change the network. Read-only inspection and dry-run previews are
  allowed. Do not treat `confirm=true` as evidence of human approval.
- Policy files constrain approved changes; they do not grant unattended write
  authority. Do not edit policy to authorize your own proposed operation.
