#!/usr/bin/env bash

# All config-sync transports own Newark. Validate the destination, dedicated
# identity, DNS and scoped host trust before exposing SSH arguments.
HA_SSH_REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
HA_SSH_CONTEXT="$(bash "${HA_SSH_REPO_ROOT}/tools/sites/run" ha-shell)" || return 1
eval "$HA_SSH_CONTEXT"
unset HA_SSH_CONTEXT
