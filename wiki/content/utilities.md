# Utility services

Use [TinyURL management](https://tinyurl.home.rytim.com/) with Ryan’s Authelia MFA. Copied links retain the LAN destination for native clients; legacy HTTP management and direct ports remain accessible on the LAN.

## TinyURL and MongoDB

MongoDB stores the mappings that TinyURL serves. TinyURL must connect to the database before serving short links.

![TinyURL opens its MongoDB store before serving short links. Once it connects, short links look up the destination and record visits. If startup retries fail, check the MongoDB add-on and its route from TinyURL.](wiki-diagram:short-link)

[TinyURL database settings](../../tinyurl-service/README.md#configuration) · [Check a startup failure](#if-tinyurl-cannot-start)

A **302** means TinyURL found the destination. If the next page fails, check that destination. A **404** from TinyURL can mean an invalid or reserved code, or a missing mapping. When the visit update returns no record, TinyURL checks the mapping once more before returning a 404.

Use short links through the applications that create them. If a link fails, separate an unavailable TinyURL service from a missing or invalid mapping, then check database connectivity. The manifest declares host port 27017, so add-on-only isolation cannot be assumed. Inspect the actual mapping and network rules; do not broaden access as a troubleshooting shortcut.

Configuration belongs to the respective add-on manifests and service sources. Local development ports do not establish production exposure. Keep database credentials in the existing private configuration stores.

### If TinyURL cannot start

A startup log of `Failed to connect to MongoDB` gives the attempt number and
retry limit. The final error, `Failed to connect to MongoDB after retries`, has
the same wording for different causes. Check whether MongoDB is running and
whether TinyURL can reach its configured service host and port. The default
add-on hostname is `local-mongodb`. Authenticated connections retry only the
configured host. Anonymous connections can also try legacy add-on aliases.
If MongoDB is reachable, check the TinyURL account's permissions to deduplicate
mappings and create its unique indexes. A failed connection or initialization
triggers client cleanup before the next retry. After an interruption limited to
TinyURL, keep one instance, pause direct writes, and restart the same version
against the verified intact database. TinyURL can then finish the pending deletes
recorded there before merging more visits.

A **500** with `TinyURL storage unavailable` indicates a failed database
operation after startup. Check connectivity, then compare the private database
settings and grants. Keep connection strings and raw driver errors out of
troubleshooting notes. [MongoDB add-on checks](../../mongodb/README.md#home-assistant-issues)

### If MongoDB data or its journal was lost

Keep writers paused while checking what survived. In the isolated recovery test,
discarding the tmpfs journal lost acknowledged writes. When a restore is needed,
use a matching verified cold backup with its configuration and compatible
MongoDB image. Check known mappings, visit totals, and both unique indexes
before resuming writes. [MongoDB crash recovery and cold rollback](../../mongodb/README.md#crash-recovery-and-cold-rollback)

Read [TinyURL](../../tinyurl-service/README.md), [MongoDB](../../mongodb/README.md), and [add-on backup procedures](../../docs/operations/addon-state-backups.md).
