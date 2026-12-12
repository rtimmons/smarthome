# Index Voice request retention

The application commits a UUIDv4 claim before it begins work that could
dispatch. Each UUID can be claimed once, including across concurrent
connections and restarts. A claim survives processing failures. The separate
ledger contains only opaque UUIDs.

Record the transcription with its original UTC receipt time, then save the
prompt and model response as they become available. The private store accepts
partial snapshots and any response text, including malformed model output.
Later snapshots preserve the original receipt and recorded fields. Inspection
requires application authorization and stops seven days after that receipt.
Use a verified UTC clock before accepting or inspecting requests.

The private store purges on open and during reads and writes. The application
lifecycle needs to call `SQLiteContentStore.purge()` regularly so idle
instances purge expired content too. Purge deletes expired rows with SQLite
secure deletion and retains content-free receipt tombstones so late writes
cannot revive them. The stores use owner-only directories and files on a
local filesystem. SQLite uses DELETE journaling, so a rollback journal can
temporarily hold private pages, including after an interrupted write. SQLite
recovers the journal when the store reopens. The local tests check both the
main database and sidecar files after purge and restart. Host filesystem
journals, snapshots, crash dumps and underlying storage require separate
verification. [SQLite deletion and journaling](https://sqlite.org/pragma.html#pragma_secure_delete)

## Backup and recovery boundary

Place the private content and ledger in separate directories. Exclude the
entire private directory, including every SQLite sidecar, from native and
off-host backups. Keep raw content out of `/share`, which the current Talos
backup includes. Verify the Supervisor exclusion by inspecting a synthetic
archive and repeating the restore before enabling remote access. Any
accidentally restored raw copy must open under a verified UTC clock. Startup
purges its expired rows before inspection becomes available.
Supervisor and host backup behavior remain unverified by the adapter tests.
[Add-on state backups](../docs/operations/addon-state-backups.md) ·
[Supervisor backup options](https://contributors.home-assistant.io/apps/reference/configuration/#backups)

`SQLiteRequestLedger.export_metadata()` produces a versioned JSON export of
UUIDs. `merge_metadata()` restores by union, preserving newer local claims.
Keep the current ledger through recovery. An older export on its own lacks
claims made after that export. Resume dispatch only after a complete
ledger has been recovered and checked. Raw text has no export path here.
