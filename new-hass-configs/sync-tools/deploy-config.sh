#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONFIG_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
REMOTE="${HASS_CONFIG_REMOTE:-root@hass.home.arpa}"
REMOTE_CONFIG=/config
NAS_HEALTH_PACKAGE=packages/nas_backup_health.yaml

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

# Keep receiver-owned files out of both the candidate and the recovery copy.
RSYNC_HIDE_FILTERS=()
for filter in "${RSYNC_PROTECT_FILTERS[@]}"; do
  RSYNC_HIDE_FILTERS+=("${filter/protect /hide }")
done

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

configure_nas_health_policy() {
  local package="$CONFIG_DIR/$NAS_HEALTH_PACKAGE" template="$CONFIG_DIR/optional-packages/nas_backup_health.yaml.in"
  nas_health_intent="$(python3 -B "$SCRIPT_DIR/../../tools/checkout/state.py" nas-backup-health-intent)" || {
    printf '%s\n' "$nas_health_intent" >&2
    return 1
  }
  case "$nas_health_intent" in
    unknown)
      RSYNC_PROTECT_FILTERS+=("--filter=protect /$NAS_HEALTH_PACKAGE")
      RSYNC_HIDE_FILTERS+=("--filter=hide /$NAS_HEALTH_PACKAGE")
      ;;
    enabled)
      if [[ -L "$CONFIG_DIR/packages" || -L "$CONFIG_DIR/optional-packages" ||
            ! -L "$package" || "$(readlink "$package")" != ../optional-packages/nas_backup_health.yaml.in ||
            ! -f "$template" || -L "$template" ]]; then
        echo 'Enabled NAS backup health package is missing or unsafe. Run just checkout-prepare.' >&2
        return 1
      fi
      ;;
    disabled)
      if [[ -L "$CONFIG_DIR/packages" || -e "$package" || -L "$package" ]]; then
        echo 'Disabled NAS backup health package still exists in the checkout. Run just checkout-prepare.' >&2
        return 1
      fi
      ;;
    *) return 1 ;;
  esac
}

rsync_config() {
  # Upload configuration contents, never workstation-only link targets.
  rsync --copy-links "$@" \
    "${RSYNC_PROTECT_FILTERS[@]}" \
    "${RSYNC_HIDE_FILTERS[@]}" \
    --prune-empty-dirs \
    "${LOCAL_REPO_EXCLUDES[@]}" \
    "${DEPLOY_FILTERS[@]}"
}

generate() {
  cd "$CONFIG_DIR"
  just generate
}

precheck() {
  (configure_nas_health_policy) || return
  cd "$CONFIG_DIR"
  run_metric "config.generate" generate
  run_metric "config.sync_check" just sync-check
  echo "Config deployment precheck passed"
}

compare_config() (
  # macOS openrsync cannot checksum a dereferenced source symlink. Materialize
  # only the filtered deployment files before comparing their actual contents.
  cd "$CONFIG_DIR" || return
  umask 077
  local comparison_dir nas_health_intent changes line
  configure_nas_health_policy || return
  comparison_dir="$(mktemp -d)" || return
  trap 'rm -rf "$comparison_dir"' EXIT
  rsync_config -a . "$comparison_dir/" || return
  if [[ "$1" == *:* ]]; then
    source "${SCRIPT_DIR}/ha-ssh.sh" || return
    [[ "$1" == "${HASS_CONFIG_REMOTE}:"* ]] || {
      echo 'Configuration comparison target conflicts with SITE=newark' >&2
      exit 1
    }
    changes="$(rsync_config -anic --delete -e "${HA_RSYNC_SHELL}" "$comparison_dir/" "$1")" || return
  else
    # Local comparisons are also used by offline checkout recovery tests.
    changes="$(rsync_config -anic --delete "$comparison_dir/" "$1")" || return
  fi
  # Some rsync versions report the receiver's nonempty parent on stdout.
  # A real itemized update or deletion in that directory still counts.
  while IFS= read -r line; do
    if [[ "$nas_health_intent" == unknown ]]; then
      case "$line" in
        'cannot delete non-empty directory: packages'|rsync\(*\):\ warning:\ *//./packages:\ not\ empty,\ cannot\ delete)
          continue ;;
      esac
    fi
    printf '%s\n' "$line"
  done <<< "$changes"
)

needed() {
  source "${SCRIPT_DIR}/ha-ssh.sh" || return
  cd "$CONFIG_DIR" || return
  local raw_changes
  raw_changes="$(run_metric "config.rsync_dry_run" \
    compare_config "${REMOTE}:${REMOTE_CONFIG}/")" || return

  if printf '%s\n' "$raw_changes" | awk 'NF && !($2 == "./" && substr($1, 1, 2) == ".d") && $1 !~ /^[.]f[.][.]t/ { found = 1 } END { exit found ? 0 : 1 }'; then
    printf 'true\n'
  else
    printf 'false\n'
  fi
}

select_local_core_runtime() {
  local machine endpoint
  CORE_RUNTIME=()
  if [[ -n "${DOCKER_HOST+x}${DOCKER_CONTEXT+x}${CONTAINER_HOST+x}${CONTAINER_CONNECTION+x}" ]]; then
    echo "Unset container endpoint overrides to validate on a local engine." >&2
    return 1
  fi

  if command -v podman >/dev/null; then
    case "$(uname -s)" in
      Linux)
        if [[ "$(podman --remote=false info --format '{{.Host.ServiceIsRemote}}' 2>/dev/null)" == false ]]; then
          CORE_RUNTIME=(podman --remote=false)
        fi
        ;;
      Darwin)
        # Pin the running local machine's forwarded socket, regardless of the
        # system connection default, which can name a remote SSH endpoint.
        if machine="$(podman machine info --format '{{.Host.CurrentMachine}}' 2>/dev/null)" &&
           endpoint="$(podman machine inspect --format '{{if eq .State "running"}}{{.ConnectionInfo.PodmanSocket.Path}}{{end}}' -- "$machine" 2>/dev/null)" &&
           [[ "$endpoint" == /* && -S "$endpoint" ]]; then
          CORE_RUNTIME=(podman --url "unix://$endpoint")
        fi
        ;;
    esac
  fi
  if [[ ${#CORE_RUNTIME[@]} -eq 0 ]] && command -v docker >/dev/null &&
     endpoint="$(docker context inspect --format '{{.Endpoints.docker.Host}}' 2>/dev/null)" &&
     [[ "$endpoint" == unix:///* && -S "${endpoint#unix://}" ]]; then
    CORE_RUNTIME=(docker --host "$endpoint")
  fi
  if [[ ${#CORE_RUNTIME[@]} -eq 0 ]]; then
    echo "Start a local Podman engine or select a Docker context with a local Unix socket." >&2
    return 1
  fi
}

installed_core_version() {
  local core_info core_version
  if ! core_info="$(ssh "${HA_SSH_ARGS[@]}" "$REMOTE" 'ha core info --raw-json')" ||
     ! core_version="$(printf '%s\n' "$core_info" |
       python3 -c 'import json, sys; print(json.load(sys.stdin)["data"]["version"])' 2>/dev/null)"; then
    echo "Could not read the installed Newark Core version." >&2
    return 1
  fi
  if [[ ! "$core_version" =~ ^[0-9]{4}[.][0-9]{1,2}[.][0-9]{1,2}$ ]]; then
    echo "The installed Core version does not identify a supported release image." >&2
    return 1
  fi
  printf '%s\n' "$core_version"
}

sha256_file() {
  python3 -c '
import hashlib
import sys

with open(sys.argv[1], "rb") as source:
    print(hashlib.file_digest(source, "sha256").hexdigest())
' "$1"
}

stage_retained_nas_health() {
  local observed="$1/$NAS_HEALTH_PACKAGE"
  # Preserve links in this narrowly filtered copy so unusual input types are
  # rejected instead of being mistaken for an absent receiver.
  rsync -rlt --specials --include=/packages "--include=/$NAS_HEALTH_PACKAGE" --exclude='*' \
    -e "$HA_RSYNC_SHELL" "$REMOTE:/config/" "$1/" || return
  if [[ -L "$1/packages" || ( -e "$1/packages" && ! -d "$1/packages" ) ||
        -L "$observed" || ( -e "$observed" && ! -f "$observed" ) ]]; then
    echo 'Retained Newark NAS backup health package is unsafe.' >&2
    return 1
  fi
  if [[ -f "$observed" ]]; then
    retained_package="$(sha256_file "$observed")" || return
    echo 'Validating the retained Newark NAS backup health package with the candidate.'
  else
    retained_package=absent
  fi
}

validate_candidate() {
  local staging="$1" core_version="$2" check_status
  mkdir "$staging/config" || return
  rsync -rt --prune-empty-dirs "${PREVIEW_INPUT_FILTERS[@]}" \
    -e "$HA_RSYNC_SHELL" "$REMOTE:/config/" "$staging/config/" || return
  if [[ "$nas_health_intent" == unknown ]]; then
    stage_retained_nas_health "$staging/config" || return
  fi
  tar -xf "$staging/candidate.tar" -C "$staging/config" || return
  # The owner-only parent protects the staged copy. The read-only
  # bind is readable under either rootful or rootless UID mappings.
  chmod -R a+rX "$staging/config" || return

  echo "Checking the candidate with isolated Core $core_version..."
  if "${CORE_RUNTIME[@]}" run --rm --network none --cap-drop ALL \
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
}

activate_candidate() {
  local archive="$1" core_version="$2" digest="$3" retained="$4"
  local remote_stage transaction_args
  remote_stage="$(run_metric "config.prepare_staging" ssh "${HA_SSH_ARGS[@]}" "$REMOTE" \
    'umask 077; mktemp -d /tmp/smarthome-newark-staging.XXXXXXXX')"
  if [[ ! "$remote_stage" =~ ^/tmp/smarthome-newark-staging\.[a-zA-Z0-9]{8}$ ]]; then
    echo 'Newark did not return a valid private staging path.' >&2
    return 1
  fi
  if ! run_metric "config.upload_staging" \
    rsync -a --no-owner --no-group -e "$HA_RSYNC_SHELL" "$archive" "$REMOTE:$remote_stage/candidate.tar"; then
    printf 'Newark upload failed before activation. Inspect private staging at %s.\n' "$remote_stage" >&2
    return 1
  fi
  printf -v transaction_args '%q ' "$remote_stage" "$core_version" "$digest" "$retained" "${RSYNC_PROTECT_FILTERS[@]}" \
    "${RSYNC_HIDE_FILTERS[@]}" "${LOCAL_REPO_EXCLUDES[@]}" "${DEPLOY_FILTERS[@]}"
  run_metric "config.activate" \
    ssh "${HA_SSH_ARGS[@]}" "$REMOTE" "bash -s -- $transaction_args" \
    < "${CONFIG_DIR}/../tools/sites/newark-activate-remote.sh"
}

candidate_operation() (
  cd "$CONFIG_DIR"
  local mode="$1" candidate_workspace core_version digest nas_health_intent retained_package=managed
  configure_nas_health_policy
  select_local_core_runtime
  core_version="$(installed_core_version)"
  if [[ "$mode" == preview ]]; then
    generate
  fi
  umask 077
  candidate_workspace="$(mktemp -d "${TMPDIR:-/tmp}/smarthome-config-$mode.XXXXXX")"
  trap 'rm -rf -- "$candidate_workspace"' EXIT
  trap 'exit 130' INT
  trap 'exit 143' TERM
  mkdir "$candidate_workspace/candidate"
  rsync_config -a . "$candidate_workspace/candidate/"
  if [[ "$nas_health_intent" == enabled && ! -f "$candidate_workspace/candidate/$NAS_HEALTH_PACKAGE" ]] ||
     [[ "$nas_health_intent" != enabled && -e "$candidate_workspace/candidate/$NAS_HEALTH_PACKAGE" ]]; then
    echo 'NAS backup health package does not match the prepared deployment intent.' >&2
    return 1
  fi
  # Freeze the filtered files once. The checker and the remote transaction
  # both unpack this archive, including any dereferenced workstation files.
  python3 -c '
import sys
import tarfile

with tarfile.open(sys.argv[2], "w", format=tarfile.GNU_FORMAT) as archive:
    archive.add(sys.argv[1], arcname=".")
' "$candidate_workspace/candidate" "$candidate_workspace/candidate.tar"

  if [[ "$mode" == preview ]]; then
    echo "Changes against Newark /config (dry run):"
    rsync_config -a --dry-run --itemize-changes --checksum --delete \
      -e "$HA_RSYNC_SHELL" "$candidate_workspace/candidate/" "$REMOTE:/config/"
    validate_candidate "$candidate_workspace" "$core_version"
  else
    digest="$(sha256_file "$candidate_workspace/candidate.tar")"
    run_metric "config.validate" validate_candidate "$candidate_workspace" "$core_version"
    activate_candidate "$candidate_workspace/candidate.tar" "$core_version" "$digest" "$retained_package"
  fi
)

deploy() {
  local changes
  precheck
  changes="$(needed)" || return
  if [ "$changes" = "true" ]; then
    candidate_operation apply
  else
    echo "Home Assistant configs unchanged; skipping config deploy and restart."
  fi
}

main() {
  case "${1:-}" in
    apply|deploy)
      bash "${CONFIG_DIR}/../tools/sites/run" require-newark-deploy
      if [[ "${HASS_CONFIG_REMOTE_DIR:-/config}" != /config || -n "${HASS_CONFIG_TMP_DIR:-}" ]]; then
        echo 'Configuration or staging path override conflicts with SITE=newark' >&2
        exit 1
      fi
      ;;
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
    preview|apply) candidate_operation "$1" ;;
    deploy) deploy ;;
  esac
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then main "$@"; fi
