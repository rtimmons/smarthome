# Runs through the dedicated Lehigh Terminal & SSH app. Keep paths literal.
set -euo pipefail
umask 077
config=/config
backups=/backup
if [[ -L "$config" ]]; then
    # Terminal & SSH 10.6 mounts Home Assistant at /homeassistant and creates
    # this compatibility link. No user-provided link or target is accepted.
    [[ $(readlink "$config") == /homeassistant && ! -L /homeassistant ]] || {
        printf '%s\n' 'Unsafe Lehigh configuration mount' >&2
        exit 1
    }
    config=/homeassistant
fi
bootstrap="$config/configuration.yaml"
packages="$config/packages"
package="$packages/smarthome.yaml"

fail() {
    printf '%s\n' "$*" >&2
    exit 1
}

hash_file() {
    sha256sum < "$1" | cut -d' ' -f1
}

file_state() {
    [[ ! -L "$1" ]] || fail "Linked configuration path refused"
    if [[ -f "$1" ]]; then
        hash_file "$1"
    elif [[ -e "$1" ]]; then
        fail "Non-regular configuration path refused"
    else
        printf 'absent\n'
    fi
}

guard_paths() {
    if [[ "$config" == /homeassistant ]]; then
        [[ -L /config && $(readlink /config) == /homeassistant ]] || fail "Unsafe Lehigh configuration mount"
    fi
    [[ -d "$config" && ! -L "$config" && -f "$bootstrap" && ! -L "$bootstrap" ]] ||
        fail "Unsafe Lehigh configuration root or bootstrap"
    [[ ! -L "$packages" && ( ! -e "$packages" || -d "$packages" ) ]] ||
        fail "Unsafe Lehigh packages directory"
    file_state "$package" >/dev/null
}

# Keep this selection in sync with lehigh_backup.py. Runtime logs and changing
# application caches are excluded. These are the YAML and runtime registries
# whose byte agreement we use to bind the backup to the live configuration.
dependency_hash() (
    local bootstrap_override=${1:-} package_override=${2:-} checksum
    cd "$config"
    find . \( -path './.smarthome-deploy.*' -o -path './deps' -o -path '*/__pycache__' \) -prune -o \
        \( -name '*.yaml' -o -name '*.yml' -o -path './themes/*' -o -path './custom_components/*' \
           -o -path './.storage/core.config_entries' -o -path './.storage/core.entity_registry' \
           -o -path './.storage/core.device_registry' \) \( -type f -o -type l \) -print0 |
        while IFS= read -r -d '' path; do
            [[ ! -L "$path" ]] || fail "Linked Lehigh dependency refused"
            case "$path" in
                ./configuration.yaml) checksum=$bootstrap_override ;;
                ./packages/smarthome.yaml) checksum=$package_override ;;
                *) checksum='' ;;
            esac
            [[ "$checksum" != absent ]] || continue
            if [[ -z "$checksum" ]]; then
                checksum=$(hash_file "$path") || exit 1
            fi
            printf '%s  %s\n' "$checksum" "$path"
        done | LC_ALL=C sort | sha256sum | cut -d' ' -f1
)

core_version() {
    ha core info --raw-json | jq -er '.data.version | select(type == "string")'
}

check_health() {
    local port status
    port=$(ha core info --raw-json | jq -er '.data.port | select(type == "number" and . >= 1 and . <= 65535)') || return 1
    ha core stats --raw-json | jq -e '.result == "ok"' >/dev/null || return 1
    # The protected SSH app does not have Core API credentials. A 401 from
    # Core's own API route verifies that the HTTP service is enforcing auth.
    status=$(curl --noproxy '*' -sS --max-time 8 -o /dev/null -w '%{http_code}' "http://homeassistant:$port/api/") || return 1
    [[ "$status" == 401 ]]
}

wait_for_health() {
    local attempt
    for ((attempt=0; attempt<12; attempt++)); do
        if check_health; then
            return 0
        fi
        sleep 2
    done
    return 1
}

backup_hash() {
    [[ "$1" =~ ^[a-zA-Z0-9_-]+\.tar$ ]] || fail "Unsafe Lehigh backup name"
    [[ -d "$backups" && ! -L "$backups" && -f "$backups/$1" && ! -L "$backups/$1" ]] ||
        fail "Lehigh backup archive is absent or unsafe"
    hash_file "$backups/$1"
}

encode_file() {
    [[ $(wc -c < "$1") -le 1048576 ]] || fail "Configuration exceeds the preview limit"
    base64 < "$1" | tr -d '\n'
}

snapshot() {
    guard_paths
    local state dependencies bootstrap_hash version encoded_bootstrap encoded_package
    state=$(file_state "$package")
    dependencies=$(dependency_hash)
    bootstrap_hash=$(hash_file "$bootstrap")
    version=$(core_version)
    encoded_bootstrap=$(encode_file "$bootstrap")
    encoded_package=''
    if [[ "$state" != absent ]]; then
        encoded_package=$(encode_file "$package")
    fi
    [[ $(hash_file "$bootstrap") == "$bootstrap_hash" && $(file_state "$package") == "$state" &&
       $(dependency_hash) == "$dependencies" ]] || fail "Configuration changed during preview"
    # Pipe input JSON so potentially large YAML is not passed to jq as argv.
    printf '%s\n' "$version" "$dependencies" "$bootstrap_hash" "$state" "$encoded_bootstrap" "$encoded_package" |
        jq -Rn '[inputs] | {version: .[0], dependencies: .[1], bootstrap_hash: .[2], package_hash: .[3],
                            bootstrap: .[4], package: .[5]}'
}

apply() (
    # Keep the rollback inputs in the transaction shell after the function ends.
    version=$1 dependencies=$2 old_bootstrap=$3 old_package=$4 new_bootstrap=$5 new_package=$6
    archive_name=$7 archive_hash=$8
    wrote_bootstrap=false wrote_package=false made_packages=false restarted=false
    guard_paths
    # Flock the existing config directory without creating a persistent file.
    exec 9< "$config"
    flock -n 9 || fail "Another Lehigh config deployment is active"
    shopt -s nullglob
    pending=("$config"/.smarthome-deploy.*)
    (( ${#pending[@]} == 0 )) || fail "A previous Lehigh deployment requires recovery"
    [[ $(core_version) == "$version" && $(dependency_hash) == "$dependencies" &&
       $(hash_file "$bootstrap") == "$old_bootstrap" && $(file_state "$package") == "$old_package" &&
       $(backup_hash "$archive_name") == "$archive_hash" ]] || fail "Lehigh inputs changed since validation"
    check_health || fail "Lehigh baseline is unhealthy"

    staging=$(mktemp -d "$config/.smarthome-deploy.XXXXXXXX")
    candidate_bootstrap="$staging/config-new"
    candidate_package="$staging/package-new"

    # The subshell invokes rollback through its EXIT trap.
    # shellcheck disable=SC2329
    rollback() {
        local status=$? restored=true
        trap - EXIT
        trap '' HUP INT TERM
        if (( status != 0 )); then
            if $wrote_bootstrap; then
                if [[ $(file_state "$bootstrap") == "$new_bootstrap" ]]; then
                    mv -fT "$staging/config-old" "$bootstrap" || restored=false
                elif [[ $(file_state "$bootstrap") != "$old_bootstrap" ]]; then
                    restored=false
                fi
            fi
            if $wrote_package; then
                if [[ $(file_state "$package") == "$new_package" ]]; then
                    if [[ "$old_package" == absent ]]; then
                        unlink "$package" || restored=false
                    else
                        mv -fT "$staging/package-old" "$package" || restored=false
                    fi
                elif [[ $(file_state "$package") != "$old_package" ]]; then
                    restored=false
                fi
            fi
            if $made_packages; then
                rmdir "$packages" || restored=false
            fi
            if $restarted && $restored; then
                ha core check >/dev/null 2>&1 && ha core restart >/dev/null 2>&1 && wait_for_health || restored=false
            fi
            if ! $restored; then
                printf 'Lehigh rollback requires intervention; files retained at %s\n' "$staging" >&2
                exit 1
            fi
            printf 'Lehigh transaction failed; restored managed files\n' >&2
        fi
        rm -rf -- "$staging"
        exit "$status"
    }
    trap rollback EXIT
    trap 'exit 1' HUP INT TERM

    cp -p "$bootstrap" "$staging/config-old"
    cp -p "$bootstrap" "$candidate_bootstrap"
    if [[ "$old_package" != absent ]]; then
        cp -p "$package" "$staging/package-old"
        cp -p "$package" "$candidate_package"
    fi

    # A line per candidate. Core diagnostics can contain resolved YAML values.
    IFS= read -r encoded_bootstrap
    IFS= read -r encoded_package
    printf '%s' "$encoded_bootstrap" | base64 -d > "$candidate_bootstrap"
    printf '%s' "$encoded_package" | base64 -d > "$candidate_package"
    [[ $(hash_file "$candidate_bootstrap") == "$new_bootstrap" &&
       $(hash_file "$candidate_package") == "$new_package" ]] || fail "Staged files differ from reviewed candidate"

    guard_paths
    [[ $(core_version) == "$version" && $(dependency_hash) == "$dependencies" &&
       $(hash_file "$bootstrap") == "$old_bootstrap" && $(file_state "$package") == "$old_package" ]] ||
        fail "Lehigh inputs changed during staging"
    if [[ ! -d "$packages" ]]; then
        mkdir "$packages"
        made_packages=true
    fi
    if [[ "$new_package" != "$old_package" ]]; then
        wrote_package=true
        mv -fT "$candidate_package" "$package"
    fi
    if [[ "$new_bootstrap" != "$old_bootstrap" ]]; then
        wrote_bootstrap=true
        mv -fT "$candidate_bootstrap" "$bootstrap"
    fi
    ha core check >/dev/null 2>&1 || fail "Lehigh Supervisor rejected the candidate before restart"
    [[ $(core_version) == "$version" && $(hash_file "$bootstrap") == "$new_bootstrap" &&
       $(file_state "$package") == "$new_package" &&
       $(dependency_hash "$old_bootstrap" "$old_package") == "$dependencies" ]] ||
        fail "Lehigh candidate changed before restart"
    restarted=true
    ha core restart >/dev/null 2>&1 || fail "Lehigh Core restart failed"
    wait_for_health || fail "Lehigh baseline did not recover"
    [[ $(core_version) == "$version" && $(hash_file "$bootstrap") == "$new_bootstrap" &&
       $(file_state "$package") == "$new_package" ]] || fail "Lehigh candidate changed during restart"
    printf 'applied\n'
)

case "$1" in
    snapshot) snapshot ;;
    backup-hash) backup_hash "$2" ;;
    apply) shift; apply "$@" ;;
    *) fail "Unknown Lehigh deployment action" ;;
esac
