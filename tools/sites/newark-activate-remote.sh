#!/usr/bin/env bash
# Run over the selected Newark SSH connection. The caller supplies the private
# staging directory, the validated Core version and archive digest, and the
# rsync file selection.
set -euo pipefail
umask 077

staging=$1
validated_version=$2
validated_digest=$3
retained_package=$4
shift 4
filters=("$@")
config=/config
recovery=
wrote_config=false
candidate_synced=false
restart_attempted=false

fail() {
    printf 'Newark activation: %s\n' "$*" >&2
    exit 1
}

sync_files() {
    rsync -a --checksum --delete --prune-empty-dirs "${filters[@]}" "$@"
}

files_match() {
    local changes
    changes=$(rsync -rlnic --delete --prune-empty-dirs "${filters[@]}" "$@") || return 1
    [[ -z "$changes" ]] && return 0
    # Permit only the nonempty-parent advisory when the receiver is retained.
    # Any additional line may represent a real managed change.
    [[ "$retained_package" != managed && "$changes" != *$'\n'* ]] || return 1
    case "$changes" in
        'cannot delete non-empty directory: packages'|rsync\(*\):\ warning:\ *//./packages:\ not\ empty,\ cannot\ delete)
            return 0 ;;
    esac
    return 1
}

retained_package_matches() {
    [[ "$retained_package" == managed ]] && return 0
    local package="$config/packages/nas_backup_health.yaml" checksum
    [[ ! -L "$config/packages" && ( ! -e "$config/packages" || -d "$config/packages" ) &&
       ! -L "$package" ]] || return 1
    if [[ "$retained_package" == absent ]]; then
        [[ ! -e "$package" ]]
    else
        [[ -f "$package" ]] &&
            checksum=$(sha256sum < "$package") &&
            [[ "${checksum%% *}" == "$retained_package" ]]
    fi
}

core_healthy() {
    local port status
    port=$(ha core info --raw-json | jq -er '.data.port | select(type == "number" and . >= 1 and . <= 65535)') || return 1
    ha core stats --raw-json | jq -e '.result == "ok"' >/dev/null || return 1
    status=$(curl --noproxy '*' -sS --max-time 8 -o /dev/null -w '%{http_code}' "http://homeassistant:$port/api/") || return 1
    [[ "$status" == 401 ]]
}

wait_for_core() {
    local attempt
    for ((attempt=0; attempt<12; attempt++)); do
        if core_healthy 2>/dev/null; then
            return 0
        fi
        sleep 2
    done
    return 1
}

restart_core() {
    local attempt output
    for ((attempt=0; attempt<10; attempt++)); do
        retained_package_matches || return 1
        if output=$(ha core restart 2>&1); then
            return 0
        fi
        if [[ "$output" != *"Another job is running for job group home_assistant_core"* ]]; then
            return 1
        fi
        sleep 3
    done
    return 1
}

restore_previous() {
    if $candidate_synced && ! files_match "$staging/candidate/" "$config/"; then
        printf 'Newark managed files changed after the candidate sync.\n' >&2
        return 1
    fi
    sync_files "$recovery/previous/" "$config/" || return 1
    files_match "$recovery/previous/" "$config/" || return 1
    if $restart_attempted; then
        retained_package_matches || return 1
        ha core check >/dev/null 2>&1 || return 1
        files_match "$recovery/previous/" "$config/" && retained_package_matches || return 1
        restart_core && wait_for_core || return 1
        files_match "$recovery/previous/" "$config/" && retained_package_matches
    fi
}

finish() {
    local status=$?
    trap - EXIT
    trap '' HUP INT TERM
    if (( status != 0 )) && $wrote_config; then
        if ! restore_previous; then
            printf 'Newark rollback requires intervention. Recovery copy retained at %s\n' "$recovery" >&2
            rm -rf -- "$staging"
            exit 1
        fi
        printf 'Newark activation failed. Restored the previous managed configuration.\n' >&2
    fi
    if [[ -n "$recovery" ]]; then
        rm -rf -- "$recovery"
    fi
    rm -rf -- "$staging"
    exit "$status"
}

[[ "$staging" =~ ^/tmp/smarthome-newark-staging\.[a-zA-Z0-9]{8}$ &&
   -d "$staging" && ! -L "$staging" && -O "$staging" ]] ||
    fail 'Unsafe staging path'
trap finish EXIT
trap 'exit 1' HUP INT TERM
[[ "$retained_package" == managed || "$retained_package" == absent ||
   "$retained_package" =~ ^[a-f0-9]{64}$ ]] || fail 'Missing retained package validation binding'
[[ "$validated_version" =~ ^[0-9]{4}[.][0-9]{1,2}[.][0-9]{1,2}$ &&
   "$validated_digest" =~ ^[a-f0-9]{64}$ ]] || fail 'Missing candidate validation binding'
[[ -f "$staging/candidate.tar" && ! -L "$staging/candidate.tar" && -O "$staging/candidate.tar" ]] ||
    fail 'Unsafe candidate archive'
for executable in rsync flock ha jq curl tar sha256sum; do
    command -v "$executable" >/dev/null || fail "Required host tool is missing: $executable"
done

if [[ -L "$config" ]]; then
    [[ $(readlink "$config") == /homeassistant && ! -L /homeassistant ]] ||
        fail 'Unsafe configuration mount'
    config=/homeassistant
fi
[[ -d "$config" && -f "$config/configuration.yaml" && ! -L "$config/configuration.yaml" ]] ||
    fail 'The installed configuration is missing or unsafe'
exec 9< "$config"
flock -n 9 || fail 'Another Newark config activation holds the configuration lock'
shopt -s nullglob
pending=("$config"/.recovery-newark-deploy.*)
(( ${#pending[@]} == 0 )) || fail 'A prior activation requires recovery. Inspect .recovery-newark-deploy.* before retrying.'
core_healthy 2>/dev/null || fail 'Core baseline is unhealthy'

archive_checksum=$(sha256sum < "$staging/candidate.tar") || fail 'Could not read the uploaded candidate'
[[ "${archive_checksum%% *}" == "$validated_digest" ]] || fail 'Uploaded candidate differs from the validated archive'
mkdir "$staging/candidate"
tar -xof "$staging/candidate.tar" -C "$staging/candidate" || fail 'Could not unpack the validated candidate'
current_version=$(ha core info --raw-json | jq -er '.data.version | select(type == "string")') ||
    fail 'Could not read the installed Core version'
[[ "$current_version" == "$validated_version" ]] || fail 'Installed Core version changed after candidate validation'
retained_package_matches || fail 'Retained NAS backup health package changed after candidate validation'

recovery=$(mktemp -d "$config/.recovery-newark-deploy.XXXXXXXX")
mkdir "$recovery/previous"
sync_files "$config/" "$recovery/previous/" || fail 'Could not save the managed configuration'
files_match "$config/" "$recovery/previous/" || fail 'Managed files changed during the snapshot'

retained_package_matches || fail 'Retained NAS backup health package changed before candidate sync'
# A failed rsync may have already transferred or deleted some files.
wrote_config=true
sync_files "$staging/candidate/" "$config/" || fail 'Could not sync the candidate'
candidate_synced=true
retained_package_matches || fail 'Retained NAS backup health package changed during candidate sync'
ha core check >/dev/null 2>&1 || fail 'Supervisor rejected the candidate before restart'
files_match "$staging/candidate/" "$config/" || fail 'Managed files changed before restart'
retained_package_matches || fail 'Retained NAS backup health package changed before restart'
restart_attempted=true
restart_core || fail 'Core restart failed'
wait_for_core || fail 'Core did not recover after restart'
files_match "$staging/candidate/" "$config/" || fail 'Managed files changed during restart'
retained_package_matches || fail 'Retained NAS backup health package changed during restart'
printf 'Newark configuration applied. Supervisor check and post-restart health passed.\n'
