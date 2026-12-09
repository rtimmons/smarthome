# Home Assistant Setup Guide

Initialize the [upstream reference repositories](../../reference-repos/AGENTS.md)
from the workspace root with `git submodule update --init --recursive reference-repos`.

## Install Home Assistant OS

1. Follow the upstream guide for the target hardware. Use the
   [Raspberry Pi guide](../../reference-repos/home-assistant.io/source/installation/raspberrypi.markdown)
   or the [generic x86-64 guide](../../reference-repos/home-assistant.io/source/installation/generic-x86-64.markdown)
   for compatible PCs. These cover image selection, flashing and first boot.
2. For boot and host access problems, see the
   [installation troubleshooting guide](../../reference-repos/home-assistant.io/source/installation/troubleshooting.markdown).
3. For host internals, see the [OS documentation](../../reference-repos/operating-system/Documentation/README.md)
   and the [Supervisor overview](../../reference-repos/developers.home-assistant/docs/supervisor.md).

## Select the site

From the repository root, print each profile's registered target, configuration
directory and dedicated SSH identity. These commands read local configuration.

```sh
SITE=newark just --no-dotenv site-info
SITE=lehigh just --no-dotenv site-info
```

Prepare the [external controller state](disposable-checkout.md) and verify the
selected endpoint according to the
[site runbook](../operations/sites.md#credentials-private-state-and-backups).
Lehigh access depends on verifying the Lenovo identity, booted OS and endpoint.
If the selected site's keypair is missing, run `just ha-ssh-key-create` from
the root with that `SITE`. The owner runs `just ha-ssh-key-copy` with the same
`SITE` to install the public key.

- **Newark** uses `new-hass-configs/`. From the root, run
  `SITE=newark just fetch-config` to fetch live configuration for reconciliation
  and `SITE=newark just deploy` to deploy approved changes.
- **Lehigh** uses the [cabin package workflow](../operations/sites.md#lehigh-configuration-and-recovery)
  and sources its package from
  [smarthome.yaml](../../sites/lehigh/home-assistant/packages/smarthome.yaml).
  From the root, `SITE=lehigh just deploy-dry-run` compares the package candidate
  with the cabin host. Use `SITE=lehigh just deploy` for the reviewed rollout.
  The first deployment adds the named include to the cabin's bootstrap. The
  cabin owns its UI automations.
