# Add-on state backups

Talos creates a native Home Assistant Supervisor partial backup containing every add-on discovered from the repository plus the complete `/share` folder. The selected add-ons must be installed on Newark and include the disabled Node Sonos add-on. The archive preserves their configuration and private `/data` state, including MongoDB and the retained Node Sonos data. For Home Assistant Core, separately installed apps such as primary AdGuard, or `/ssl`, select the appropriate components in a separate native backup. See the [DNS recovery scope](home-dns.md#backup-and-recovery) and [identity backup workflow](household-identity.md#recovery-and-operations).

## Create a backup

Talos checks that MongoDB uses `startup: system` and `backup: cold` before creating an archive. MongoDB, Printer and TinyURL must be running, and Printer and TinyURL must pass database-backed health checks.

Run:

```bash
just addon-state-backup
```

The recipe builds Talos and invokes the equivalent command using the repository's `HA_HOST`, `HA_PORT`, and `HA_USER` conventions:

```bash
talos backup addon-state
```

Use `--output-root PATH` on the Talos command, or pass the same option to the recipe, to override the local output root.

## Operational behavior

Check free space on both Home Assistant's `/backup` volume and the local destination. Talos requires at least 2 GiB free remotely. Use the size of your latest comparable archive and subsequent state growth to plan capacity. Talos keeps completed exports on both systems.

MongoDB and the four household identity apps use Supervisor cold backups. Expect a brief interruption while Supervisor stops running cold-backup apps, copies their data and starts them again. Talos runs the following checks for add-ons that were running before the backup and waits for the checks to pass after Supervisor returns.

- Printer's `/health/mongo` must report configured and healthy, and TinyURL's `/api/urls` must return successfully. MongoDB itself has a TCP listener check.
- Grid Dashboard, Sonos API and Snapshot Service have separate HTTP checks. The proxy must return HTTP 403 to the internal SSH add-on, which verifies the intended access boundary.
- Authelia, home-acme and directory-route are checked for Supervisor's `started` state. Directory is checked on its internal maintenance SSH port. Use the [identity checks and encrypted recovery workflow](household-identity.md#recovery-and-operations) to verify LDAPS, browser sign-in, certificate renewal and SYSVOL recovery.

These are point-in-time backup checks. Use Supervisor's installed app info to confirm the effective startup stage, boot mode and watchdog setting. Deployment readiness uses its own probes, and restore verification requires a separate rehearsal.

The backup is intentionally unencrypted. It may contain sensitive add-on data and everything under `/share`. Talos sets the local directory to mode `0700`, all local files to `0600`, and the remote archive to `0600`. Protect both machines and their storage accordingly.

This artifact is a focused operational export, not a complete backup strategy. Home Assistant's current guidance recommends encrypted backups with multiple locations, and its 3-2-1 guidance calls for three copies on two media with one off-site. Continue Home Assistant automatic encrypted backups or another off-site workflow alongside this command. See [Home Assistant's backup tasks](https://www.home-assistant.io/common-tasks/general/), [3-2-1 backup guidance](https://www.home-assistant.io/blog/2025/01/03/3-2-1-backup/), and [current backup encryption guidance](https://www.home-assistant.io/blog/2026/03/26/modernizing-encryption-of-home-assistant-backups/).

Home Assistant generally recommends omitting `/share` and media from routine backups to keep archives and restores small. This command includes `/share` deliberately because Printer output and other repository-owned file state are in scope. The custom add-ons otherwise keep private persistent state in `/data`, matching the [app configuration guidance](https://developers.home-assistant.io/docs/apps/configuration/). If a future add-on needs user-editable private files, prefer `addon_config` instead of adding another global shared folder.

## Output and retention

This operation belongs to `SITE=newark`; Lehigh is refused because the add-on
catalog is Newark-specific. New archives publish under the external controller
state's `tree/sites/newark/backups/addon-state` directory. Historical archives
under the checkout's `backups/addon-state` link remain untouched. See
[multiple sites](sites.md) for recovery and site selection.

Each successful run publishes atomically under a UTC timestamp (relative to
`SMARTHOME_STATE_DIR`, normally `~/.local/share/smarthome`):

```text
tree/sites/newark/backups/addon-state/20260805T123456Z/
├── smarthome_addon_state_20260805T123456Z.tar
├── manifest.json
└── SHA256SUMS
```

The native `.tar` remains in `/backup` on Home Assistant as well. Talos verifies exact component membership, archive size, outer tar members, embedded `backup.json`, and a remote-versus-local SHA-256 before publishing the local directory. A failed transfer or verification leaves the remote backup in place for diagnosis and cleans the local staging directory.

The external manifest contains no add-on options, tokens, passwords, MongoDB URIs, or Node Sonos settings. It records:

- Schema and UTC creation time
- Git revision and dirty flag
- Home Assistant Core and Supervisor versions
- Repository keys, manifest slugs, installed IDs, versions, and original states
- Backup slug, name, filename, exact components, byte size, compression/protection flags, remote path, and SHA-256

## Restore contract

No restore command is included yet. The manifest is the contract for a future `talos backup restore-addon-state` workflow. That command will verify this metadata and checksum, create a safety backup, upload/reload the native archive when necessary, restore only `/share` and the recorded add-ons in dependency order, preserve their recorded states, and run the same health checks.

Partial Supervisor backups must be restored with an explicit component selection. This matches [Supervisor maintainer guidance for partial CLI restores](https://github.com/home-assistant/supervisor/issues/5637) and is why the manifest records the exact add-on IDs and `/share` rather than relying on an implicit full restore. Also size the restore target from the installed system's disk use, not only the compressed archive size; restore requires working space beyond the `.tar` file.

Until that command exists, use Supervisor's native restore UI or CLI only with deliberate operator review. Restoring add-on state is destructive and should not be inferred from the presence of a backup.
