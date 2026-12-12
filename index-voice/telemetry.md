# Index Voice local telemetry

The application supplies one server-generated trace UUID per request.
`SQLiteTelemetrySink.emit_nowait()` accepts only the typed source, command
mode, model version, outcome, reply code, stage durations and token counts
associated with that trace. Stage durations are bounded to 24 hours. The sink
adds its own UTC observation time before buffering.
The worker validates them again before writing. A repeated trace UUID keeps
its first stored observation.

The command path uses a bounded in-memory queue and performs no SQLite or
collector I/O. A full or closed queue drops the incoming observation. The
worker makes up to two local write attempts before dropping an observation.
Use `close(timeout=...)` during graceful shutdown to allow queued writes to
finish. Observations still buffered when the process stops can be lost.
Successful writes remain queryable after restart and past the raw content
retention period.

Use a separate owner-only directory for the SQLite history. An authorized
caller can look up an older observation by trace UUID or request a bounded
recent snapshot with `export_json()`. Use `before` with an exclusive UTC
cutoff to find earlier observations. Both paths return the observation time
and check the allowlist again
before returning data. Store the trace ID on trace records only, and use
fixed source, stage, or outcome enums for any future metric labels.

A future exporter can use the local query path outside command handling.
The current verification uses a synthetic slow and failing consumer.
Production collector connectivity, export wiring, and long-term operations
remain separate integration checks.
