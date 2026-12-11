# Smarthome Project Root Justfile
# Main orchestration for Home Assistant addon development and deployment

# Import shared libraries
import "./talos/just/common.just"
import "./talos/just/nvm.just"

# ============================================================================
# SETTINGS
# ============================================================================

set dotenv-load

# ============================================================================
# PROJECT VARIABLES
# ============================================================================

# Home Assistant configs directory
hass_configs_dir := "new-hass-configs"
module_run := quote(repo_root / "tools/workspace/modules.sh") + " run"
controller_python := "uv run --project " + quote(repo_root / "wiki") + " --python " + quote(trim(read(repo_root / ".python-version"))) + " --frozen python"
lehigh_deploy_python := "uv run --project " + quote(repo_root / "wiki") + " --python " + quote(trim(read(repo_root / ".python-version"))) + " --frozen --with securetar==2026.10.0 python"

# Resolve site targets and dedicated credentials from the shared registry.
site_run := "bash " + quote(repo_root / "tools/sites/run")

# Inspect the selected site without opening a network connection.
[group: 'sites']
site-info:
	@{{site_run}} show

# Read local interfaces, gateway and DNS; never changes SITE automatically.
[group: 'sites']
site-network:
	@{{site_run}} network

# Check controls or shared paths from an explicitly selected client LAN.
[group: 'sites']
site-acceptance source stage='baseline':
	@{{site_run}} acceptance {{quote(source)}} {{quote(stage)}}

[group: 'test']
sites-test:
	@{{site_run}} check
	@{{lehigh_deploy_python}} -B -m unittest discover -s tools/sites -p 'test_*.py' -v
	@{{nvm_use}} && node --test tools/sites/*.test.cjs

[private]
_site-newark:
	@{{site_run}} require-newark

[private]
_site-ha-ready:
	@{{site_run}} require-ha

# ============================================================================
# SETUP AND VALIDATION
# ============================================================================

# Create the repository-local Home Assistant SSH keypair
[group: 'setup']
ha-ssh-key-create: _site-ha-ready
	#!/usr/bin/env bash
	set -euo pipefail
	REPO_ROOT="$(git rev-parse --show-toplevel)"
	KEY_PATH="$(bash "$REPO_ROOT/tools/sites/run" value ha_ssh_identity)"
	KEY_DIR="$(dirname "${KEY_PATH}")"
	umask 077
	mkdir -p "${KEY_DIR}"
	chmod 700 "${KEY_DIR}"
	if [[ -e "${KEY_PATH}" || -e "${KEY_PATH}.pub" ]]; then
		if [[ ! -f "${KEY_PATH}" || ! -f "${KEY_PATH}.pub" ]]; then
			echo "Incomplete SSH keypair at ${KEY_PATH}; refusing to overwrite it." >&2
			exit 1
		fi
		ssh-keygen -lf "${KEY_PATH}.pub" >/dev/null
		chmod 600 "${KEY_PATH}"
		chmod 644 "${KEY_PATH}.pub"
		echo "Home Assistant SSH keypair already exists at ${KEY_PATH}."
		exit 0
	fi
	ssh-keygen -q -t ed25519 -N "" -C "codex-smarthome-${SITE:-newark}" -f "${KEY_PATH}"
	chmod 600 "${KEY_PATH}"
	chmod 644 "${KEY_PATH}.pub"
	echo "Created Home Assistant SSH keypair at ${KEY_PATH}."

# Install the repository-local public key on Home Assistant (human-run; may invoke 1Password once)
[group: 'setup']
ha-ssh-key-copy: ha-ssh-key-create
	#!/usr/bin/env bash
	set -euo pipefail
	REPO_ROOT="$(git rev-parse --show-toplevel)"
	KEY_PATH="$(bash "$REPO_ROOT/tools/sites/run" value ha_ssh_identity)"
	TARGET="$(bash "$REPO_ROOT/tools/sites/run" value ha_host)"
	bash "$REPO_ROOT/tools/sites/run" verify-ha-dns
	ssh-copy-id -i "${KEY_PATH}.pub" -o IdentitiesOnly=no "$TARGET"
	ssh -i "${KEY_PATH}" -o IdentitiesOnly=yes -o BatchMode=yes "$TARGET" exit
	echo "Verified dedicated SSH authentication to $TARGET."

# Recreate compatibility links from owner-only state outside the checkout.
[group: 'setup']
checkout-prepare: modules-check
	@python3 tools/checkout/state.py prepare

# Restore or reconnect a checkout using the workstation recovery key.
[group: 'setup']
checkout-bootstrap:
	@python3 -B tools/checkout/bootstrap.py

# Initialize or reconnect the private Beads tracker.
[group: 'setup']
beads-init:
	@python3 -B tools/checkout/beads.py

[group: 'setup']
modules-check:
	@./tools/workspace/modules.sh check

[group: 'infra']
module name *args:
	@{{module_run}} "$@"

[group: 'backup']
[positional-arguments]
checkout-state action="status" *args:
	@python3 tools/checkout/state.py "$1" "${@:2}"

# Prepare local ciphertext or registration metadata for private bootstrap recovery.
[group: 'backup']
[positional-arguments]
bootstrap-artifact *args:
	@python3 -B tools/checkout/bootstrap_admin.py "$@"

# Capture/verify current credentials in SOPS; restore only to a new external directory.
[group: 'backup']
[positional-arguments]
credentials action="verify" *args:
	@{{module_run}} identity-infra credentials "$@"

[group: 'test']
checkout-test:
	@python3 -m unittest discover -s tools/checkout -p 'test_*.py'

# Validate deployment prerequisites
[group: 'validation']
deploy-preflight:
	#!/usr/bin/env bash
	set -euo pipefail
	REPO_ROOT="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
	if [ ! -f ".nvmrc" ]; then
		echo "Missing .nvmrc; cannot select Node runtime." >&2
		exit 1
	fi
	if [ ! -f ".python-version" ]; then
		echo "Missing .python-version; cannot select Python runtime." >&2
		exit 1
	fi
	# Rebuild the pinned Python runtime when necessary after a clean.
	source "$REPO_ROOT/talos/scripts/python_use.sh"
	# Ensure pyenv is available
	if ! command -v pyenv >/dev/null 2>&1; then
		echo "pyenv is required but not available. Run 'just setup' first." >&2
		exit 1
	fi
	# Check Python version
	required_python=$(tr -d '[:space:]' < .python-version)
	# Consume all output so pipefail does not mistake pyenv's SIGPIPE for a missing version.
	if ! pyenv versions --bare | grep "^${required_python}$" >/dev/null; then
		echo "Python ${required_python} not installed via pyenv. Run 'just setup' first." >&2
		exit 1
	fi
	pyenv prefix "$required_python" >/dev/null
	# Check Node version using self-contained nvm
	export NVM_DIR="$REPO_ROOT/build/nvm"
	{{nvm_use}}
	expected=$(tr -d ' \t\r\n' < .nvmrc)
	current=$(nvm current)
	if [ "${current#v}" != "${expected#v}" ]; then
		echo "Node version mismatch (expected ${expected}, got ${current}). Re-run 'just setup' to install the correct Node version via self-contained nvm." >&2
		exit 1
	fi
	# Check required tools
	for bin in python3 rsync ssh scp tar; do
		if ! command -v "$bin" >/dev/null 2>&1; then
			echo "Missing required tool: $bin" >&2
			exit 1
		fi
	done

# Build talos binary with proper Python environment
[group: 'build']
talos-build:
	#!/usr/bin/env bash
	set -euo pipefail
	# Ensure pyenv is initialized before building talos
	if ! command -v pyenv >/dev/null 2>&1; then
		echo "pyenv is required but not available. Run 'just setup' first." >&2
		exit 1
	fi
	required_python=$(tr -d '[:space:]' < .python-version)
	PYENV_VERSION="$required_python" ./talos/build.sh

# Build printer service container image
[group: 'build']
printer-image:
	#!/usr/bin/env bash
	set -euo pipefail
	exec {{module_run}} printer build

# Show the resolved, non-secret endpoint and auth configuration for PNG printing
[group: 'print']
printer-config:
	#!/usr/bin/env bash
	set -euo pipefail
	exec {{module_run}} printer print-client-config

# Validate a PNG locally and against the printer service without printing
[group: 'print']
print-check file:
	#!/usr/bin/env bash
	set -euo pipefail
	REPO_ROOT="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
	FILE="$1"
	if [[ "${FILE}" != /* ]]; then FILE="${REPO_ROOT}/${FILE}"; fi
	exec {{module_run}} printer print-file-check "${FILE}"

# Validate, preflight, and print one PNG (print requests are never retried)
[group: 'print']
print file:
	#!/usr/bin/env bash
	set -euo pipefail
	REPO_ROOT="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
	FILE="$1"
	if [[ "${FILE}" != /* ]]; then FILE="${REPO_ROOT}/${FILE}"; fi
	exec {{module_run}} printer print-file "${FILE}"

# ============================================================================
# ADDON MANAGEMENT
# ============================================================================

# Create and verify a native Supervisor backup of all repository add-on state
[group: 'backup']
addon-state-backup *args="": _site-newark talos-build
	@"{{talos_bin}}" backup addon-state \
		--ha-host "{{ha_host}}" \
		--ha-port "{{ha_port}}" \
		--ha-user "{{ha_user}}" {{args}}

# Build Home Assistant addons
[group: 'build']
ha-addon addon="all": modules-check talos-build
	args=(); \
	if [ "{{addon}}" != "all" ]; then args+=("{{addon}}"); fi; \
	if [ ${#args[@]} -eq 0 ]; then \
		"{{talos_bin}}" addons run ha-addon; \
	else \
		"{{talos_bin}}" addons run ha-addon "${args[@]}"; \
	fi

[private]
_site-newark-deploy mode:
	@case {{quote(mode)}} in \
	    dry-run|dry-run-verbose) {{site_run}} require-newark ;; \
	    normal|verbose) {{site_run}} require-newark-deploy ;; \
	    *) echo 'Unknown deployment mode' >&2; exit 2 ;; \
	esac

[private]
talos-deploy mode addon *args:
	@set -e; \
	just _site-newark-deploy {{quote(mode)}}; \
	REPO_ROOT="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"; \
	export NVM_DIR="$$REPO_ROOT/build/nvm"; \
	{{nvm_use}} >/dev/null 2>&1; \
	talos_args=""; \
	if [ "{{mode}}" = "verbose" ]; then talos_args="${talos_args} --verbose"; fi; \
	if [ "{{mode}}" = "dry-run" ]; then talos_args="${talos_args} --dry-run"; fi; \
	if [ "{{mode}}" = "dry-run-verbose" ]; then talos_args="${talos_args} --dry-run --verbose"; fi; \
	if [ "{{addon}}" != "all" ]; then talos_args="${talos_args} {{addon}}"; fi; \
	"{{talos_bin}}" deploy ${talos_args} {{args}}

# ============================================================================
# DEPLOYMENT
# ============================================================================

# Deploy addons and Home Assistant configs
[group: 'deploy']
[positional-arguments]
deploy addon="all" *args:
	@just _deploy-site normal "$@"

# Deploy with verbose output for troubleshooting
[group: 'deploy']
[positional-arguments]
deploy-verbose addon="all" *args:
	@just _deploy-site verbose "$@"

# Dry run deployment to see what would be deployed
[group: 'deploy']
[positional-arguments]
deploy-dry-run addon="all":
	@just _deploy-site dry-run "$@"

# Detailed dry run with verbose output for troubleshooting
[group: 'deploy']
[positional-arguments]
deploy-dry-run-verbose addon="all":
	@just _deploy-site dry-run-verbose "$@"

# Authenticate the protected backup and validate the candidate before Lehigh activation.
[group: 'deploy']
lehigh-deploy-validate:
	@{{lehigh_deploy_python}} -B tools/sites/lehigh_deploy.py validate

[private]
[positional-arguments]
_deploy-site mode addon *args:
	#!/usr/bin/env bash
	set -euo pipefail
	case "$1" in
	    dry-run|dry-run-verbose) selected="$({{site_run}} value site)" ;;
	    normal|verbose) selected="$({{site_run}} deploy-site)" ;;
	    *) echo 'Unknown deployment mode' >&2; exit 2 ;;
	esac
	if [[ "$selected" == lehigh ]]; then
		if [[ "$2" != all || "$#" != 2 ]]; then
			echo 'SITE=lehigh supports only the cabin package. Add-on and legacy deployment arguments are refused.' >&2
			exit 1
		fi
		exec {{controller_python}} -B tools/sites/lehigh_deploy.py "$1"
	fi
	exec just _deploy-newark "$@"

[private]
[positional-arguments]
_deploy-newark mode addon *args:
	#!/usr/bin/env bash
	set -euo pipefail
	just _site-newark-deploy "$1"
	just checkout-prepare
	just deploy-preflight >/dev/null 2>&1
	if [ ! -x "{{talos_bin}}" ]; then ./talos/build.sh >/dev/null 2>&1; fi
	case "$1" in
		dry-run|dry-run-verbose)
			echo '🔍 Dry run deployment preview...'
			just talos-deploy "$@"
			echo '📋 Dry run complete'
			;;
		*)
			./wiki/run with-deployment --scope home-assistant -- just talos-deploy "$@"
			echo '✅ Deployment completed successfully!'
			;;
	esac

# ============================================================================
# TESTING
# ============================================================================

# Run fast tests for addons (excludes slow integration tests)
[group: 'test']
identity-test:
	@python3 -B tools/workspace/bootstrap-sops.py
	@{{module_run}} identity-infra test

[group: 'test']
test addon="all": modules-check
		@just sites-test
		@just wiki-check
		@just checkout-test
		@just identity-test
		@set -e; \
		if [ ! -x "{{talos_bin}}" ]; then ./talos/build.sh; fi; \
		echo "⚡ Running fast tests (excluding slow integration tests)..."; \
		( cd talos && ./build.sh >/dev/null && build/venv/bin/python -m pytest -m "not slow" tests ); \
		args=(); \
		if [ "{{addon}}" != "all" ]; then args+=("{{addon}}"); fi; \
		if [ ${#args[@]} -eq 0 ]; then \
			"{{talos_bin}}" addons run test; \
			echo ""; \
			echo "Running container build tests..."; \
			"{{talos_bin}}" addons run container-test; \
		else \
			"{{talos_bin}}" addons run test "${args[@]}"; \
			echo ""; \
			echo "Running container build tests..."; \
			"{{talos_bin}}" addons run container-test "${args[@]}"; \
		fi

# Run all tests including slow integration tests
[group: 'test']
test-all addon="all": modules-check
		@just identity-test
		@set -e; \
		if [ ! -x "{{talos_bin}}" ]; then ./talos/build.sh; fi; \
		echo "🧪 Running all tests (including slow integration tests)..."; \
		( cd talos && ./build.sh >/dev/null && build/venv/bin/python -m pytest tests ); \
		args=(); \
		if [ "{{addon}}" != "all" ]; then args+=("{{addon}}"); fi; \
		if [ ${#args[@]} -eq 0 ]; then \
			"{{talos_bin}}" addons run test; \
			echo ""; \
			echo "Running container build tests..."; \
			"{{talos_bin}}" addons run container-test; \
		else \
			"{{talos_bin}}" addons run test "${args[@]}"; \
			echo ""; \
			echo "Running container build tests..."; \
			"{{talos_bin}}" addons run container-test "${args[@]}"; \
		fi

# Run only slow/integration tests
[group: 'test']
test-slow:
		@set -e; \
		if [ ! -x "{{talos_bin}}" ]; then ./talos/build.sh; fi; \
		echo "🐌 Running slow and integration tests..."; \
		( cd talos && ./build.sh >/dev/null && build/venv/bin/python -m pytest -m "slow or integration" tests )

# ============================================================================
# INFORMATION AND UTILITIES
# ============================================================================

# Diagnose Z-Wave-heavy scene slowness using live cache/log data
[group: 'info']
zwave-diagnose *args="": _site-newark
	@cd new-hass-configs && just zwave-diagnose {{args}}

# Regenerate the shared dashboard/Sonos room definitions
[group: 'build']
rooms-generate:
	@{{nvm_use}} && node home-model/generate.cjs

# Check shared room definitions without changing files
[group: 'test']
rooms-check:
	@{{nvm_use}} && node home-model/generate.cjs --check

# Compare speaker-reported Sonos names with HA names and physical areas
[group: 'info']
rooms-verify *args="": _site-newark
	@{{nvm_use}} && grid-dashboard/ExpressServer/node_modules/.bin/tsx home-model/verify-speaker-names.ts {{args}}

# Inspect room names, fixed-speaker assignments and legacy area references
[group: 'info']
rooms-audit: _site-newark
	@{{nvm_use}} && grid-dashboard/ExpressServer/node_modules/.bin/tsx home-model/reconcile-areas.ts

# Align known area names; optionally remove audited, empty legacy areas
[group: 'deploy']
rooms-apply *args="": _site-newark
	@{{nvm_use}} && grid-dashboard/ExpressServer/node_modules/.bin/tsx home-model/reconcile-areas.ts --apply {{args}}

# Compare reviewed device/entity locations with live Home Assistant registries
[group: 'info']
areas-audit *args="": _site-newark
	@{{nvm_use}} && grid-dashboard/ExpressServer/node_modules/.bin/tsx home-model/reconcile-placements.ts {{args}}

# Apply reviewed area metadata only; save private before/after recovery evidence
[group: 'deploy']
areas-apply *args="": _site-newark
	@{{nvm_use}} && grid-dashboard/ExpressServer/node_modules/.bin/tsx home-model/reconcile-placements.ts --apply {{args}}

# Audit the existing paired HomeKit bridge and public scene wrappers
[group: 'info']
homekit-audit *args="": _site-newark
	@{{nvm_use}} && grid-dashboard/ExpressServer/node_modules/.bin/tsx home-model/reconcile-homekit.ts {{args}}

# Reconcile the existing bridge in place; never reset, unpair, or create a bridge
[group: 'deploy']
homekit-apply *args="": _site-newark checkout-prepare
	@./wiki/run with-deployment --scope homekit-bridge -- just _homekit-apply {{args}}

[private]
_homekit-apply *args="": _site-newark
	@{{nvm_use}} && grid-dashboard/ExpressServer/node_modules/.bin/tsx home-model/reconcile-homekit.ts --apply {{args}}

# Capture the live Home Assistant device and entity registries
[group: 'info']
ha-inventory *args="": _site-ha-ready
	@{{nvm_use}} && cd new-hass-configs && just inventory {{args}}

# Read one live Home Assistant entity state
[group: 'info']
ha-state entity_id *args="": _site-ha-ready
	@{{nvm_use}} && cd new-hass-configs && just ha-state "{{entity_id}}" {{args}}

# Call a live Home Assistant service for one entity
[group: 'deploy']
ha-call service entity_id *args="": _site-ha-ready
	@{{nvm_use}} && cd new-hass-configs && just ha-call "{{service}}" "{{entity_id}}" {{args}}

# Capture a timestamped live Z-Wave scene inventory snapshot
[group: 'info']
zwave-inventory *args="": _site-newark
	@cd new-hass-configs && just zwave-inventory {{args}}

# Apply instant/fast ramp settings across the live Z-Wave network
[group: 'deploy']
zwave-apply-instant-ramps *args="": _site-newark
	@cd new-hass-configs && just zwave-apply-instant-ramps {{args}}

# Verify that instant/fast ramp settings are in effect
[group: 'validation']
zwave-verify-instant-ramps *args="": _site-newark
	@cd new-hass-configs && just zwave-verify-instant-ramps {{args}}

# Install repo-owned priority device configs and restart only Z-Wave JS
[group: 'deploy']
zwave-deploy-device-configs: _site-newark
	@cd new-hass-configs && just zwave-deploy-device-configs

# Install/remove the version-guarded Transport Service correction and restart Z-Wave JS
[group: 'deploy']
zwave-driver-hotfix action="install": _site-newark
	@{{nvm_use}} && cd new-hass-configs && just zwave-driver-hotfix "{{action}}"

[group: 'deploy']
zwave-routes action="check": _site-newark
	@{{nvm_use}} && cd new-hass-configs && just zwave-routes "{{action}}"

# List all available addons
[group: 'info']
addons:
	if [ ! -x "{{talos_bin}}" ]; then ./talos/build.sh; fi; \
	"{{talos_bin}}" addon list

# ============================================================================
# SETUP AND DEVELOPMENT
# ============================================================================

# Set up development environment
[group: 'setup']
setup: modules-check
	@set -euo pipefail; \
	REPO_ROOT="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"; \
	cd "$REPO_ROOT"; \
	if git submodule status >/dev/null 2>&1; then \
		git submodule update --init --recursive; \
	fi; \
	bash talos/setup_dev_env.sh

# Kill development services on conflicting ports
[group: 'dev']
kill:
	if [ ! -x "{{talos_bin}}" ]; then ./talos/build.sh; fi; \
	"{{talos_bin}}" ports kill

# Start development environment
[group: 'dev']
dev: modules-check
	@if [ ! -x "{{talos_bin}}" ]; then ./talos/build.sh; fi
	@"{{talos_bin}}" dev

# ============================================================================
# CONFIGURATION SYNC
# ============================================================================

# Fetch live Home Assistant configuration changes into repository
[group: 'config']
fetch-config *args="": _site-newark
	@cd new-hass-configs && just fetch-config {{args}}

# Detect configuration drift between repository and live system
[group: 'config']
detect-changes: _site-newark
	@cd new-hass-configs && just detect-changes

# Show diff and reconciliation options for a config file
[group: 'config']
reconcile FILE: _site-newark
	@cd new-hass-configs && just reconcile {{FILE}}

# Force deploy with optional backup (skips sync checks)
[group: 'deploy']
deploy-force *args="":
	@{{site_run}} require-newark-deploy && cd new-hass-configs && just deploy-force {{args}}

# ============================================================================
# USENET CATALOG
# ============================================================================

# Manage the isolated NAS Git host with the existing dedicated NAS environment.
[group: 'git-host']
git-host action='status': _site-newark
	@if [ {{quote(action)}} = deploy ]; then ./wiki/run with-deployment --scope git-host -- just _git-host {{quote(action)}}; else just _git-host {{quote(action)}}; fi

# Run a controller command with the existing NAS connection configuration.
[group: 'infra']
nas-run command *args: _site-newark
	#!/usr/bin/env bash
	set -euo pipefail
	state="${SMARTHOME_STATE_DIR:-$HOME/.local/share/smarthome}"
	export SMARTHOME_MEDIA_STATE="$state/tree/usenet-infra"
	export UV_CACHE_DIR="{{repo_root}}/build/wiki/uv-cache"
	export UV_PROJECT_ENVIRONMENT="{{repo_root}}/build/wiki/venv"
	exec just --dotenv-path "$SMARTHOME_MEDIA_STATE/.env" --command "$@"

[private]
_git-host action:
	@just nas-run {{controller_python}} git-host/manage.py "$@"

[group: 'git-host']
git-host-test:
	@UV_CACHE_DIR="$PWD/build/wiki/uv-cache" UV_PROJECT_ENVIRONMENT="$PWD/build/wiki/venv" uv run --project wiki --python "$(cat .python-version)" --frozen python -m unittest discover -s git-host -p 'test_*.py' -v
	@shellcheck git-host/backup.sh

# Run any infrastructure recipe without maintaining a second command list.
# Use `just usenet --list`; offline recovery also requires root --no-dotenv.
[group: 'usenet']
usenet *args:
	@{{module_run}} usenet-infra "$@"

# Check repository-wide recovery inventory metadata without reading secrets.
[group: 'backup']
[positional-arguments]
secrets-check *args:
	#!/usr/bin/env bash
	set -euo pipefail
	exec {{module_run}} usenet-infra --no-dotenv secrets-check "$@"

# Cache reviewed recovery tools without loading infrastructure dotenv inputs.
[group: 'backup']
usenet-crypto-bootstrap:
	@{{module_run}} usenet-infra --no-dotenv crypto-bootstrap

# Record the public SOPS recipient from the one-process SOPS_AGE_KEY environment value.
[group: 'backup']
[positional-arguments]
usenet-recovery-master-init confirmation:
	#!/usr/bin/env bash
	set -euo pipefail
	exec {{module_run}} usenet-infra --no-dotenv recovery-master-init "$1"

# Restore ignored local secrets from the committed SOPS vault and a one-process identity.
[group: 'backup']
[positional-arguments]
setup-secrets *args:
	#!/usr/bin/env bash
	set -euo pipefail
	exec {{module_run}} usenet-infra --no-dotenv setup-secrets "$@"

# Encrypt the current allowlisted local inputs into the committed SOPS vault.
[group: 'backup']
[positional-arguments]
secrets-encrypt *args:
	#!/usr/bin/env bash
	set -euo pipefail
	exec {{module_run}} usenet-infra --no-dotenv secrets-encrypt "$@"

# Capture allowlisted states/archives into a new encrypted recovery package.
[group: 'backup']
[positional-arguments]
recovery-capture *args:
	#!/usr/bin/env bash
	set -euo pipefail
	exec {{module_run}} usenet-infra --no-dotenv recovery-capture "$@"

# Authenticate all recovery content offline using the master and restored vault.
[group: 'backup']
[positional-arguments]
recovery-verify *args:
	#!/usr/bin/env bash
	set -euo pipefail
	exec {{module_run}} usenet-infra --no-dotenv recovery-verify "$@"

# Restore authenticated state/archive files; existing different files are refused.
[group: 'backup']
[positional-arguments]
recovery-restore *args:
	#!/usr/bin/env bash
	set -euo pipefail
	exec {{module_run}} usenet-infra --no-dotenv recovery-restore "$@"

# Store or retrieve ciphertext through the dedicated, pinned NAS connection.
[group: 'backup']
[positional-arguments]
recovery-store *args:
	#!/usr/bin/env bash
	set -euo pipefail
	exec {{module_run}} usenet-infra --no-dotenv recovery-store "$@"

# Clone published source, restore the vault, retrieve NAS ciphertext and verify recovery.
[group: 'backup']
[positional-arguments]
recovery-drill *args:
	#!/usr/bin/env bash
	set -euo pipefail
	exec {{module_run}} usenet-infra --no-dotenv recovery-drill "$@"

# List canonical items and whether each is cached on the QNAP
[group: 'usenet']
catalog-list:
	@{{module_run}} usenet-infra catalog-list

# Summarize canonical and QNAP cache state
[group: 'usenet']
catalog-status:
	@{{module_run}} usenet-infra catalog-status

# Pull and verify one canonical item into the QNAP cache
[group: 'usenet']
catalog-pull item:
	#!/usr/bin/env bash
	set -euo pipefail
	exec {{module_run}} usenet-infra catalog-pull "$1"

# Delete only one QNAP cached copy
[group: 'usenet']
catalog-evict item:
	#!/usr/bin/env bash
	set -euo pipefail
	exec {{module_run}} usenet-infra catalog-evict "$1"

# List or inspect native Movies/TV titles available for selective NAS copying
[group: 'usenet']
native-list:
	@{{module_run}} usenet-infra native-list

[group: 'usenet']
native-status:
	@{{module_run}} usenet-infra native-status

[group: 'usenet']
[positional-arguments]
native-pull item:
	#!/usr/bin/env bash
	set -euo pipefail
	exec {{module_run}} usenet-infra native-pull "$1"

[group: 'usenet']
[positional-arguments]
native-evict item:
	#!/usr/bin/env bash
	set -euo pipefail
	exec {{module_run}} usenet-infra native-evict "$1"

# Run local validation for the Usenet infrastructure project
[group: 'usenet']
usenet-test:
	@{{module_run}} usenet-infra test

[group: 'usenet']
usenet-discovery-health:
	@{{module_run}} usenet-infra discovery-health

# Deploy only the private, static NAS Usenet wiki.
[group: 'usenet']
usenet-wiki-deploy:
	@just wiki-deploy

# Build and validate the private smarthome field guide.
[group: 'wiki']
wiki-build: modules-check
	@./wiki/run build

[group: 'wiki']
wiki-check: modules-check
	@./wiki/run check

# Use the SOPS-backed wiki credential, prompting to add it only when missing.
[group: 'wiki']
wiki-check-runtime-access:
	@{{module_run}} identity-infra wiki-check-runtime-access

[group: 'wiki']
wiki-preview: modules-check
	@./wiki/run preview

[group: 'wiki']
wiki-deploy: _site-newark modules-check
	@./wiki/run deploy

[group: 'wiki']
wiki-rollback: _site-newark modules-check
	@./wiki/run rollback

[group: 'wiki']
[positional-arguments]
wiki-review component reason:
	@./wiki/run review "$1" "$2"

[private]
wiki-model-export:
	#!/usr/bin/env bash
	set -euo pipefail
	export NVM_DIR="{{repo_root}}/build/nvm"
	{{nvm_use}}
	mkdir -p "{{repo_root}}/build/wiki"
	cd "{{repo_root}}/new-hass-configs/config-generator"
	if [ ! -f node_modules/.package-lock.json ] || [ package-lock.json -nt node_modules/.package-lock.json ]; then npm ci >&2; fi
	npm run build >&2
	node dist/wiki-export.js > "{{repo_root}}/build/wiki/model.json"

# Check cloud applications, Storage Box access, failures, and scratch space
[group: 'usenet']
usenet-cloud-health:
	@{{module_run}} usenet-infra cloud-health

# Check Storage Box access, transfer failures, and QNAP cache capacity
[group: 'usenet']
usenet-qnap-health:
	@{{module_run}} usenet-infra qnap-health

# Open the configured Storage Box SMB share URLs as Finder volumes on macOS.
# Copy mounts.local.env.example to mounts.local.env and set STORAGEBOX_SMB_VOLUMES.
[group: 'storage']
mount-storage-box:
	#!/usr/bin/env bash
	set -euo pipefail
	REPO_ROOT="$(git rev-parse --show-toplevel)"
	CONFIG_FILE="${MOUNT_CONFIG_FILE:-${REPO_ROOT}/mounts.local.env}"
	explicit_urls="${STORAGEBOX_SMB_VOLUMES:-}"
	if [[ -f "${CONFIG_FILE}" ]]; then
		# This local file contains only SMB URLs; Finder/Keychain retains passwords.
		source "${CONFIG_FILE}"
	fi
	VOLUME_URLS="${explicit_urls:-${STORAGEBOX_SMB_VOLUMES:-}}"
	if [[ "${MOUNT_DRY_RUN:-0}" != "1" && "$(uname)" != "Darwin" ]]; then
		echo "This recipe mounts macOS Finder volumes; run it on your Mac." >&2
		exit 1
	fi
	: "${VOLUME_URLS:?Set STORAGEBOX_SMB_VOLUMES in mounts.local.env (see mounts.local.env.example).}"
	IFS=',' read -r -a urls <<< "${VOLUME_URLS}"
	for url in "${urls[@]}"; do
		url="${url#"${url%%[![:space:]]*}"}"
		url="${url%"${url##*[![:space:]]}"}"
		[[ -n "${url}" ]] || continue
		[[ "${url}" =~ ^smb://[^/]+/.+$ ]] || { echo "Invalid SMB URL: ${url}" >&2; exit 1; }
		authority="${url#smb://}"; authority="${authority%%/*}"
		[[ "${authority}" != *:*@* ]] || { echo "Do not put an SMB password in mounts.local.env." >&2; exit 1; }
		if [[ "${MOUNT_DRY_RUN:-0}" == "1" ]]; then
			echo "Would open ${url}"
		else
			open "${url}"
		fi
	done

# Open the configured Usenet NAS SMB share URLs as Finder volumes on macOS.
# The example configuration covers the current Usenet and Container NAS shares.
[group: 'storage']
mount-usenet-nas:
	#!/usr/bin/env bash
	set -euo pipefail
	REPO_ROOT="$(git rev-parse --show-toplevel)"
	CONFIG_FILE="${MOUNT_CONFIG_FILE:-${REPO_ROOT}/mounts.local.env}"
	explicit_urls="${USENET_NAS_SMB_VOLUMES:-}"
	if [[ -f "${CONFIG_FILE}" ]]; then
		# This local file contains only SMB URLs; Finder/Keychain retains passwords.
		source "${CONFIG_FILE}"
	fi
	VOLUME_URLS="${explicit_urls:-${USENET_NAS_SMB_VOLUMES:-}}"
	if [[ "${MOUNT_DRY_RUN:-0}" != "1" && "$(uname)" != "Darwin" ]]; then
		echo "This recipe mounts macOS Finder volumes; run it on your Mac." >&2
		exit 1
	fi
	: "${VOLUME_URLS:?Set USENET_NAS_SMB_VOLUMES in mounts.local.env (see mounts.local.env.example).}"
	IFS=',' read -r -a urls <<< "${VOLUME_URLS}"
	for url in "${urls[@]}"; do
		url="${url#"${url%%[![:space:]]*}"}"
		url="${url%"${url##*[![:space:]]}"}"
		[[ -n "${url}" ]] || continue
		[[ "${url}" =~ ^smb://[^/]+/.+$ ]] || { echo "Invalid SMB URL: ${url}" >&2; exit 1; }
		authority="${url#smb://}"; authority="${authority%%/*}"
		[[ "${authority}" != *:*@* ]] || { echo "Do not put an SMB password in mounts.local.env." >&2; exit 1; }
		if [[ "${MOUNT_DRY_RUN:-0}" == "1" ]]; then
			echo "Would open ${url}"
		else
			open "${url}"
		fi
	done

# ============================================================================
# ALIASES FOR COMMON COMMANDS
# ============================================================================

# Aliases for deployment
alias d := deploy
alias dd := deploy-dry-run
alias dv := deploy-verbose
alias df := deploy-force

# Aliases for configuration sync
alias fc := fetch-config
alias dc := detect-changes

# Aliases for testing
alias t := test

# Aliases for development
alias s := setup
alias k := kill

# Aliases for information
alias ls := addons

# Open Filex through a loopback-only encrypted SSH tunnel.
[group: 'usenet']
[positional-arguments]
usenet-filex-ui route="direct":
	{{module_run}} usenet-infra filex-ui "$1"

[group: 'network']
[positional-arguments]
dns-check *args:
    @just nas-run {{controller_python}} network-infra/dns/manage.py check "$@"

# Discover Bonjour hostnames; preview by default, --apply deploys to both resolvers.
[group: 'network']
[positional-arguments]
dns-discover *args:
    @just nas-run {{controller_python}} network-infra/dns/manage.py discover "$@"

[group: 'network']
dns-auto-deploy:
    @just nas-run {{controller_python}} network-infra/dns/manage.py auto-deploy

[group: 'network']
dns-auto-status:
    @just nas-run {{controller_python}} network-infra/dns/manage.py auto-status

[group: 'network']
dns-auto-stop:
    @just nas-run {{controller_python}} network-infra/dns/manage.py auto-stop

[group: 'network']
dns-test:
    @UV_CACHE_DIR="$PWD/build/wiki/uv-cache" UV_PROJECT_ENVIRONMENT="$PWD/build/wiki/venv" uv run --project wiki --python "$(cat .python-version)" --frozen python -m unittest discover -s network-infra/dns -v

[group: 'network']
unifi-mcp:
    @./network-infra/unifi-mcp/run.sh

# Offline IPv4 allocation lookup, saved reservation check and gateway cabling.
[group: 'network']
[positional-arguments]
network-addresses site action='show' *args:
    @PYENV_VERSION={{quote(trim(read(repo_root / ".python-version")))}} pyenv exec python -B network-infra/unifi-mcp/addresses.py "$@"

# Check the selected registration's credential lookup and pinned tool list offline.
[group: 'network']
unifi-mcp-check:
    @./network-infra/unifi-mcp/run.sh --check

# Verify both site registrations with fixture credentials and a cached package.
[group: 'network']
unifi-mcp-preflight registration="":
    @./network-infra/unifi-mcp/run.sh --preflight {{if registration == "" { "" } else { quote(registration) }}}

[group: 'network']
dns-deploy:
	@just nas-run {{controller_python}} network-infra/dns/manage.py deploy

[group: 'network']
[positional-arguments]
dns-rollback-primary snapshot:
	@just nas-run {{controller_python}} network-infra/dns/manage.py rollback-primary --snapshot "$1"

# Device-free Core API/script scheduler measurements for the isolated Plex trial.
[group: 'diagnostics']
[positional-arguments]
plex-ha-probe phase output seconds="120": _site-newark
    @{{nvm_use}} && cd new-hass-configs/config-generator && npm run build
    @{{nvm_use}} && node tools/plex-ha-trial.cjs "$1" "$2" "$3"

[group: 'diagnostics']
[positional-arguments]
plex-secondary action token_file: _site-newark
    @{{nvm_use}} && node tools/plex-secondary.cjs "$1" "$2"

[group: 'diagnostics']
plex-secondary-test:
    @{{nvm_use}} && node --test tools/plex-secondary.test.cjs

# Controller-side Home Assistant integration for the media recovery notification.
[group: 'infra']
usenet-notification-install config: _site-newark
    #!/usr/bin/env bash
    set -euo pipefail
    export NVM_DIR="{{repo_root}}/build/nvm"
    {{nvm_use}}
    just --justfile new-hass-configs/Justfile --working-directory new-hass-configs home-assistant-build
    exec python3 tools/workspace/seerr-recovery-ha.py "$1"

[group: 'infra']
identity *args:
    @{{module_run}} identity-infra manage "$@"

[group: 'infra']
dns action *args:
    @just nas-run {{controller_python}} network-infra/dns/manage.py "$@"
