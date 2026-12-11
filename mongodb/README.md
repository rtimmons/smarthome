# MongoDB Add-on

MongoDB Community Edition 8.x database server for Home Assistant add-ons.

## Features

- **MongoDB Community Edition** - Repository-pinned database image; see `Dockerfile`
- **Persistent storage** - Data stored in `/data` and included in Home Assistant backups
- **Network accessible** - Available to other add-ons via `local-mongodb:27017`
- **Feature compatibility** - The production image runs MongoDB 8.3.18 with feature compatibility version (FCV) 8.2.
- **Local development** - Runs via Homebrew on macOS for local testing

## Installation & Deployment

### Home Assistant Deployment

Build and deploy the add-on to Home Assistant:

```bash
# From project root
SITE=newark just deploy mongodb

# Or from mongodb directory
SITE=newark just deploy
```

### Local Development (macOS)

Setup and run MongoDB locally:

```bash
cd mongodb

# Install MongoDB via Homebrew (one-time setup)
just setup

# Start MongoDB locally on port 27017
just start
```

The local MongoDB instance:
- Listens on `localhost:27017`
- Stores data in `mongodb/data/` (gitignored)
- Connection string: `mongodb://localhost:27017/`

## Configuration

### Home Assistant Options

- `mongodb_version`: MongoDB major version (default: "8")

### Default Settings

- **Port**: 27017
- **Initial database**: smarthome
- **Data directory**: `/data` (mapped to add-on data storage)
- **Bind address**: All interfaces (0.0.0.0 in container, localhost in local dev)

## Usage from Other Add-ons

Other Home Assistant add-ons can connect to MongoDB using:

**Connection string:**
```
mongodb://local-mongodb:27017/
```

**Example environment variable in addon.yaml:**
```yaml
run_env:
  - env: MONGODB_URL
    from_option: mongodb_url
    default: "mongodb://local-mongodb:27017/smarthome"
```

The connection string will automatically be converted to `mongodb://localhost:27017/smarthome` during local development.

## Data Persistence & Backups

The add-on keeps its WiredTiger data files in the persistent `/data` mount.
`run.sh` links `/data/journal` to `/tmp/mongodb/journal` on tmpfs. The journal
contents disappear with that mount. Home Assistant takes a cold backup of the
add-on data after stopping MongoDB. Local development uses `mongodb/data/`.
[Add-on backup procedures](../docs/operations/addon-state-backups.md)

### Crash recovery and cold rollback

In the December 11, 2026 isolated MongoDB 8.3.18 rehearsal at FCV 8.2,
removing the container and its tmpfs journal lost two acknowledged inserts
made after the last checkpoint. Both inserts were recovered in trials that
retained the journal. Fresh native-layout controls also recovered the new
credential generation and the pending TinyURL migration marker. In trials that
started from cold-restored data, those two changes were absent even with a
retained journal. The cause remains unresolved. Restoring the untouched cold
archive reproduced its captured baseline.

After database or journal loss, pause TinyURL, Printer, and other writers
while verifying the recovered data. Keep the affected data and configuration
available for recovery. For cold rollback, restore the verified matching
pre-change data and configuration with their original image and FCV. Check
the expected application data, including known TinyURL mappings and visit
totals, both unique indexes, and Printer preset reads, before resuming writers.
A successful TinyURL startup can rebuild totals and indexes from surviving
records, so verify the expected mappings and stored data separately.

### Persistent journal proposal

The proposed layout puts a real `/data/journal` directory beside the database
files on the durable add-on volume. The durability target is recovery of
acknowledged writes after abrupt process loss or container replacement while
that volume survives. Use a verified cold archive for loss of the volume.

- Measure peak allocated space in a disposable copy under representative
  synthetic writes. Compare it with the intended filesystem's available space.
  Allow for database and journal growth during checkpoint and recovery, staging,
  and any cold copy sharing the same storage. Measure write volume and sync
  latency, and review device endurance before choosing a reserve or layout.
- Qualify abrupt restart and container replacement with both freshly initialized
  and cold-restored synthetic data. Check acknowledged inserts, account
  generations, and pending migration state before starting dependent apps.
  Repeat their normal checks afterward. Rehearse an exact cold rollback with
  the original image, FCV, configuration, and archive.
- Measure the outage for pausing writers, taking and verifying a cold backup,
  clean startup and acceptance, and full rollback. Reserve time for rollback
  in the proposed window. The owner still needs to approve the durability
  target, disk and write budget, outage, and rollback criteria. Any deployment
  or storage change requires separate approval.

## MongoDB Version

The production binary is pinned in `Dockerfile`. The `mongodb_version` option
only labels startup output. The local Homebrew setup uses a separate 8.0
development database. Keep restored production data with its supported binary.

For the 8.2.12 to 8.3.18 upgrade, a protected MongoDB-only cold backup was
restored in isolation on both binaries at FCV 8.2. Printer's preset API and
TinyURL's create and read operations passed on both. For rollback, stop the
add-on, stage and rebuild the saved 8.2.12 app source, and restore only
`local_mongodb` from the pre-upgrade archive before bringing it back online.
Verify the binary and FCV, then check Printer and TinyURL against the database.
[MongoDB's 8.2 to 8.3 upgrade guide](https://www.mongodb.com/docs/v8.3/release-notes/8.3-upgrade/)

To verify the MongoDB version in your container:

```bash
# Connect to running add-on
docker exec -it addon_local_mongodb mongosh --eval "db.version()"
```

## Connecting to MongoDB

### Read-only check from the Newark trusted LAN

Select Newark and verify its registered Home Assistant hostname first. Use a
ping to check the published listener without reading application records.

```bash
SITE=newark just --no-dotenv site-info
SITE=newark bash tools/sites/run verify-ha-dns &&
  mongosh --norc --quiet 'mongodb://hass.home.arpa:27017/admin' \
    --eval 'db.adminCommand({ ping: 1 }).ok'
```

On December 9, 2026, the Newark trusted LAN could reach TCP/27017 and read
MongoDB version and compatibility metadata anonymously. Printer and TinyURL
used the Supervisor add-on address. The Lehigh Home Assistant controller
timed out on this port while Newark Home Assistant on 8123 returned HTTP 200.
[Cross-site listener policy](../docs/operations/home-dns.md#cabin-lehigh-access)

### From local development

```bash
# Using mongosh CLI
mongosh mongodb://localhost:27017/

# Or via MongoDB Compass GUI
# Connection string: mongodb://localhost:27017/
```

## Troubleshooting

### Expected Startup Warnings

When running `just start`, you'll see several warnings that are **normal and expected**:

1. **"Access control is not enabled"** (W 22120)
   - The local recipe binds to loopback, but the add-on manifest maps host port 27017.
   - Do not assume add-on-only isolation: inspect Supervisor port settings and network rules before relying on an unauthenticated listener.

2. **"Soft rlimits for open file descriptors too low"** (W 22184)
   - ✅ Normal macOS behavior (256 vs recommended 64000)
   - Won't affect performance unless you have extremely high load
   - Optional fix: Add `ulimit -n 65536` to your shell profile

3. **"Use of deprecated server parameter name"** (W 636300, W 23803)
   - ✅ Informational only - MongoDB's internal diagnostics
   - No impact on functionality

**Success indicator:** Look for this line:
```
"msg":"Waiting for connections","attr":{"port":27017,"ssl":"off"}
```

### Local Development Issues

If `just start` fails:

1. Ensure Homebrew is installed
2. Run `just setup` to install MongoDB
3. Check that port 27017 is not already in use: `lsof -i :27017`
4. Verify MongoDB was installed: `which mongod`

### Home Assistant Issues

Check add-on logs:
```bash
ha apps logs local_mongodb
```

Verify MongoDB is accessible from other add-ons:
```bash
# From another add-on container
mongosh mongodb://local-mongodb:27017/ --eval "db.adminCommand({ping: 1})"
```

## Architecture Notes

This add-on uses a **custom Dockerfile** approach (not the standard Node.js/Python template) because MongoDB is a standalone database service. The build system has been enhanced to support custom Dockerfiles when `custom_dockerfile: true` is set in `addon.yaml`.
