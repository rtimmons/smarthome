# Runtime Version Management

## Overview

The workspace uses `.nvmrc` for local Node.js development and the default
Talos Node image. It uses `.python-version` for local Python development and
the Talos Python image. Standalone images and private modules can carry their
own pins.

## Architecture Diagram

```
┌─────────────────────────────────────────────────────────────┐
│                   Version Source Files                       │
│                                                              │
│   .nvmrc                     .python-version                 │
│   ┌──────────┐              ┌───────────┐                   │
│   │ v24.24.0 │              │  3.14.11 │                   │
│   └──────────┘              └───────────┘                   │
└─────────────────────────────────────────────────────────────┘
                        │
                        │ Read by all tools
                        ▼
        ┌───────────────┴───────────────┐
        │                               │
        ▼                               ▼
┌──────────────────┐          ┌──────────────────┐
│ Local Dev        │          │ Docker/Prod      │
│                  │          │                  │
│ just setup       │          │ just ha-addon    │
│   ↓              │          │   ↓              │
│ setup_dev_env.sh │          │ addon_builder.py │
│   ↓              │          │   ↓              │
│ • talos/scripts/ │          │ read_runtime_    │
│   nvm_use.sh     │          │ versions()       │
│   (installs      │          │   ↓              │
│   Node from      │          │ Dockerfile.j2    │
│   .nvmrc)        │          │ templates        │
│                  │          │                  │
│ • talos/scripts/ │          │ FROM node:{{ ... │
│   python_use.sh  │          │ FROM python:{{ ..│
│   (installs      │          │                  │
│   Python from    │          │                  │
│   .python-ver)   │          │                  │
└──────────────────┘          └──────────────────┘
```

## Version Files

### `.nvmrc`
```
v24.24.0
```

Controls Node.js version for:
- Local development (via nvm)
- Docker images (via base image selection)
- CI/CD pipelines (if configured)

`node-sonos-http-api` is an explicit compatibility exception: its upstream
package declares Node `<23`, so Talos builds that app with the per-app
`node_version` in its `addon.yaml` while maintained local services use the
repository-wide Node 24 pin.

### `.python-version`
```
3.14.11
```

Controls Python version for:
- Local development (via pyenv)
- Docker images (via base image selection)
- CI/CD pipelines (if configured)

Pyenv 2.9.0 includes Python 3.14.11. If an existing controller's pyenv
catalog lacks the pinned release, refresh its installation before running
`just setup`. For Homebrew, run `brew update && brew upgrade pyenv`.
Recipes that invoke uv by version can find the installed interpreter through
pyenv shims on `PATH` when uv's own download catalog is older.

## How It Works

### Local Development

**Setup script (`just setup`):**
1. Installs the pinned nvm into `build/nvm` if needed
2. Reads `.nvmrc` to determine required Node.js version
3. Uses nvm to install and activate that version
4. Installs pyenv (via Homebrew) if not available
5. Reads `.python-version` to determine required Python version
6. Uses pyenv to install and activate that version

**No shell profile modifications required** - nvm and pyenv are initialized automatically by the setup and dev scripts.

**Dev orchestrator (`just dev`):**
- Services run with the versions installed by nvm/pyenv
- No manual version switching required

### Docker/Production

**Build process (`just ha-addon`, `SITE=newark just deploy`):**
1. `talos addon build` reads `.nvmrc` and `.python-version`
2. Passes versions to Dockerfile template
3. Dockerfile uses specific base images:
   - Node addons: `FROM node:24.24.0-alpine`
   - Python addons: `FROM python:3.14.11-alpine`

**Resulting Dockerfiles include version comments:**
```dockerfile
# Version pinning based on .nvmrc and .python-version
# Node.js version: 24.24.0 (from .nvmrc)
# Python version: 3.14.11 (from .python-version)

FROM node:24.24.0-alpine
```

## Upgrading Runtime Versions

### Upgrade Node.js

For a Node 24 patch, update the root and Grid Dashboard `.nvmrc` files, the
local add-on kit base image, and the matching Talos and setup defaults. Update
the retained Sonos Node 22 pin independently in
`node-sonos-http-api/addon.yaml`. Check that the exact Alpine image tags
exist for amd64 and arm64 and build the affected add-on packages before rollout.

```bash
# Rebuild locally
just setup  # Installs new Node version via nvm
just dev    # Uses new version

# Rebuild Docker images
just ha-addon  # Generates Dockerfiles with new version
SITE=newark just deploy    # Deploys to Home Assistant
```

### Upgrade Python

```bash
# Update .python-version
echo "<new-python-version>" > .python-version

# Rebuild locally
just setup  # Installs new Python version via pyenv
just dev    # Uses new version

# Rebuild Docker images
just ha-addon  # Generates Dockerfiles with new version
SITE=newark just deploy    # Deploys to Home Assistant
```

## Version Consistency

- Talos uses the exact patch version from the workspace pin in generated Alpine images.
- Printer's development environment refreshes when the pinned patch changes.
- Per-app Node overrides are explicit in `addon.yaml`.
- Standalone Dockerfiles select their own tags or digests. The Household Directory
  image uses Ubuntu's packaged Python alongside Samba's Python bindings.

## Verification

Check what versions are being used:

```bash
# Check local versions
node --version   # Should match .nvmrc
python --version # Should match .python-version

# Check Docker build versions
just ha-addon sonos-api
cat build/home-assistant-addon/sonos_api/Dockerfile | head -10
```

Output should show:
```dockerfile
# Node.js version: 24.24.0 (from .nvmrc)
FROM node:24.24.0-alpine
```

## Benefits

1. **Single Source of Truth**: Update one file, changes everywhere
2. **No Version Drift**: Local and production always match
3. **Easy Upgrades**: Change one file to upgrade across all services
4. **Documented**: Dockerfiles include comments showing version source
5. **Automated**: Setup script handles installation automatically

## Troubleshooting

### Local version doesn't match

```bash
# Force reinstall with correct versions
just setup
```

### Docker using wrong version

```bash
# Rebuild add-ons to pick up new versions
just ha-addon all
```

### Version file doesn't exist

The build system uses defaults if files are missing:
- Node.js: 24.24.0
- Python: 3.14.11

Create the files to override:
```bash
echo "v24.24.0" > .nvmrc
echo "3.14.11" > .python-version
```
