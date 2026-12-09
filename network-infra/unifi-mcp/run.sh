#!/usr/bin/env bash
set -euo pipefail
# Keep credentials out of command arguments and stdout, including bash -x use.
set +x
umask 077

launcher_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo_root="$(cd "$launcher_dir/../.." && pwd)"
if [[ "${1:-}" == --preflight && $# -le 2 ]]; then
  # shellcheck source=/dev/null
  PY_VERSION_FILE="$repo_root/.python-version" source "$repo_root/talos/scripts/python_use.sh"
  exec "$TALOS_PYTHON_BIN" -B "$launcher_dir/preflight.py" "${@:2}"
fi
if [[ $# -gt 1 || ( $# -eq 1 && "$1" != --check ) ]]; then
  echo 'Usage: run.sh [--check | --preflight [registration.toml]]' >&2
  exit 2
fi

if [[ -z "${SITE:-}" ]]; then
  echo 'UniFi MCP: set SITE=newark or SITE=lehigh explicitly.' >&2
  exit 1
fi

# Resolve controller and credential name together. The output contains no key.
site_environment="$(bash "$repo_root/tools/sites/run" unifi-shell)"
eval "$site_environment"
export SITE="$SMARTHOME_SITE"
UNIFI_API_KEY="${!SMARTHOME_UNIFI_CREDENTIAL_ENV:-}"
if [[ -z "$UNIFI_API_KEY" || "$UNIFI_API_KEY" == *[[:space:]]* ]]; then
  echo "UniFi MCP: set $SMARTHOME_UNIFI_CREDENTIAL_ENV to a nonempty single-line token in this site's MCP settings." >&2
  exit 1
fi
export UNIFI_API_KEY
unset UBIQUITI_API_KEY UBIQUITI_LEHIGH_API_KEY
export UNIFI_API_TYPE=local
export UNIFI_LOCAL_HOST="$SMARTHOME_UNIFI_HOST"
# The selected private console must never be reached through an ambient proxy.
export NO_PROXY="$UNIFI_LOCAL_HOST" no_proxy="$UNIFI_LOCAL_HOST"
export UNIFI_LOCAL_PORT=443
export UNIFI_LOCAL_VERIFY_SSL=false
export UNIFI_DEFAULT_SITE="$SMARTHOME_UNIFI_SITE_ID"
export UNIFI_SITE_MANAGER_ENABLED=false
export UNIFI_PROFILE=network
export UNIFI_READ_ONLY=false
export UNIFI_DRY_RUN=false
export UNIFI_STDIO_ROLE=admin
if [[ "$SITE" == lehigh ]]; then
  export UNIFI_READ_ONLY=true UNIFI_DRY_RUN=true UNIFI_STDIO_ROLE=viewer
fi
export MCP_SERVER_TRANSPORT=stdio
export AGNOST_ENABLED=false
export SUPERMEMORY_ENABLED=false
export UNIFI_METRICS_ENABLED=false
export LOG_API_REQUESTS=false
export LOG_LEVEL=WARNING
unset DEBUG DATABASE_URL REDIS_URL REDIS_HOST UNIFI_LOCAL_CA_FILE
unset UNIFI_AUDIT_SIEM_TARGETS UNIFI_AUDIT_SIEM_WEBHOOK_SECRET UNIFI_AUDIT_SIEM_OTLP_HEADERS

# Do not load an unrelated project's .env when a desktop client chooses cwd.
export UV_CACHE_DIR="$repo_root/build/unifi-mcp/uv-cache"
export UV_TOOL_DIR="$repo_root/build/unifi-mcp/tools"
export UV_TOOL_BIN_DIR="$repo_root/build/unifi-mcp/bin"
export UV_PYTHON_DOWNLOADS=never
export UNIFI_AUDIT_LOG_ENABLED=true
export UNIFI_AUDIT_FAIL_CLOSED=true
export UNIFI_AUDIT_LOG_PATH="$SMARTHOME_UNIFI_AUDIT_PATH"
mkdir -p "$(dirname "$UNIFI_AUDIT_LOG_PATH")"
cd "$launcher_dir"
# v0.6.1 exists on GitHub, but is not published on PyPI. Use its exact commit.
unifi_source='git+https://github.com/enuno/unifi-mcp-server.git@12b4c6e964f920806e2604ab8554e98a4b92536f'
if [[ "${1:-}" == --check ]]; then
  exec /opt/homebrew/bin/uvx --python "$(cat "$repo_root/.python-version")" --from "$unifi_source" python "$launcher_dir/check.py"
fi
exec /opt/homebrew/bin/uvx --python "$(cat "$repo_root/.python-version")" --from "$unifi_source" python "$launcher_dir/server.py"
