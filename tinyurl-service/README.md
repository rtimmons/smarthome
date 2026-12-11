# TinyURL Service

Tiny URL management add-on with a simple web UI and REST API. Create short links, see total visits, inspect the last 10 access timestamps, reset stats, and delete entries. Redirects live at `/ <slug>`; the UI and API live at `/` and `/api`.

## Features

- Auto-generated slugs (a-z, 2-9, optional dashes; no 0/1/O/I/L; max length 10; no leading/trailing/repeated dashes)
- MongoDB-backed storage (defaults to Supervisor's canonical `local-mongodb` hostname)
- Visit tracking with total count and last 10 timestamps
- Reset and delete controls; duplicate targets reuse the same slug
- Ingress-enabled web UI; optional host port `4100`

## Endpoints

- `GET /healthz` — liveness probe
- `GET /api/urls` — list all tiny URLs with stats
- `POST /api/urls` — create a new tiny URL  
  Body: `{ "url": "https://example.com" }`
- `POST /api/urls/:slug/reset` — reset counters and visit history
- `DELETE /api/urls/:slug` — delete an entry
- `GET /:slug` — redirect to the target URL and record the visit

## Configuration

- `mongodb_url` (option / env `MONGODB_URL`): MongoDB connection string  
  Default: `mongodb://local-mongodb:27017/tinyurl`. For anonymous single-host connections the service also tries the Supervisor FQDN and legacy add-on hostnames. Authenticated retries use only the configured host. Check that hostname before enabling credentials.
- `public_base_url` (option / env `PUBLIC_BASE_URL`): External base URL to use when copying short links (e.g., `http://homeassistant.local:4100`). If empty, the UI will fall back to `http://<hostname>:4100`.

TinyURL deduplicates existing mappings and ensures unique slug and target
indexes before it serves requests. A failed connection or migration triggers
client cleanup before the next startup attempt. Deduplication saves the merged
visit totals and the pending duplicate IDs together in MongoDB. The next startup
against the same database finishes deleting those duplicates before merging more
records.

Run a single TinyURL instance and pause direct writes to its collection during
startup migration. After an interruption limited to TinyURL, restart the same
version against the verified intact database so it can finish the recorded
deletes. Check expected mappings, visit totals, and both unique indexes before
resuming writes.

After MongoDB database or journal loss, keep writers paused while verifying what
survived. The add-on's tmpfs journal can be lost with the container, including
acknowledged changes since the last checkpoint. For a migration rollback, use
a verified matching cold backup taken before the migration. Follow the
[MongoDB recovery procedure](../mongodb/README.md#crash-recovery-and-cold-rollback)
to recover the matching data, configuration, and image.

## Local development

```bash
cd tinyurl-service
just setup     # install deps
just dev       # start Fastify in watch mode on http://localhost:4100
just test      # run vitest
just lint      # eslint
just typecheck # tsc --noEmit
just build     # compile to dist/
```
