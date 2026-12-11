# Newark and Lehigh capabilities

Use the [site registry](../../sites/registry.json) and [multi-site runbook](sites.md)
to select a target. The Mac's LAN determines what it can reach. The selected
site determines which Home Assistant or UniFi the command addresses. Follow
the owning runbook for permissions, change approval and recovery.

## Shared workflows

| Operation | Site selection and managed scope | First check |
| --- | --- | --- |
| `site-info` and `site-network` | Both use the registry, with Newark as the default. `site-info` reads local profile data. `site-network` compares the selected profile with local interface, route and DNS observations. | Use the [site profile](sites.md) to confirm the expected target and dedicated identity. |
| `site-acceptance <source> <stage>` | The explicit source is the Mac's client LAN. The probe checks that LAN's gateway and source route before testing DNS and service access. The stage selects controls, baseline or shared paths. | Use the [client LAN verification](sites.md#access-paths) for the inputs and evidence limits. |
| `network-addresses <site> …` | The positional site selects a local address plan. Lookups and comparison against saved observations are offline. | Read the [address inventory workflow](unifi-network-setup.md#offline-address-and-gateway-recovery) and confirm the observation date and coverage before drawing a conclusion about reservations. |
| `checkout-prepare` | This controller setup checks all three private workspaces and recreates links to the existing external state. Newark deploy invokes it. Lehigh package deployment uses its own external inputs directly. | Use the [checkout preparation procedure](../setup/disposable-checkout.md#reconnect-a-prepared-checkout) if the manifest or compatibility links are missing. |
| `ha-state`, `ha-inventory`, `ha-call` | Both sites use the selected HA profile. Hostname, port, exact DNS answer and credential belong to that site. Inventory receipts go into the selected site's private directory. A service call acts on that site's entity and requires approval for the action. | Check the [HA API setup](sites.md#home-assistant-and-deployment), including the dedicated key and the Lehigh refusal of an ambient Newark token. |
| `ha-ssh-key-create` and native HA recovery | Key creation selects the commissioned HA profile and writes to external controller state. Only the operator enrolls the public key. Each site's Core, UI integrations, registries, HomeKit pairings and protected native backups belong to that installation. | Use the [site-scoped recovery inputs](sites.md#credentials-private-state-and-backups) and [credential restore procedure](household-identity.md#home-assistant-credential-recovery). |
| UniFi MCP and console | Each MCP registration requires explicit `SITE`, selects its own controller and key, and has a separate audit path. Lehigh exposes read-only tools. Newark writes require separate approval of the exact controller and change. The console title identifies the physical site. | Follow the [launcher runbook](../../network-infra/unifi-mcp/README.md) and [write policy](../../network-infra/unifi-mcp/POLICY.md). The controller-local ID `default` exists at both sites. |

## Site-specific Home Assistant work

| Capability | Owner and strategy | First check |
| --- | --- | --- |
| Config preparation, preview, validation and apply | Newark's root deploy prepares its checkout and uses Talos and the guarded managed-config transaction. Lehigh previews and validates its named package and include, then applies the approved package digest. Live config deployment requires explicit `SITE` for either strategy. | Follow the [site command table](sites.md#home-assistant-and-deployment) for the exact entry point. |
| Legacy config fetch and reconciliation | `fetch-config`, `detect-changes` and `reconcile` operate on Newark's generated and UI configuration boundary. The Lehigh preview reads its package and bootstrap from the cabin and keeps its HA-owned state on the cabin. | Use the [site command table](sites.md#home-assistant-and-deployment) and [Lehigh configuration ownership](sites.md#lehigh-configuration-and-recovery). |
| Add-on deployment and state backups | Talos manages the Newark add-on stack. `SITE=newark just deploy <addon>` targets that stack. `addon-state-backup` covers the repository's Newark add-ons and the documented share scope. Use native HA recovery procedures for other scopes. | Compare the requested backup or deploy scope with the [add-on state contract](addon-state-backups.md). |
| Areas, rooms, HomeKit and radio maintenance | Live `rooms-*` reconciliation, `areas-*`, `homekit-*` and `zwave-*` operate on Newark's reviewed catalog, bridge and radio. `rooms-generate` and `rooms-check` operate on local model files. Lehigh owns its paired devices and native HomeKit setup with its package. | Use [Newark HomeKit](homekit.md), [Newark Z-Wave](zwave-scene-ops.md) or [Lehigh device setup](lehigh-device-setup.md). |
| HA-backed diagnostics and alerts | `plex-ha-probe`, `plex-secondary` and `usenet-notification-install` have Newark root guards. Their helpers target Newark's Core or media receiver. The optional NAS backup health receiver also belongs to the Newark configuration. | Confirm the target in the [Plex operations guide](plex-secondary.md) or [NAS health notification runbook](../../usenet-infra/docs/operations.md#newark-nas-backup-health-notifications). |

## Hosted services and client access

| Capability | Management path | Lehigh access and first check |
| --- | --- | --- |
| Household private DNS | Root `dns` and `dns-*` network operations use `nas-run`; the DNS helper separately enforces Newark. Shared private zone records and scanner state belong to the Newark HA/NAS AdGuard pair. Each gateway owns its forwarding rules. | Check the cabin gateway's forwarding path, then the Newark owner answer. Cabin-owned names follow the routes in the [DNS runbook](home-dns.md#cabin-lehigh-access). Changes to each UniFi gateway require approval for that controller. |
| Newark proxy, AD, SMB and browser sign-in | Caddy and the HA identity add-ons use Newark add-on deployment. `just identity` selects the private Identity module and the NAS environment; HA staging requires explicit Newark for writes and uses the dedicated Newark identity. | Use shared HTTPS entrances or the documented native endpoint where the route and account permit it. The cabin keeps local HA sign-in. Check [proxy scope](service-hostnames.md#shared-proxy-access) and [native client credentials](household-identity.md#native-clients-and-service-credentials). |
| Usenet, Filex, NAS and cloud backups | Root `just usenet` and its catalog, native and recovery aliases go through the Newark-only private-module dispatcher. The module selects its NAS, cloud or storage target from its own private inputs. Backup, archive-age and restore scope belong to that job's runbook. | The browser route and the operator command have separate dependencies. Check the [module operations](../../usenet-infra/docs/operations.md), [Filex scope](../../usenet-infra/docs/filex.md#deployment-and-scope) and [backup limits](../../usenet-infra/docs/scheduled-backups.md). |
| Forgejo and the static wiki | `git-host` manages Forgejo on the Newark NAS through `nas-run`. `wiki-deploy` and `wiki-rollback` are Newark-only. The wiki can also publish following a successful supported service deployment. | Forgejo HTTPS, Git SSH and the wiki use separate listeners or routes. Check [Forgejo access and backups](../../git-host/README.md) and [wiki publication and rollback](wiki.md#publish). |
| Printer, dashboard and utilities | Root printer commands use the Newark module guard and the module's configured printer endpoint. The dashboard, TinyURL and printer HA add-ons are managed on Newark. | Legacy HTTP dashboard, printer and short-link proxy routes are Newark-only. For shared dashboard access use the documented protected HTTPS or authenticated HA ingress. See [proxy scope](service-hostnames.md#shared-proxy-access). |
| Finder mounts | `mount-usenet-nas` and `mount-storage-box` open explicitly configured SMB URLs from the Mac. The same arguments select the same server regardless of `SITE`. | Verify the destination and the intended share/account for the client workflow. Use the [NAS access policy](../plan-nas-access-model.md) and [identity runbook](household-identity.md#native-clients-and-service-credentials). |

## Caller differences to resolve

- `SITE=lehigh just git-host deploy` enters the wiki deployment wrapper before
  the nested `nas-run` refusal. The wrapper can reach its read-only wiki
  preflight before the guard. Other `git-host` actions go straight through
  `nas-run`. Use the Newark target for approved Forgejo work. The guard should
  move before the deployment wrapper. [Root recipes](../../Justfile) ·
  [Wiki wrapper](../../wiki/tool.py).
- The private Printer agent guide and both Identity entry guides still show
  bare HA deploy commands. The current root command requires an explicit site.
  Use `SITE=newark just deploy printer` or
  `SITE=newark just deploy directory` for the corresponding approved change.
  Update the examples in their owning modules.
  [Printer instructions](../../printer/AGENTS.md) ·
  [Identity instructions](../../identity-infra/AGENTS.md) ·
  [Identity README](../../identity-infra/README.md).
- Enter hosted operations through the root wrappers. The shared module guard
  lives in the workspace dispatcher. A Justfile invoked directly inside a
  private checkout can follow its module's fixed host inventory without
  entering that guard. The module's own transport checks still apply.
  [Workspace module dispatcher](../../tools/workspace/modules.sh).

The [dated site validation](sites-validation.md) owns evidence of actual
client access and recovery. A Lehigh recovery copy or replica of a
Newark-hosted service needs a separate owner decision about that dependency.

## Offline coverage

`just sites-test` exercises site selection and command refusal with inert
transports. The [UniFi fixtures](../../network-infra/unifi-mcp/test_launcher.py)
cover registered controllers and credential separation. The [DNS fixtures](../../network-infra/dns/test_dns.py)
cover resolver ownership and rollback. The [identity transport fixture](../../identity-infra/test_ha_ssh.py)
exercises the dedicated Newark key and site guard. The wrapper and mount checks use temporary sentinels in place of service and
application calls.
