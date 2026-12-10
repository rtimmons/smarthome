# Development Environment Setup

This guide helps you set up the local development environment for the first time.

## Controller prerequisites

On macOS, have Git, Homebrew and `just` on `PATH` before running the setup
recipe. If needed, install the recipe runner with `brew install just`.
[Homebrew installation](https://brew.sh/)

For a fresh clone, follow the
[single-key bootstrap](disposable-checkout.md#bootstrap-a-fresh-clone) to set up
external controller state and the private modules. Bootstrap needs Python 3.11
or newer, OpenSSH, the Beads CLI (`bd`) and network access to the approved
Forgejo endpoints. Setup and tests use the pinned runtimes and a local container
engine.

## Private workspace modules

Checkout bootstrap clones any missing private modules and verifies existing
module origins. With prepared external state and approved Forgejo access, you
can also clone all three modules into a new worktree before preparing it.

```bash
while read -r module origin; do
    git clone "$origin" "$module" || break
done < workspace-modules
just modules-check
just checkout-prepare
just setup
```

Use `git -C <module> status` for an existing checkout. `just modules-check`
reports missing checkouts. The modules share Smarthome's pinned runtimes, tools,
and deployment hooks. `just module <name> --list` shows a module's commands.
`just usenet <recipe>` and `just identity <action>` expose the two infrastructure
workflows. `just usenet identity <action>` also works for existing runbooks.
Talos discovers the `directory` add-on through the workspace symlink to
`identity-infra/directory`. The add-on's build inputs all live in that directory.

For an existing checkout that predates the split, preserve local changes and
runtime inputs before updating the parent. The old source paths are now ignored
module locations. Keep already-converted nested repositories in place. On another
controller, use a fresh workspace or move the old component directories aside
before cloning the modules and relinking external state. See
[disposable checkout recovery](disposable-checkout.md).

Follow the [contributor guide](../../AGENTS.md#paired-printer-repository-and-private-infrastructure-modules)
for coordinated validation and publication.

## Home Assistant Development Standards

The links below point to the pinned reference submodules. From the repository
root, use `git submodule update --init --recursive reference-repos` to read them
before running `just setup`.

- **[Home Assistant Development Environment](../../reference-repos/developers.home-assistant/docs/development_environment.mdx)** — Official dev environment setup
- **[Add-on Development Guide](../../reference-repos/developers.home-assistant/docs/add-ons.md)** — Add-on development standards
- **[Add-on Testing](../../reference-repos/developers.home-assistant/docs/add-ons/testing.md)** — Testing with devcontainer (recommended)
- **[Supervisor Development](../../reference-repos/developers.home-assistant/docs/supervisor/development.md)** — Supervisor API reference

## Development Approaches

### Option 1: Home Assistant Devcontainer (Recommended)

The **recommended** approach for Home Assistant add-on development is using the official devcontainer:

1. Follow the [official devcontainer setup guide](../../reference-repos/developers.home-assistant/docs/add-ons/testing.md)
2. Copy the [devcontainer.json](https://github.com/home-assistant/devcontainer/raw/main/addons/devcontainer.json) to `.devcontainer/devcontainer.json`
3. Copy the [tasks.json](https://github.com/home-assistant/devcontainer/raw/main/addons/tasks.json) to `.vscode/tasks.json`
4. Open in VS Code and "Rebuild and Reopen in Container"
5. Run the "Start Home Assistant" task to bootstrap Supervisor and Home Assistant
6. Access Home Assistant at `http://localhost:7123/`

**Benefits:**
- Full Home Assistant + Supervisor environment
- Matches production exactly
- Official testing approach
- All add-ons available as local add-ons

### Option 2: Local Development (This Repository)

This repository provides a **custom local development environment** for faster iteration without containers:

#### Quick Setup (Automated)

```bash
just setup
```

The recipe initializes Git submodules and installs any missing system libraries
through Homebrew. It installs the pinned nvm in `build/nvm` and reads
`.nvmrc` for Node.js. It uses pyenv and `.python-version` for Python and
installs pyenv and uv if needed. It builds Talos in an isolated virtual
environment, checks the local container runtime and runs the add-on setup
recipes. Use the [runtime version guide](version-management.md) to find and
verify the pins.

Full setup includes Newark add-on setup and checks dedicated-key SSH access to
Newark Home Assistant. For a controller that only needs to manage the Lehigh
package, use the local toolchain steps below to install prerequisites and
select Python through Talos. Follow [site setup](homeassistant-installation.md#select-the-site)
for the cabin package and dedicated SSH identity.

After setup, run `just dev` from the workspace root.

**Benefits:**
- Fast iteration without containers
- Native toolchain performance
- Unified logging and file watching
- Matches production environment variables

**Limitations:**
- Doesn't include full Home Assistant instance
- No Supervisor API access
- Limited to add-on development only

## Manual Setup (If Needed)

Run these commands from the repository root.

### 1. Install System Dependencies

On macOS with Homebrew already available, install any missing dependencies.
Use the repository's nvm wrapper to install and select the root Node pin.

```bash
brew install jpeg libtiff libpng cairo xz pyenv uv
bash -c 'source talos/scripts/nvm_use.sh && node --version'
```

The Talos build loads the pinned Python release through pyenv.

### 2. Build the Talos Tooling

From the workspace root, build the isolated Talos toolchain with
`just talos-build`. See [Talos](../../talos/README.md) for build and
orchestration details.

### 3. Set Up Each Add-on

#### node-sonos-http-api (Special Case)

When verifying the retained rollback add-on, use its setup recipe to check
the upstream commit, compatibility overlay and production-only lockfile.

```bash
(cd node-sonos-http-api && just setup)
```

#### sonos-api

```bash
(cd sonos-api && just setup)
```

#### grid-dashboard

```bash
(cd grid-dashboard && just setup)
```

#### printer

```bash
just module printer setup
```

## Running the Development Environment

From the repository root, start the enabled local add-ons.

```bash
just dev
```

This command uses the Talos CLI installed under `talos/build/bin`. If a
leftover development process holds an add-on port open, use the
[port troubleshooting steps](#port-already-in-use), then retry `just dev`.

This will:
- Discover enabled add-ons
- Check prerequisites
- Start services in dependency order
- Display unified logs with timestamps
- Show service URLs

Press `Ctrl+C` to stop all services.

## Troubleshooting

### Missing local dependencies

Run the [add-on setup recipe](#3-set-up-each-add-on) for the affected app. The
printer recipe prepares its Python environment and native dependencies.

### node-sonos-http-api not found

For the retained rollback app, use its setup recipe to check out the reviewed
upstream commit and install the locked dependencies.

```bash
(cd node-sonos-http-api && just setup)
```

### Legacy Sonos multicast check fails on macOS

The retained add-on's `pre_setup` hook can report `EHOSTUNREACH` while sending
SSDP probes. The hook runs during that add-on's `just setup`.

Modern macOS VPN / ZeroTrust clients (Tailscale, WARP, enterprise VPNs, etc.) install `utun` interfaces that steal the 239.255.255.250 and 255.255.255.255 routes. When that happens, macOS refuses to send the broadcast packets that Sonos uses for discovery and the HTTP API never sees your players even though you can `curl` them by IP.

Fix:

1. Disconnect or pause the VPN/ZeroTrust client so the extra `utun*` routes disappear **or** update its settings so it does not own multicast/broadcast traffic on your LAN interface.
2. On macOS Sonoma+, also disable **Private Wi-Fi Address** _and_ **Limit IP Address Tracking** for your current Wi-Fi network (System Settings → Wi-Fi → Details…). These features quietly route packets through Apple’s network extension and block SSDP.
3. From the repository root, rerun `(cd node-sonos-http-api && just setup)` and check for `SSDP probe ... sent`.

If you cannot disable the VPN, add static routes pointing 239.255.255.250/32 and 255.255.255.255/32 at your Wi-Fi interface (e.g. `en0`). That requires administrator privileges (`sudo route -nv change ...`) and is outside this repo's tooling, but the new setup check will confirm when the fix works.

### Local dev hooks

Each add-on can expose lifecycle hooks under `<addon>/local-dev/hooks/`. Hooks provide a lightweight interface for add-ons to participate in repo-wide workflows without hardcoding paths into `just` recipes or the orchestrator. The following hooks are currently recognized:

- `pre_setup` — executed during `just setup` via `talos hook run <addon> pre_setup --if-missing-ok`. Use this for dependency or environment validation (e.g., Sonos multicast reachability).
- `pre_start` — executed by `just dev` immediately before an add-on process is spawned.

Hooks are ordinary executables (shell scripts, Python, etc.) and should exit non-zero to block the workflow with a helpful error message. See `node-sonos-http-api/local-dev/hooks/` for an example.

### Port already in use

Another instance may be running. Run:

```bash
just kill
```

This command scans every add-on port defined in `*/addon.yaml` files and terminates whatever is
currently bound to them. Then re-run `just dev`. If you prefer to inspect manually, you can still use
`lsof -i :<port>` and `kill <pid>`.

## Disposable controller checkout

After initial provisioning, follow
[disposable checkout and recovery](disposable-checkout.md#reconnect-a-prepared-checkout)
to reconnect the external state and Beads. Use an isolated checkout for the
[cleanup rehearsal](disposable-checkout.md#rehearse-checkout-cleanup).
