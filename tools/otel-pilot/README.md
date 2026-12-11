# Local OpenTelemetry pilot

This test uses synthetic data for the Smarthome observability pilot
(smarthome-ha0). It runs the repository's local `checkout-test` recipe with
dotenv disabled and records the run using Talos' `DeployTimer` JSON output. A
mock printer dispatch succeeds in one run and raises a controlled error in the
other. The sender correlates each printer log and span with the parent
workflow trace. The asynchronous samples carry the checked-out commit where
the fixture supplies deployment metadata.

## Run

From the repository root, prepare the Talos Python environment as part of the
normal workspace setup. Stage the versioned, architecture-specific upstream
Collector and Python images while internet access is available.

```sh
just --justfile tools/otel-pilot/Justfile stage
just --justfile tools/otel-pilot/Justfile check
```

Pass the path to an already prepared Talos Python interpreter as the first
argument to `check` when using an isolated checkout without its own build
environment. Container startup uses `--pull never`. Podman runs the Collector,
the export witness, and the synthetic sender with only loopback interfaces,
without published ports, credential mounts, or proxy variables. The local
Just workload runs on the workstation. The harness checks both route tables and
the interface list before it sends telemetry.

The check runs through the success and error cases, a burst of 12 fixture
exports, an HTTP 503 outage, and a stopped Collector. It searches successful
exports for the checked-out commit and the test IDs `pilot-fixture-ok` and
`pilot-fixture-error`. It checks parent and child span IDs, the correlated
printer log, the asynchronous Supervisor fixture log, a loopback Prometheus
scrape, Supervisor memory, Usenet queue depth, and frame counts for five
synthetic LED receivers. The witness reports how often it rejected an export.
The outage case requires a rejected trace followed by successful delivery after
the witness recovers. The stopped-Collector case requires the checkout tests
and mock dispatch to still finish successfully. The command prints JSON
evidence and removes its uniquely named containers on exit.

## Privacy and resource bounds

The Collector filters trace and metric names, discards span events and linked
spans, and uses an allowlist of keys and values for fixture dimensions. It
replaces freeform log bodies with a fixed message and strips fields such as
status messages, trace state, scope attributes, metric metadata, and exemplar
labels. Filtering and transformation precede exporter-side batching and the
in-memory queue. A transform error fails the payload. The witness scans
accepted and rejected requests for seeded secret, media, and label-content
markers. The runner also checks successful storage and Collector output.
This covers the fixture fields and values in `fixture.py`. Using a live
source requires separate authorization and schema-specific privacy review,
including OTLP fields this fixture does not set.

The Collector and witness have 192 MiB and 96 MiB container memory limits.
Each signal queue holds up to 128 items, batches up to 32, and retries for at
most six seconds. The receiver accepts at most 64 KiB per request. The
witness limits captured content to 4 MiB on temporary storage and removes it
at the end of the run. Workload outcomes are established before bounded
synthetic send attempts.

## Supervisor access finding

The Supervisor 2026.12.0 source applies app-role patterns to the request path
after checking `hassio_api`. An app can read its own logs and stats with the
self-access routes. Cross-app and Supervisor logs/stats require the `manager`
role or higher. The same `manager` path rules cover mutation endpoints such as
app restart and Supervisor update, so this version provides no Supervisor role
restricted to the requested cross-app reads. Use fixtures while a separately
reviewed least-privilege collection path is designed. This finding comes from
[Supervisor 2026.12.0 security middleware](https://github.com/home-assistant/supervisor/blob/2026.12.0/supervisor/api/middleware/security.py)
and its
[route registrations](https://github.com/home-assistant/supervisor/blob/2026.12.0/supervisor/api/__init__.py).

The repository's Supervisor reference commit
[`9862499751`](https://github.com/home-assistant/supervisor/blob/98624997511807dec65e04c303160daab9587365/supervisor/api/middleware/security.py)
has the same role separation. The pilot did not query a live Supervisor.

## 2026-12-11 Collector verification

On the ARM64 Podman workstation at Smarthome commit `a5f9eb55c6eb`,
`pilot-fixture-ok` exported as trace `48ba0f8a41674712a1d3be008b7216c8` and
`pilot-fixture-error` exported as `b8f6b0a4cfcf46be85b57dc8335ee973`.
The recovered witness accepted trace `4b94536fbfa742e0aa141167b037329a`
after rejecting nine trace export requests during the outage. The Collector
sent all three signals successfully before the Collector shutdown test.
Following shutdown, the workload completed and none of its three send
attempts connected. Healthy and outage workflow plus send times ranged
from 17.16 to 17.46 seconds in this run.

Podman reported about 32 MB idle and 38 MB under load for the Collector.
The witness occupied about 14 MB of RAM in both samples, and its temporary
capture grew from 0 to 91,632 bytes. No seeded markers were detected.
