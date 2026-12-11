# Utility services

Use [TinyURL management](https://tinyurl.home.rytim.com/) with Ryan’s Authelia MFA. Copied links retain the LAN destination for native clients; legacy HTTP management and direct ports remain accessible on the LAN.

## TinyURL and MongoDB

`tinyurl-service` maps short links to their destinations. MongoDB stores persistent mappings; it is a dependency, not a user-facing website. An HTTP service restart cannot recover missing database data.

![The browser opens a short link. TinyURL records the visit in MongoDB and redirects the browser to the stored destination.](wiki-diagram:short-link)

A **302** means TinyURL found the destination. If the next page fails, check that destination. A **404** from TinyURL can mean an invalid or reserved code, or a missing mapping. When the visit update returns no record, TinyURL checks the mapping once more before returning a 404.

Use short links through the applications that create them. If a link fails, separate an unavailable TinyURL service from a missing or invalid mapping, then check database connectivity. The manifest declares host port 27017, so add-on-only isolation cannot be assumed. Inspect the actual mapping and network rules; do not broaden access as a troubleshooting shortcut.

Configuration belongs to the respective add-on manifests and service sources. Local development ports do not establish production exposure. Keep database credentials in the existing private configuration stores.

For recovery, restore the relevant add-on/database state backup before declaring old links restored. Repository source can rebuild the service, but it cannot reconstruct all historical mappings.

Read [TinyURL](../../tinyurl-service/README.md), [MongoDB](../../mongodb/README.md), and [add-on backup procedures](../../docs/operations/addon-state-backups.md).
