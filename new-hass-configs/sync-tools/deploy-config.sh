#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONFIG_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
TMP_DIR="${HASS_CONFIG_TMP_DIR:-/tmp/new-hass-configs}"
REMOTE="${HASS_CONFIG_REMOTE:-root@hass.home.arpa}"
REMOTE_CONFIG="${HASS_CONFIG_REMOTE_DIR:-/config}"

RSYNC_PROTECT_FILTERS=(
  "--filter=protect .storage/***"
  "--filter=protect .cloud/***"
  "--filter=protect .cache/***"
  "--filter=protect .ssh/***"
  "--filter=protect ssh/***"
  "--filter=protect ssl/***"
  "--filter=protect addons/***"
  "--filter=protect addon_configs/***"
  "--filter=protect share/***"
  "--filter=protect media/***"
  "--filter=protect www/***"
  "--filter=protect custom_components/***"
  "--filter=protect deps/***"
  "--filter=protect tts/***"
  "--filter=protect esphome/***"
  "--filter=protect backups/***"
  "--filter=protect .recovery-*/***"
  "--filter=protect blueprints/template/***"
)

LOCAL_REPO_EXCLUDES=(
  "--exclude=build/***"
  "--exclude=config-generator/***"
  "--exclude=backups/***"
  "--exclude=inventory_snapshots/***"
)

DEPLOY_FILTERS=(
  "--exclude=.git/"
  "--exclude=.cloud/"
  "--exclude=.storage/"
  "--exclude=deps/"
  "--exclude=tts/"
  "--exclude=secrets.yaml"
  "--exclude=*.db*"
  "--exclude=*.log"
  "--exclude=*.pickle"
  "--exclude=*.uuid"
  "--exclude=*~"
  "--exclude=*.pyc"
  "--exclude=__pycache__/"
  "--include=*/"
  "--include=/light_profiles.csv"
  "--include=*.yaml"
  "--include=*.yml"
  "--include=*.json"
  "--include=*.sh"
  "--exclude=*"
)

# Receiver-owned inputs needed by Core's checker. Keep authentication storage,
# media and runtime databases out of the temporary local copy.
PREVIEW_INPUT_FILTERS=(
  "--include=/secrets.yaml"
  "--include=/.storage/"
  "--include=/.storage/core.config_entries"
  "--include=/.storage/core.area_registry"
  "--include=/.storage/core.device_registry"
  "--include=/.storage/core.entity_registry"
  "--include=/.storage/repairs.issue_registry"
  "--exclude=__pycache__/"
  "--include=/custom_components/***"
  "--include=/blueprints/"
  "--include=/blueprints/template/***"
  "--exclude=*"
)

monotonic_ms() {
  python3 -c 'import time; print(round(time.monotonic() * 1000))'
}

run_metric() {
  local phase="$1"
  shift
  local started_ms finished_ms exit_code status
  started_ms="$(monotonic_ms)"
  set +e
  "$@"
  exit_code=$?
  set -e
  finished_ms="$(monotonic_ms)"
  status="ok"
  if [ "$exit_code" -ne 0 ]; then status="error"; fi
  printf '__TALOS_CONFIG_METRIC__\t%s\t%s\t%s\t%s\n' \
    "$phase" "$started_ms" "$finished_ms" "$status" >&2
  return "$exit_code"
}

require_tools() {
  for bin in python3 rsync ssh; do
    if ! command -v "$bin" >/dev/null 2>&1; then
      echo "Missing required tool: $bin" >&2
      exit 1
    fi
  done
}

rsync_config() {
  # Upload configuration contents, never workstation-only link targets.
  rsync --copy-links "$@" \
    "${RSYNC_PROTECT_FILTERS[@]}" \
    --prune-empty-dirs \
    "${LOCAL_REPO_EXCLUDES[@]}" \
    "${DEPLOY_FILTERS[@]}"
}

generate() {
  cd "$CONFIG_DIR"
  just generate
}

precheck() {
  cd "$CONFIG_DIR"
  run_metric "config.generate" generate
  run_metric "config.sync_check" just sync-check
  echo "Config deployment precheck passed"
}

compare_config() (
  # macOS openrsync cannot checksum a dereferenced source symlink. Materialize
  # only the filtered deployment files before comparing their actual contents.
  cd "$CONFIG_DIR"
  umask 077
  local comparison_dir
  comparison_dir="$(mktemp -d)"
  trap 'rm -rf "$comparison_dir"' EXIT
  rsync_config -a . "$comparison_dir/"
  if [[ "$1" == *:* ]]; then
    source "${SCRIPT_DIR}/ha-ssh.sh"
    [[ "$1" == "${HASS_CONFIG_REMOTE}:"* ]] || {
      echo 'Configuration comparison target conflicts with SITE=newark' >&2
      exit 1
    }
    rsync_config -anic --delete -e "${HA_RSYNC_SHELL}" "$comparison_dir/" "$1"
  else
    # Local comparisons are also used by offline checkout recovery tests.
    rsync_config -anic --delete "$comparison_dir/" "$1"
  fi
)

needed() {
  source "${SCRIPT_DIR}/ha-ssh.sh"
  cd "$CONFIG_DIR"
  local raw_changes
  raw_changes="$(run_metric "config.rsync_dry_run" \
    compare_config "${REMOTE}:${REMOTE_CONFIG}/")"

  if printf '%s\n' "$raw_changes" | awk 'NF && !($2 == "./" && substr($1, 1, 2) == ".d") && $1 !~ /^[.]f[.][.]t/ { found = 1 } END { exit found ? 0 : 1 }'; then
    printf 'true\n'
  else
    printf 'false\n'
  fi
}

preview() (
  cd "$CONFIG_DIR"
  local core_version staging check_status machine endpoint
  local -a runtime=()
  if [[ -n "${DOCKER_HOST+x}${DOCKER_CONTEXT+x}${CONTAINER_HOST+x}${CONTAINER_CONNECTION+x}" ]]; then
    echo "Unset container endpoint overrides to preview on a local engine." >&2
    return 1
  fi

  if command -v podman >/dev/null; then
    case "$(uname -s)" in
      Linux)
        if [[ "$(podman --remote=false info --format '{{.Host.ServiceIsRemote}}' 2>/dev/null)" == false ]]; then
          runtime=(podman --remote=false)
        fi
        ;;
      Darwin)
        # Pin the running local machine's forwarded socket, regardless of the
        # system connection default, which can name a remote SSH endpoint.
        if machine="$(podman machine info --format '{{.Host.CurrentMachine}}' 2>/dev/null)" &&
           endpoint="$(podman machine inspect --format '{{if eq .State "running"}}{{.ConnectionInfo.PodmanSocket.Path}}{{end}}' -- "$machine" 2>/dev/null)" &&
           [[ "$endpoint" == /* && -S "$endpoint" ]]; then
          runtime=(podman --url "unix://$endpoint")
        fi
        ;;
    esac
  fi
  if [[ ${#runtime[@]} -eq 0 ]] && command -v docker >/dev/null &&
     endpoint="$(docker context inspect --format '{{.Endpoints.docker.Host}}' 2>/dev/null)" &&
     [[ "$endpoint" == unix:///* && -S "${endpoint#unix://}" ]]; then
    runtime=(docker --host "$endpoint")
  fi
  if [[ ${#runtime[@]} -eq 0 ]]; then
    echo "Start a local Podman engine or select a Docker context with a local Unix socket." >&2
    return 1
  fi

  if ! core_version="$(ssh "${HA_SSH_ARGS[@]}" "$REMOTE" 'ha core info --raw-json' |
    python3 -c 'import json, sys; print(json.load(sys.stdin)["data"]["version"])')"; then
    echo "Could not read the installed Newark Core version." >&2
    return 1
  fi
  if [[ ! "$core_version" =~ ^[0-9]{4}[.][0-9]{1,2}[.][0-9]{1,2}$ ]]; then
    echo "The installed Core version does not identify a supported release image." >&2
    return 1
  fi

  generate
  umask 077
  staging="$(mktemp -d "${TMPDIR:-/tmp}/smarthome-config-preview.XXXXXX")"
  trap 'rm -rf -- "$staging"' EXIT
  trap 'exit 130' INT
  trap 'exit 143' TERM
  mkdir "$staging/candidate" "$staging/config"
  rsync_config -a . "$staging/candidate/"

  echo "Changes against Newark /config (dry run):"
  rsync_config -a --dry-run --itemize-changes --checksum --delete \
    -e "$HA_RSYNC_SHELL" "$staging/candidate/" "$REMOTE:/config/"

  rsync -rt --prune-empty-dirs "${PREVIEW_INPUT_FILTERS[@]}" \
    -e "$HA_RSYNC_SHELL" "$REMOTE:/config/" "$staging/config/"
  rsync -a "$staging/candidate/" "$staging/config/"
  # The owner-only parent protects the staged copy. The read-only
  # bind is readable under either rootful or rootless UID mappings.
  chmod -R a+rX "$staging/config"

  echo "Checking the candidate with isolated Core $core_version..."
  if "${runtime[@]}" run --rm --network none --cap-drop ALL \
    --security-opt no-new-privileges --log-driver none \
    --volume "$staging/config:/config:ro" --entrypoint python3 \
    "ghcr.io/home-assistant/home-assistant:$core_version" -c '
import os
import sys
from importlib.metadata import version

if version("homeassistant") != sys.argv[1]:
    sys.exit(65)
os.execv(sys.executable, [sys.executable, "-m", "homeassistant", "--script", "check_config",
                          "--config", "/config", "--json", "--fail-on-warnings"])
    ' "$core_version" >"$staging/results.json" 2>"$staging/check.stderr"; then
    echo "Isolated Core configuration check passed."
  else
    check_status=$?
    if [[ "$check_status" -ne 1 ]]; then
      echo "Matching Core could not run the configuration checker (exit $check_status)." >&2
      return "$check_status"
    fi

    # Checker output may include resolved secret values. Report counts only.
    python3 -c '
import json
from pathlib import Path
import sys

results, diagnostics = map(Path, sys.argv[1:])
try:
    data = json.loads(results.read_text())
    errors, warnings = int(data["total_errors"]), int(data["total_warnings"])
except (ValueError, KeyError, TypeError):
    # Core can exit before emitting JSON when it cannot load the YAML.
    if any("Fatal error while loading config" in path.read_text(errors="replace")
           for path in (results, diagnostics)):
        sys.exit("Core could not load the candidate YAML. Check includes and secret references.")
    sys.exit("The isolated Core checker failed before returning validation results.")
sys.exit(f"Isolated Core configuration check failed (errors {errors}, warnings {warnings}).")
' "$staging/results.json" "$staging/check.stderr"
  fi
)

apply_config() {
  source "${SCRIPT_DIR}/ha-ssh.sh"
  cd "$CONFIG_DIR"
  local remote_rsync_args
  printf -v remote_rsync_args '%q ' "${RSYNC_PROTECT_FILTERS[@]}" "${DEPLOY_FILTERS[@]}"
  run_metric "config.prepare_staging" \
    ssh "${HA_SSH_ARGS[@]}" "$REMOTE" "rm -rf \"${TMP_DIR}\" && mkdir -p \"${TMP_DIR}\""
  run_metric "config.upload_staging" \
    rsync_config -av --delete -e "${HA_RSYNC_SHELL}" . "${REMOTE}:${TMP_DIR}/"
  run_metric "config.copy_secrets" \
    ssh "${HA_SSH_ARGS[@]}" "$REMOTE" "if [ -f ${REMOTE_CONFIG}/secrets.yaml ]; then cp ${REMOTE_CONFIG}/secrets.yaml \"${TMP_DIR}\"/; fi"
  run_metric "config.backup" ssh "${HA_SSH_ARGS[@]}" "$REMOTE" "\
    backup_dir=\"/tmp/hass-config-backup\" && \
    rm -rf \"\${backup_dir}\" && \
    mkdir -p \"\${backup_dir}\" && \
    rsync -a --delete ${REMOTE_CONFIG}/ \"\${backup_dir}\"/"
  run_metric "config.sync" ssh "${HA_SSH_ARGS[@]}" "$REMOTE" "\
    rsync -av --delete --prune-empty-dirs \
      ${remote_rsync_args} \
      \"${TMP_DIR}\"/ ${REMOTE_CONFIG}/"
  run_metric "config.backup_cleanup" \
    ssh "${HA_SSH_ARGS[@]}" "$REMOTE" "rm -rf /tmp/hass-config-backup"
  run_metric "config.core_restart" ssh "${HA_SSH_ARGS[@]}" "$REMOTE" \
    'for attempt in 1 2 3 4 5 6 7 8 9 10; do if ha core restart >/tmp/ha-core-restart.out 2>&1; then rm -f /tmp/ha-core-restart.out; exit 0; fi; if ! grep -q "Another job is running for job group home_assistant_core" /tmp/ha-core-restart.out; then cat /tmp/ha-core-restart.out >&2; rm -f /tmp/ha-core-restart.out; exit 1; fi; sleep 3; done; cat /tmp/ha-core-restart.out >&2; rm -f /tmp/ha-core-restart.out; exit 1'
  run_metric "config.staging_cleanup" \
    ssh "${HA_SSH_ARGS[@]}" "$REMOTE" "rm -rf \"${TMP_DIR}\""
}

deploy() {
  precheck
  if [ "$(needed)" = "true" ]; then
    apply_config
  else
    echo "Home Assistant configs unchanged; skipping config deploy and restart."
  fi
}

main() {
  case "${1:-}" in
    apply|deploy) bash "${CONFIG_DIR}/../tools/sites/run" require-newark-deploy ;;
    precheck|needed|preview) ;;
    *)
      echo "Usage: $0 {precheck|needed|preview|apply|deploy}" >&2
      exit 2
      ;;
  esac
  source "${SCRIPT_DIR}/ha-ssh.sh"
  # The outermost deployment prepares and publishes documentation exactly once.
  if [[ -z "${SMARTHOME_WIKI_DEPLOY_ACTIVE:-}" && ( "${1:-}" == deploy || "${1:-}" == apply ) ]]; then
    exec "${CONFIG_DIR}/../wiki/run" with-deployment --scope home-assistant-config -- "$0" "$@"
  fi
  require_tools
  case "${1:-}" in
    precheck) precheck ;;
    needed) needed ;;
    preview) preview ;;
    apply) apply_config ;;
    deploy) deploy ;;
  esac
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then main "$@"; fi
