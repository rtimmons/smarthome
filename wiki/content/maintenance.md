# Maintenance and recovery

[Deploy Home Assistant](#deploy-home-assistant-configuration) · [Recover household sign-in](#recover-household-sign-in) · [Check NAS backups](#check-nas-backups-and-restore-evidence) · [Choose a backup](#choose-the-recovery-scope)

## Work from the repository

Choose [Home Assistant by site](index.md#home-assistant-by-site) before changing configuration.

| Site | Repository scope |
| --- | --- |
| `SITE=newark` | `{{ha.newark.config_root}}` covers Newark configuration, including generated scenes. |
| `SITE=lehigh` | `{{ha.lehigh.config_root}}/packages/smarthome.yaml` is the cabin package. Pair devices in the cabin UI. |

Keep private inventories and recovery files outside the checkout.
Read-only site workflows default to Newark. Use `SITE=lehigh just site-info`
to inspect the cabin profile and `site-network` for local network observations.
Add-on deployment, HomeKit reconciliation and private infrastructure modules require Newark.
Generic HA reads use the selected site's verified endpoint.
Use [Lehigh device setup](../../docs/operations/lehigh-device-setup.md) for
cabin pairing, local control and device-level recovery.
See the [Lehigh lighting runbook](../../docs/operations/sites.md#lehigh-configuration-and-recovery)
for the paired indoor and kitchen controls, Tuya reconnect behavior and the
wall-switch startup test.

Use `just setup` for the pinned runtimes and `just dev` for local development. Validate the affected component with `just test <addon>` and use the documented deployment recipes. A backup of source does not replace backups of application state.
See the [runtime version guide](../../docs/setup/version-management.md) for the
workspace pins, per-app overrides and standalone images.

Clone `printer`, `usenet-infra`, and `identity-infra` inside each Smarthome
workspace. Check status in every affected Git repository and record each commit ID
for coordinated changes. Follow the [contributor guide](../../AGENTS.md#paired-printer-repository-and-private-infrastructure-modules).
Single-force checkout cleaning preserves the nested repositories.

Use `just usenet <recipe>` for media and NAS operations and `just identity <action>`
for household identity. Use `just module <name> --list` to see a module's recipes.
See [operations](../../usenet-infra/docs/operations.md) for recovery commands and
private state handling.

Before changing a system, read its current runbook, inspect health, preserve unrelated local edits, and retain rollback information. Scene operations, printing, media requests, and speaker writes can affect the household; do not use them as generic smoke tests.

The established [Plex server on Home Assistant](../../docs/operations/plex-secondary.md)
serves the two `(hass) (Remote)` libraries alongside the NAS. Its
[initial measurements](../../docs/operations/plex-ha-trial.md) are retained as
historical evidence. `just plex-ha-probe <phase> <output.json> [seconds]` measures
Core API and script scheduler response without changing lights. Expensive duplicate
analysis is disabled. GPU and CPU caps are each one, not a verified one-session
total. The probe observes performance and does not enforce workload stop thresholds.
The runbook records a possible later NAS-library retirement, including enabling
HA analysis, migrating Jellyfin/Moonfin and updating service DNS/proxy destinations.

Standard local add-on deployment detects the actual source mount in the SSH environment: `/local_apps` on current Home Assistant, or a mounted `/addons` on older versions. It refuses to stop or replace an add-on if neither mount is present. An ordinary leftover `/addons` directory is not a valid destination: uploading there can produce an apparently successful rebuild of old source. Verify served assets or behavior after deployment, in addition to service readiness.

Parallel deployments serialize Supervisor store reloads with a shared lock.
Workers allow up to five minutes to acquire it: reloads refresh all repositories
and can take tens of seconds. The former ten-second wait caused October 26
deployments to fail after stopping otherwise healthy apps. A timeout now names
the lock in the deployment error. Do not remove a lock while its reload is still
running; inspect the failed phase and restore affected stopped apps before retrying.

New local add-ons are registered with `ha store reload`. On the current CLI,
`ha apps reload` only lists installed apps and does not discover new source.
The [HTTP proxy](network.md#named-web-services) binds an explicit LAN address
using host networking, so its acceptance checks target that address rather
than the Supervisor's internal bridge address.

Home Assistant configuration checks and deployments preserve remote-only backups, hidden recovery directories, and installed template blueprints during synchronization. These files may not exist in the checkout and must not be deleted just because they are absent locally.

The configuration deployment also includes the root `light_profiles.csv`, which supplies the household's zero-second default light transition. It is an explicit deployment include; unrelated CSV files are not deployed.

Room organization has separate, explicit maintenance commands: `just rooms-generate` and `just rooms-check` manage the shared dashboard/Sonos definitions; `just rooms-audit` inspects Home Assistant areas; `just rooms-apply` aligns known names while preserving stable IDs and voice aliases. Optional legacy-area cleanup only removes audited empty, unreferenced areas and saves private recovery metadata first. Follow the [dashboard guide](dashboard.md) for scope and deployment.

`just homekit-audit` checks the reviewed Apple Home export catalog. `just
homekit-apply` updates the existing paired bridge in place, verifies its identity
and retained accessory IDs, and publishes the reviewed wiki after success. Apple
Home's cached names, rooms, lamp categories and native scenes need separate
Home-app verification. Follow the [HomeKit runbook](../../docs/operations/homekit.md);
never reset or re-pair the bridge to clean up names.

Open Home Assistant database containment, full recovery, deployment rollback, hardware and device-security checks are tracked in the [hardening checklist](../../docs/plan-hardening.md). Verified scoped backups and radio recovery do not establish a full-machine restore.

## Deploy Home Assistant configuration

Use the [site command table](../../docs/operations/sites.md#home-assistant-and-deployment)
to choose a workflow. Previews retain the Newark default. Apply always requires
an explicit site, with approval for the selected change.

### Newark

Run `just -f new-hass-configs/Justfile check` to regenerate the local candidate
and compare it with live `/config` by rsync dry run. The checker reads the
installed Core version and copies required live inputs **from** Newark into
private local staging. Podman or Docker checks the staged candidate with
matching Core, a read-only config mount and networking disabled. Any write
to active Newark configuration during this preview is a defect, even if it
is later undone. `just deploy-dry-run` previews the add-on plan.

![Newark preview reads and checks a local copy. Apply stages the validated archive, saves managed files and checks Core before and after restart. Failure after a write restores the prior files or retains recovery and blocks retry.](wiki-diagram:ha-newark-activation)

After review, `SITE=newark just deploy` runs the add-on and config
prechecks. The config phase is skipped if there are no changes. For config only, use
`SITE=newark just -f new-hass-configs/Justfile deploy`.
Each activation freezes and validates its own candidate, then uploads that
exact archive to private staging. Under the lock, the host checks the healthy
baseline, archive SHA-256 and installed Core version before saving the managed
files and writing to active `/config`. The recovery copy covers the synced files.
Keep the separate protected native backup for broader recovery.

After a minimal checkout recovery, Newark may already be receiving NAS backup
alerts. If the local choice is missing, Core checks a private copy of the
installed receiver. Deployment leaves that file in place and stops if it
changes during activation. [Recover the setting or explicitly disable it](../../docs/setup/disposable-checkout.md#reconnect-a-prepared-checkout)
before changing the receiver.

A partial sync or failed Supervisor check restores the managed files without
restarting Core. If restart was attempted, rollback checks the restored files
with Supervisor, restarts Core and waits for health. The activation still
reports failure. A failed rollback or managed-file drift after sync retains the
recovery copy and blocks a new activation.
[Newark activation and recovery](../../docs/operations/sites.md#newark-configuration-activation-and-recovery).

### Lehigh

From the trusted cabin LAN, run `SITE=lehigh just deploy-dry-run-verbose`.
It reads the live package and bootstrap and shows the proposed named include
and candidate digest. Check that the include preserves other configuration.
Conflicting or ambiguous includes stop the workflow for review.

![Lehigh reads the package and include, validates a changed candidate against a protected backup, and requires its approved digest for apply. Failure restores the managed files or retains them for intervention if recovery conflicts.](wiki-diagram:ha-lehigh-activation)

For a changed candidate, supply the protected HA-only partial archive to
`SITE=lehigh just lehigh-deploy-validate` via `LEHIGH_DEPLOY_BACKUP`.
Validation checks the off-host archive against the host checksum, authenticates
an isolated restore with the matching password envelope and checks the
candidate with matching Core. It writes a private receipt for those inputs.
Set `LEHIGH_DEPLOY_APPROVAL` to the separately approved preview digest when
running `SITE=lehigh just deploy`.

Apply rechecks the receipt and backup, then checks the Core version, managed
paths, dependencies and baseline health under the host lock. It stages the
candidate and saves the old package and bootstrap before writing. Supervisor
checks the live files before restart. The transaction then checks Core health
and the installed files. During rollback, changes made outside the transaction
are preserved. A retained recovery directory blocks another apply. Identical
files skip the backup, activation and restart.
[Lehigh package deployment and rollback](../../docs/operations/sites.md#deploy-the-lehigh-package).

### First checks when deployment stops

| Symptom | First check |
| --- | --- |
| Preview, validation or transfer fails | Inspect the failed phase. In Newark, check the pinned SSH path, local container runtime, includes and secret references. A partial input download skips the checker. A failed archive upload stops before active writes and reports its private staging path. Follow [Newark activation](../../docs/operations/sites.md#newark-configuration-activation-and-recovery). In Lehigh, check the archive and matching password envelope, then follow [protected backup validation](../../docs/operations/sites.md#deploy-the-lehigh-package). |
| Candidate, dependency or Core version changed | Check the upload digest and installed Core version in [Newark](../../docs/operations/sites.md#newark-configuration-activation-and-recovery). In [Lehigh](../../docs/operations/sites.md#deploy-the-lehigh-package), preview again and check the backup, receipt and managed include. Validate fresh inputs before the next approved apply. |
| Newark restart or post-restart health fails | Check the rollback result first, then verify Supervisor stats, the Core API boundary and the restored behavior. [Newark recovery procedure](../../docs/operations/sites.md#newark-configuration-activation-and-recovery). |
| Lehigh restart or post-restart health fails | [Check the Lehigh rollback outcome](../../docs/operations/sites.md#check-lehigh-rollback-after-a-failed-deployment). Start with the failed apply's output to see whether the files were restored or the recovery directory needs intervention. |
| Rollback conflicts or fails | Preserve the reported recovery directory. Compare its saved managed files with active configuration on the verified site and resolve the drift before retrying. See [Newark recovery](../../docs/operations/sites.md#newark-configuration-activation-and-recovery) or [Lehigh rollback](../../docs/operations/sites.md#check-lehigh-rollback-after-a-failed-deployment). |
| Wiki publication fails | Check whether services changed and inspect the saved URL and error from the same terminal. If services succeeded, use the pending receipts for a [wiki-only retry](../../docs/operations/wiki.md#publish). |

The offline `test-config-preview.py` fixtures enforce the read-only preview
and check partial-transfer cleanup. `test_newark_activation.py` checks the
archive and version gates, writes, health and rollback. `test_entrypoints.py`
and `test_lehigh_deploy.py` cover the Lehigh command, receipt and target
transaction. [Site validation and offline checks](../../docs/operations/sites.md#offline-verification).

## Disposable workstation checkout

Durable controller credentials, recovery evidence and local database state live
outside the repository. `just --no-dotenv checkout-bootstrap` prepares a fresh
checkout from its workstation recovery key once the private release is registered.
It also reconnects an already provisioned checkout to its external state after a
clean. Review the [workstation recovery guide](../../docs/setup/disposable-checkout.md)
for the isolated cleanup rehearsal, key custody, and site-qualified deployment
previews. Preserve both recovery masters and their ciphertext.

Run `just beads-init` on first use or after cleaning or restoring a checkout.
The Beads tracker stays in the private workstation tree and is covered by new
encrypted snapshots. Keep Beads idle while capturing a snapshot.

### Codex approvals for Beads

On a prepared workstation, `./update.sh --check` compares the saved Codex
defaults with the expected reviewer, approval policy and sandbox. In a local
chat, `./update.sh --session current` checks the active settings. Select
**Approve for me** before delegating so workers inherit automatic review.
The [contributor guide](../../AGENTS.md#beads-workflow) covers role selection.

To make automatic review the default across projects, the operator can run
`./update.sh`. It backs up the existing Codex configuration beside the original,
changes only the top-level reviewer and prints the private diagnostic file path.
Keep the backup private. To undo just this change, restore the previous
`approvals_reviewer` value from the backup. Restart the app and use a fresh
chat to verify inheritance. Live changes still require their usual approvals.

## Recover household sign-in

Start with the [sign-in lookup](network.md#which-sign-in-should-i-use).
If SMB and browser sign-in both fail, keep an existing local administrator
session open and follow the [directory outage checks](../../docs/operations/household-identity.md#if-directory-backed-sign-in-fails).

A restored checkout alone cannot recover the directory, MFA enrollments
or certificate keys. Follow the [isolated restore procedure](../../docs/operations/household-identity.md#restore-the-identity-apps-in-isolation)
for the protected identity apps and SSL folder. The [December 11 recovery check](../../docs/operations/household-identity.md#december-11-2026-recovery-check)
used a manual off-host copy. Recurring off-host delivery and expiry alerts
still need verification.

## Check NAS backups and restore evidence

### QTS and NAS settings archives

The weekly native QTS export supplies the daily encrypted NAS settings job.
That job captures QNAP Usenet settings, Plex settings and native QTS/HBS
settings. It also refreshes the mirror of encrypted cloud archives. A stale
native export can interrupt both the off-host settings copies and mirror refresh.
[Scheduled settings archives](../../usenet-infra/docs/scheduled-backups.md#repository-owned-encrypted-settings-archives).

![The weekly QTS export feeds two paths. The eight-day source check points to the active scheduler when stale. Daily capture uses the source, verifies off-host ciphertext and supplies an archive for independent restore verification.](wiki-diagram:nas-settings-backup)

| Check | Cadence and threshold |
| --- | --- |
| Native QTS export | Wednesdays at **03:04 NAS local time**. The source health check marks the newest export stale at **8 days**, one day after the weekly interval. |
| NAS archive | The container tries at **minute 07 each hour (UTC)** and skips capture if a success is under **23 hours** old. The daily watchdog fails on a failed run or a last success at least **36 hours** old. If off-host verification is required, all three readbacks must pass. |
| Capture eligibility | The newest native export must be a regular file, nonempty, no larger than **64 MiB** and **less than 14 days old**. An export can still qualify for capture after it has become stale in the source check. |
| Newark health report | At **minutes 17 and 47 (UTC)**, the opt-in Home Assistant receiver receives the archive and QTS statuses from the NAS reporter. Check the last report time as well as the panel. [Health notifications](../../usenet-infra/docs/operations.md#newark-nas-backup-health-notifications). |

An archive captured yesterday can contain the newest native export even
when that export is nine days old. The archive watchdog can pass while the
source check is stale. Run both read-only checks in the backup container.

```sh
python3 /opt/usenet/scripts/scheduled-backup.py nas --check --check-qts-source
```

Check the export timestamp and compare the exact `backup_conf.sh` job in
the saved `/etc/config/crontab` with the active
`/tmp/cron/crontabs/admin`. The QTS Backup/Restore Settings page has a separate
export schedule. [Native export diagnosis](../../usenet-infra/docs/scheduled-backups.md#november-13-native-qts-export-repair).

On November 13, 2026, the entry was still saved but had disappeared from the
running scheduler. The old source exceeded the capture cutoff and stopped
off-host replication and cloud-mirror refresh. Restoring the entry and
temporarily triggering the exporter produced a new native file. The archive
worker verified all three off-host copies. A separate download and decryption
matched the export byte-for-byte and passed integrity checks on both HBS
configuration databases. This was a triggered export and a scoped settings
restore. [November 13 repair and independent receipt](../../usenet-infra/docs/scheduled-backups.md#november-13-native-qts-export-repair).

The December 9 read-only follow-up observed unattended exports on November
18 and 25 and December 2 and 9. The December 9 scheduled capture verified
readback for all three scopes, and the follow-up independently matched their
off-host receipts. On December 11 the opted-in Newark receiver
recorded its first scheduled report. Failure, stale and recovery notifications
were exercised separately by simulation.
[Newark reporter and receiver](../../usenet-infra/docs/operations.md#newark-nas-backup-health-notifications).

After resolving freshness, verify the matching off-host receipts, then use an
independent download and a new private location to test decryption, payload
hashes and database integrity. Readback verifies stored ciphertext. A scoped
restore establishes recovery of the checked settings. Replacement-NAS boot
and restoration of HBS credentials on another NAS require separate evidence.
[Isolated settings verification and restore](../../usenet-infra/docs/recovery.md#verify-before-restoring).
[Recovery contracts](../../docs/plan-nas-data-protection.md#recovery-contracts).

### HBS data backups and integrity checks

Production `B2 QuDedup 20261027` runs daily at **02:00 Eastern** with a
**10 MiB/s** upload cap and retains the latest 30 HBS versions. It protects
selected data, including the current laptop's `SpaceBlackTimeMachine` share
and the settings archives. The November 12 and 13 scheduled runs completed
with zero skipped files.
[Production schedule](../../usenet-infra/docs/scheduled-backups.md#november-11-daily-schedule-cutover) ·
[November 12 and 13 results](../../usenet-infra/docs/scheduled-backups.md#november-13-retirement-verification).

![HBS records each versioned backup result. Read the separate integrity job results and prove recovery by restoring a selected version and comparing the recovered data.](wiki-diagram:hbs-backup-evidence)

#### November 19 integrity schedule repair

The retired HBS job's remaining integrity schedules tried to check a B2
destination deleted on November 13. That caused the November 16
missing-destination error. On November 19, the old schedules were removed and
production received **Monday 16:00 Quick Checks** and **first-of-month 17:00
Content Checks**, Eastern. The saved schedules were verified. A manually
triggered production Quick Check completed with **Good** at 17:22 Eastern.
Check the HBS job name and destination on a missing-destination error. Use
HBS history to verify an actual scheduled integrity run.
[Retirement and production restore](../../usenet-infra/docs/scheduled-backups.md#november-13-retirement-verification).

#### Restore checks

Separate restore evidence includes the November 10 private-library data and
metadata comparison and the November 13 production settings-file comparison.
The October 25 B2 settings sample matched all seven files byte-for-byte, and
QNAP notification email delivery was independently verified.
Time Machine recovery is still deferred. To qualify it, restore a selected
version into a restricted empty location, mount the bundle read-only and
compare a known recovered file with independent evidence.
[November 10 data restore](../../usenet-infra/docs/scheduled-backups.md#november-11-daily-schedule-cutover) ·
[November 13 settings restore and Time Machine procedure](../../usenet-infra/docs/scheduled-backups.md#november-13-retirement-verification) ·
[October 25 sample and email](../../usenet-infra/docs/scheduled-backups.md#october-25-email-delivery-and-b2-sample-restore).

## Keep explanations with changes

Update the corresponding guide or runbook when behavior changes. The component catalog connects source files to their explanations. `just wiki-check` rejects unreviewed source fingerprints. After reviewing, record a specific explanation with `just wiki-review <component> '<reason>'`; a no-documentation-impact decision must explain why.

Generated service, device, effective scene, control and DNS tables update directly from repository configuration. The [coverage report](wiki-reference:coverage) records guide ownership, watched sources and review reasons. Narrative review dates remain separate from build dates. Direct UI changes still need an intentional update to the repository’s runbook.

## Publish and recover this guide

`just wiki-preview` builds and serves a local preview. `just wiki-deploy`
publishes documentation-only changes.

Supported wrapped deployments, including root Newark deployment, build the
candidate wiki and read the live receipts before changing services. The outer
wrapper publishes once after its deployment command succeeds. Dry runs skip
publication. The Lehigh package driver takes a separate path outside the
wrapper.

![The wrapper checks the candidate and published receipts before service changes. A successful service command permits publication. If publishing fails, the previous release stays available and successful service receipts are retained for retry.](wiki-diagram:wiki-publication)

The wrapper saves combined output under `build/wiki/logs/`. If a service
command fails, publication stops. If services succeed but publishing fails,
the command reports that distinction, keeps the last published release
available and retains `build/wiki/pending-receipts.json`. Retry with
`just wiki-deploy` after checking the logged error.
The offline `test_wiki.py` transaction and runtime rollback tests cover these paths.
[Publication and rollback](../../docs/operations/wiki.md#publish).

Static wiki publication uploads a checked release and atomically switches its
`current` symlink. Caddy keeps running for content updates and content rollbacks;
only the initial layout upgrade or a runtime/identity change needs recreation.

Use `just wiki-rollback` to restore the retained previous release. Inspect deployment receipts for scope and revision; these record successful deployment commands, not continuous health monitoring.

The reporting deployment installs read-only checks and Home Assistant notifications.
The separately enabled `just usenet configure-seerr-recovery-execute` deployment
installs bounded backlog acquisition for missing TV episodes in approved open
requests. Native RSS handles new releases every 15 minutes; backlog recovery
waits six hours before becoming eligible and runs every 15 minutes.
Sonarr retains import and cleanup ownership; ambiguous imports remain manual
review. Preserve the private retry journal when restoring configuration. See
the [media recovery runbook](../../usenet-infra/docs/native-media.md#seerr-recovery-reporting)
for limits, status and disabling acquisition.

`just usenet configure-seerr-sync` repairs only the Plex destination route and read-only sync checks. It preserves the default route and does not restart media services.

The [Sonoff recovery guide](../../docs/operations/sonoff-zigbee-thread.md) covers the preserved Zigbee network and the disabled Thread/Matter services. Its separate SOPS supplement stores the saved Thread credentials and encrypted-backup passwords; decryption with the existing recovery key was verified on October 16. Keep the actual Home Assistant and app backups as well. Enabling Thread later uses Home Assistant's retained credentials and does not require decrypting the supplement.

`just usenet configure-seerr-safety` stages a private Recyclarr preview; adding
`true` applies only the reviewed settings and request-monitoring scope. The daily
Recyclarr timer maintains settings independently of the bounded recovery worker. The
separate `just usenet cleanuparr-replay` lab has no production credentials or
media mounts and is removed after testing. See the [settings rollout runbook](../../usenet-infra/docs/native-media.md#settings-ownership-and-offline-recovery-qualification).

## Choose the recovery scope

The NAS also hosts [Forgejo](../../git-host/README.md) for private Git repositories,
issues and pull requests. Open `https://git.home.rytim.com/` on the LAN and run
`just git-host status` for health. It uses one resource-limited container with
SQLite; registration and CI runners are disabled. Deployment resolves the dedicated
`svc-forgejo` account and refuses mismatched state ownership. The runtime has no
backup/archive grant. Capture uses a separate, short-lived privileged helper with
no network, read-only source and only the Forgejo archive directory writable;
this interim exception remains distinct from the future dedicated backup account.
Resolve the service UID/GID on the recovery host before starting restored state.
Its complete application state lives under the named `/share/forgejo` share,
separate from media services; encrypted archives remain at their existing backup
location. Its encrypted backup workflow captures the stopped
service and verifies off-host readback in the existing confined Storage Box backup
account. Run `just git-host backup-status` to check freshness, and follow the
runbook's dated acceptance evidence and restore procedure before upgrading.

The [October 27 backup diagnosis](../../usenet-infra/docs/backup-repair-2026-10-27.md)
repaired cloud capture and restored Forgejo's schedule after an approved capture
stop. Both fresh off-host archives independently verified. Follow the runbook's
scope and rollback; the HBS seed and production storage gates remain separate.

| What was lost | Recovery guide | What it can recover |
| --- | --- | --- |
| An add-on’s saved state | [Add-on backups](../../docs/operations/addon-state-backups.md) | The selected application state; verify the archive scope |
| Cloud services or NAS settings | [Media recovery](../../usenet-infra/docs/recovery.md) | Configuration and databases; media and replacement NAS boot are excluded |
| Filex settings or operator access | [Filex recovery](../../usenet-infra/docs/filex-recovery.md) | Portal state and separately escrowed operator material; staging payloads are excluded |
| This checkout or its private local files | [Checkout recovery](../../usenet-infra/docs/checkout-recovery.md) | The dated preserved files and Git history; check freshness before relying on it |
| Recovery credentials | [Secrets and state recovery](../../usenet-infra/docs/secrets-recovery.md) | Existing escrowed identities; retain the original recovery key and bound inventory |

Restore into a new private directory for verification before touching surviving state. A fresh wiki build does not refresh a backup or prove a full Home Assistant restore.
