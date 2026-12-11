# Disposable checkout and encrypted workstation recovery

Durable workstation inputs live at `~/.local/share/smarthome/tree/`, outside Git.
The private manifest at `~/.local/share/smarthome/manifest.json` records their
checkout-relative locations. `SMARTHOME_STATE_DIR` selects a separate restored
state tree for a drill or another controller. Never point it inside a checkout.

## Bootstrap a fresh clone

Start with a Smarthome clone that includes the published bootstrap registration.
Have Git, Just, Python 3.11 or newer, OpenSSH and the Beads CLI (`bd`) available.
Use a network that can reach the private Forgejo HTTPS and SSH endpoints and
download the pinned age tool. See the
[development prerequisites](dev-setup.md#controller-prerequisites) for the
toolchain used by setup and tests.

Install an owner-only copy of the existing workstation recovery age key in the
checkout root as `.smarthome-recovery.agekey`. Keep the master in its separate
custody at `~/.config/smarthome/recovery.agekey` or in the approved recovery
store. Run bootstrap with `BEADS_DIR` unset so it can connect this checkout.

```sh
install -m 600 /absolute/private/recovery.agekey .smarthome-recovery.agekey
git check-ignore .smarthome-recovery.agekey
just --no-dotenv checkout-bootstrap
```

Bootstrap uses the staged key to unlock the release download credential, verify
the pinned ciphertext size and SHA-256, and authenticate the archive. It clones
the three private modules using separate read-only deploy keys and pinned SSH
host trust, installs the controller inputs in external state, links them into
the checkout, and initializes or reconnects local Beads. Remove the checkout
copy of the recovery key after bootstrap succeeds.

The bootstrap archive carries the two sites' dedicated Home Assistant SSH
identities and host pins, Forgejo module access, and Newark's UI automations.
The full workstation archive retains its separate recovery role for Beads
history, private inventories and operational records. Use the NAS and service
runbooks for their respective backups.

Run setup and validation after bootstrap. The first test run provisions pinned
SOPS for local identity fixtures. Select the site explicitly
for each applicable preview and run it from the trusted network for that site.
See the [site operations guide](../operations/sites.md) for access prerequisites.

```sh
just --no-dotenv setup
just --no-dotenv test
SITE=newark just --no-dotenv deploy-dry-run
SITE=lehigh just --no-dotenv deploy-dry-run-verbose
```

## Reconnect a prepared checkout

`just --no-dotenv checkout-bootstrap` reuses prepared external state and
verifies module origins with no staged key. It preserves matching module
checkouts, including their local work. If all three modules are already in
place, use `just --no-dotenv checkout-prepare` followed by
`just --no-dotenv beads-init` to restore the links and Beads redirect.

`just checkout-prepare` recreates ignored compatibility symlinks, refusing any
existing conflicting input or overlap with tracked source. Root ignore rules
explicitly cover symlinks as well as directories, preventing accidental staging
of private-path links. Directory links keep future writes in the external tree.
If a tool atomically replaces a linked private file, reconcile the replacement
into the external tree before cleanup. Newark deployment and its dry-run
variants prepare the links automatically. Terraform uses an external working
directory so its atomic state writes stay outside Git.

Newark's NAS backup health receiver is opt-in. Full workstation recovery
preserves the choice in the external controller tree. An empty marker from
an older checkout still means enabled. An absent marker, including after
minimal bootstrap, means unknown. Newark config validation then includes
any installed receiver and deployment leaves that receiver in place. A new
installation with no receiver stays that way.

To manage the receiver again, use the private webhook setup and
`just checkout-state enable-nas-backup-health`. To deliberately remove it,
run `just checkout-state disable-nas-backup-health`, then review the package
deletion in the Newark preview before deploying. Both commands persist the
choice across clean and full recovery. Run the disable command again if an
older checkout recorded a disable by removing the marker. See the
[NAS operations runbook](../../usenet-infra/docs/operations.md#newark-nas-backup-health-notifications)
for the sender and receiver procedures.

The private modules in `workspace-modules` are independent nested Git
repositories. An ordinary single-force clean preserves them. Publish module
source through its private origin and keep unpublished work in the module
checkout or its own recovery path.

The Beads issue tracker stores its embedded Dolt database in the external tree
under `.beads`. Keep Beads idle during a full encrypted workstation backup so
the snapshot captures a consistent database.

### Rehearse checkout cleanup

Use a disposable checkout and an isolated external state directory. Inspect
`git status --short` in the root and each private module. Account for any
unpublished source and check that all new sources under test are tracked.
Review `git clean -ndfx` before running the literal `git clean -dfx` in the
disposable checkout. Use one force flag to preserve nested repositories.

In the rehearsal, leave the staged recovery key copy in place for the clean and
verify Git removed it. Confirm the external state and private module checkouts
survived, rerun `just --no-dotenv checkout-bootstrap` without another key copy,
and verify Beads reconnects to the same isolated store. Rerun setup, tests and
the applicable site previews.

## Maintain the bootstrap release

Prepare three separate read-only Forgejo deploy keys, one per repository listed
in `workspace-modules`. The owner-only module-access directory contains one
mode-0600 private key file named for each module and a verified `known_hosts`
entry for the exact Forgejo SSH endpoint. Supply a trusted `known_hosts` witness
for both Home Assistant endpoints. Use new output paths in private storage.
The maintainer commands use the external recovery master by default.
`SMARTHOME_RECOVERY_KEY` can select a separately held copy for a rehearsal.

```sh
just --no-dotenv bootstrap-artifact capture \
  --module-access /private/module-access \
  --known-hosts /private/trusted-known-hosts \
  --destination /private/bootstrap-v1.tar.gz.age
```

Capture verifies the allowlisted archive by restoring it locally. Publish the
approved ciphertext as a versioned release asset in the private Forgejo
`ryan/smarthome-bootstrap` repository. Provision a `read:repository` token
restricted to that repository and place it in an owner-only regular file with
mode 0600. Register the asset with its direct HTTPS release download URL.

```sh
just --no-dotenv bootstrap-artifact register \
  --archive /private/bootstrap-v1.tar.gz.age \
  --url https://git.example.test/ryan/smarthome-bootstrap/releases/download/v1/bootstrap-v1.tar.gz.age \
  --read-token-file /private/bootstrap-read-token \
  --destination /private/new-registration
```

Review and stage the generated `locator.json` and `authorization.age` together
in `tools/checkout/recovery/` after confirming that the scoped token downloads
the pinned bytes and anonymous access is denied. Keep the temporary token
file in private storage during registration. Remove that copy after a cold
checkout succeeds using the encrypted authorization. Keep private source inputs
and verification receipts in private storage.

On December 11, 2026, a disposable checkout fetched the published release
directly and cloned all three private modules using the recovered deploy keys.
After `git clean -dfx` removed the staging key, bootstrap reconnected the same
private Beads store. The rehearsal used the module revisions published that day.
Full workspace testing with newer local module changes is a separate check.

Keep release assets available for the supported revisions that reference them.
Recapture when a required input or trust pin changes, and re-register the
direct URL when the read token rotates.

## Encryption and the 1Password handoff

Current credential files also have a Git-tracked SOPS escrow at
`identity-infra/credentials.sops.json`, encrypted to this same workstation master.
Use `just credentials capture` after reviewed credential changes and
`just credentials verify` to compare and independently restore them.
`just credentials restore --destination /absolute/new-directory` creates a
separate private recovery tree; it never overwrites deployed credentials.
Use `just credentials restore --site lehigh --destination /absolute/new-directory`
to recover the cabin SSH pair by itself.
See [household identity](../operations/household-identity.md#git-tracked-sops-credential-escrow)
for scope, the historical master's distinction, native database recovery, and
the complete AD/Authelia/ACME architecture.

The new workstation recovery bundle uses native age with the repository's
existing SHA-256-verified, pinned bootstrap. It is additive: the original SOPS
vault, recovery master, bound inventory and immutable historical snapshots remain
unchanged. Existing SSH private keys are copied and byte-verified, never generated
again or rotated. Historical backup-decryption keys are preserved too.

The new master is an owner-only file at
`~/.config/smarthome/recovery.agekey`, outside both Git and the encrypted payload.
If migration needs to create this file, it explicitly generates a classic
X25519 age identity for compatibility with the workstation and SOPS recovery
formats. Migration reuses an existing master.
Save the complete file as a **1Password Document**, named **Smarthome workstation
recovery master**. Keep the existing historical SOPS recovery item as well.
An independent offline copy is recommended. Never paste the key into command
arguments, chat, source code, dotenv files or deployment logs.

Encrypted snapshots live under `~/.local/share/smarthome/recovery/`; `latest.json`
identifies the accepted archive and its SHA-256. Store a copy of the ciphertext
independently of the Mac. The key alone cannot reconstruct the ciphertext, and
the archive alone cannot recover its key. The operational tree is plaintext with
private parent directories; age encrypts the recovery snapshots, not an unlocked
application's working files. Host disk encryption remains a separate layer.

```sh
just checkout-state status
just checkout-state backup
just checkout-state restore --archive /absolute/snapshot.tar.gz.age --destination /absolute/new-state
SMARTHOME_STATE_DIR=/absolute/new-state just checkout-prepare
```

Set `SMARTHOME_RECOVERY_KEY` to an independently retrieved age key file for a
recovery drill. Restore requires a new destination and refuses overwrite. It
fully authenticates ciphertext before extraction, rejects unsafe archive paths
and special files, verifies every restored regular file against the encrypted
manifest, and rebases only the two known workstation configuration files. SSH
key bytes remain identical. Archived symlinks are recreated last and are never
followed during extraction. A wrong key or altered ciphertext installs no state.

Migration verifies the external copy and a complete encrypted round trip before
removing the original ignored inputs. A failed pre-migration copy can resume only
when copied bytes match. Local MongoDB must be stopped for migration and backup;
the tool refuses when that cannot be established. This is workstation recovery,
not a live NAS, HA Core or cloud database backup.

The migration conservatively preserves private operational records, backups,
inventories, local MongoDB, UI-created Home Assistant automations and nested
upstream source. Root `new-hass-configs/automations.yaml` stores persistent UI
state. The root scenes/scripts, the `generated/` directory and the optional NAS backup
receiver link are rebuildable.
Configuration uploads dereference file contents and exclude local build/evidence
directories, so Home Assistant never receives a workstation-path YAML symlink.
Use `just fetch-config` to synchronize UI automations into their external target. It excludes only named
rebuildable caches and generated outputs. Private manifests and archived filenames
can contain media identifiers and must never be committed or published to the wiki.

## Verification

```sh
just checkout-test
```

Tests use synthetic keys, actual age encryption, corrupted ciphertext, a wrong
key, conflicting destinations and a real Git clean. Production bootstrap
acceptance is pending a cold drill from the published release. Record the
artifact version, clean-clone setup and test results, site previews, and
post-clean reconnection in private evidence. Use the existing deployment
runbooks to validate and authorize any later activation.
