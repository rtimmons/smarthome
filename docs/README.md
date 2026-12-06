# Documentation

Start with [contributor rules](../AGENTS.md) and [development setup](setup/dev-setup.md).

The [Smarthome field guide](https://wiki.home.rytim.com/) contains household
instructions, generated configuration references and a generated runbook directory.
[Wiki operations](operations/wiki.md) explains authoring and publication;
[DNS operations](operations/home-dns.md) documents recovery entrances.

Use the [multi-site runbook](operations/sites.md) for `SITE=newark` (default)
and `SITE=lehigh`, separate credentials/state and cabin commissioning gates.

- [Setup](setup/README.md) — Bootstrap, disposable checkouts, Home Assistant installation and runtime pins
- [Development](development/README.md) — Local services and configuration sync
- [Add-on development](addon-development/README.md) — Hooks, containers and ingress
- [NAS storage migration](plan-nas-storage-and-access.md) — Current checkpoints, backup/recovery verification, acceptance and rollback
- [Operations](operations/README.md) — Runbooks, accepted limits and current plans
- [Sonos](sonos/README.md) — Architecture and routing
- [Upstream references](../reference-repos/AGENTS.md) — Home Assistant and Just manuals, examples and submodule maintenance

Use `just --list` for available commands and `just addons` for discovered add-ons.
