#!/usr/bin/env bash

# All config-sync transports own Newark. Validate the destination, dedicated
# identity and DNS before exposing SSH arguments to any caller.
HA_SSH_REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
HA_SSH_CONTEXT="$(bash "${HA_SSH_REPO_ROOT}/tools/sites/run" ha-shell)" || return 1
eval "$HA_SSH_CONTEXT"
unset HA_SSH_CONTEXT
HA_SSH_ARGS=(-i "${HASS_SSH_IDENTITY}" -o IdentitiesOnly=yes -o IdentityAgent=none -o BatchMode=yes -p 22)
HA_SCP_ARGS=(-i "${HASS_SSH_IDENTITY}" -o IdentitiesOnly=yes -o IdentityAgent=none -o BatchMode=yes -P 22)
printf -v HA_RSYNC_SHELL 'ssh -i %q -o IdentitiesOnly=yes -o IdentityAgent=none -o BatchMode=yes -p 22' "${HASS_SSH_IDENTITY}"
