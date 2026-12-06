#!/usr/bin/env bash
set -euo pipefail
repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
source "$repo_root/talos/scripts/python_use.sh"
# The real entrypoints run only in a miniature checkout with inert transports.
"$TALOS_PYTHON_BIN" -B "$repo_root/tools/sites/test_entrypoints.py" ShellTransportTests -v
