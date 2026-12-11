"""Synthetic OTLP sender, HA scrape fixture and loopback export witness."""

import json
import sys
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.error import URLError
from urllib.request import ProxyHandler, Request, build_opener
from uuid import uuid4

LOOPBACK = "127.0.0.1"
COLLECTOR_PORT = 14318
WITNESS_PORT = 14319
MAX_BODY = 512 * 1024
MAX_DISK = 4 * 1024 * 1024
STORAGE = Path("/tmp/observations.ndjson")
ATTEMPTS = Path("/tmp/outage-attempts")
UNSANITIZED = Path("/tmp/unsanitized-export")
SIGNALS = {"traces": "Spans", "metrics": "Metrics", "logs": "Logs"}
SECRET = "PILOT_SECRET_MARKER"
MEDIA = "PILOT_MEDIA_MARKER"
LABEL = "PILOT_LABEL_MARKER"
MARKERS = (SECRET, MEDIA, LABEL)
SCOPE = {
    "name": MEDIA,
    "version": LABEL,
    "attributes": [{"key": "token", "value": {"stringValue": SECRET}}],
}

PROMETHEUS = f"""# HELP ha_fixture_online {LABEL}
# TYPE ha_fixture_online gauge
ha_fixture_online{{entity="{MEDIA}",token="{SECRET}"}} 1
# TYPE {MEDIA} gauge
{MEDIA} 23
""".encode()


def attributes(values):
    return [
        {"key": key, "value": {"stringValue": value}}
        for key, value in values.items()
    ]


def envelope(signal, data, commit):
    suffix = SIGNALS[signal]
    field = {"traces": "spans", "metrics": "metrics", "logs": "logRecords"}[signal]
    return {
        "resource" + suffix: [{
            "resource": {
                "attributes": attributes({
                    "service.name": MEDIA,
                    "service.version": commit,
                    "token": SECRET,
                }),
            },
            "scope" + suffix: [{"scope": SCOPE, field: data}],
        }],
    }


def nanos(timestamp):
    return str(round(timestamp * 1_000_000_000))


def timed_records(timing, case):
    trace_id = uuid4().hex
    root_id = uuid4().hex[:16]
    started = datetime.fromisoformat(timing["started_at_utc"]).timestamp()
    events = timing["events"]
    outcome = "error" if any(event["status"] == "error" for event in events) else "ok"
    common = {
        "bead.id": "pilot-fixture-" + case,
        "media.filename": MEDIA,
        "label.text": LABEL,
        "authorization": SECRET,
    }

    def span(event, kind, parent=None, span_id=None):
        record = {
            "name": event["name"],
            "traceId": trace_id,
            "spanId": span_id or uuid4().hex[:16],
            "traceState": f"fixture={SECRET}",
            "kind": kind,
            "startTimeUnixNano": nanos(started + event["started_offset_seconds"]),
            "endTimeUnixNano": nanos(started + event["finished_offset_seconds"]),
            "status": {"code": 2 if event["status"] == "error" else 1, "message": SECRET},
            "attributes": attributes({
                **common,
                "workflow.phase": event["phase"],
                "workflow.outcome": event["status"],
            }),
        }
        if parent:
            record["parentSpanId"] = parent
        return record

    root = span({
        "name": "just.checkout-test",
        "phase": "just",
        "status": outcome,
        "started_offset_seconds": 0,
        "finished_offset_seconds": timing["duration_seconds"],
    }, kind=1, span_id=root_id)
    children = [span(event, kind=1, parent=root_id) for event in events]
    printer = next(child for child in children if child["name"] == "printer.mock-dispatch")
    printer["events"] = [{
        "name": LABEL,
        "timeUnixNano": printer["endTimeUnixNano"],
        "attributes": attributes({"filename": MEDIA}),
    }]
    linked = {**printer, "spanId": uuid4().hex[:16]}
    linked["links"] = [{
        "traceId": uuid4().hex,
        "spanId": uuid4().hex[:16],
        "traceState": f"fixture={SECRET}",
        "attributes": attributes({"token": SECRET}),
    }]
    # The extra span exercises name rejection.
    rejected = {**printer, "name": MEDIA, "spanId": uuid4().hex[:16]}

    def log(phase, body, span_id, status):
        entry = {
            "timeUnixNano": nanos(time.time()),
            "severityNumber": 17 if status == "error" else 9,
            "severityText": MEDIA,
            "eventName": LABEL,
            "body": {"stringValue": body},
            "attributes": attributes({
                **common,
                "workflow.phase": phase,
                "workflow.outcome": status,
            }),
        }
        if span_id:
            entry.update(traceId=trace_id, spanId=span_id)
        return entry

    logs = [
        log("printer", f"mock dispatch input {LABEL}", printer["spanId"], outcome),
        log("supervisor", f"fixture diagnostic {SECRET}", None, "ok"),
    ]
    for attribute in logs[1]["attributes"]:
        if attribute["key"] == "workflow.outcome":
            attribute["value"]["stringValue"] = MEDIA
    return trace_id, outcome, [root, *children, rejected, linked], logs


def fixture_metrics():
    supervisor = {"data": {"memory_usage": 32 * 1024**2}, "log_input": SECRET}
    usenet = {"available": True, "queue_depth": 2, "sample_media": MEDIA}
    led = {
        "version": 1,
        "receivers": [
            {"route": f"receiver-{index:02d}", "frames_displayed": 100 + index}
            for index in range(1, 6)
        ],
    }

    def point(value, **labels):
        return {
            "timeUnixNano": nanos(time.time()),
            "asInt": str(value),
            "attributes": attributes({**labels, "path": MEDIA, "job_input": LABEL}),
            "exemplars": [{
                "timeUnixNano": nanos(time.time()),
                "asInt": str(value),
                "filteredAttributes": attributes({"token": SECRET}),
            }],
        }

    def gauge(name, points):
        return {
            "name": name,
            "description": SECRET,
            "unit": LABEL,
            "metadata": attributes({"token": SECRET}),
            "gauge": {"dataPoints": points},
        }

    return [
        gauge("pilot.ha.supervisor.memory", [point(supervisor["data"]["memory_usage"])]),
        gauge("pilot.usenet.queue.depth", [point(usenet["queue_depth"], receiver=MEDIA)]),
        gauge("pilot.led.receiver.frames", [
            point(route["frames_displayed"], receiver=route["route"])
            for route in led["receivers"]
        ]),
        gauge(MEDIA, [point(1)]),
    ]


def send(commit, case, timing):
    trace_id, outcome, spans, logs = timed_records(timing, case)
    records = {"traces": spans, "logs": logs, "metrics": fixture_metrics()}
    transport = {}
    opener = build_opener(ProxyHandler({}))
    for signal, data in records.items():
        raw = json.dumps(envelope(signal, data, commit)).encode()
        request = Request(
            f"http://{LOOPBACK}:{COLLECTOR_PORT}/v1/{signal}",
            data=raw,
            headers={"Content-Type": "application/json"},
        )
        try:
            with opener.open(request, timeout=0.5) as response:
                transport[signal] = response.status
        except (URLError, TimeoutError) as error:
            transport[signal] = getattr(error, "code", 0)
    print(json.dumps({"outcome": outcome, "trace_id": trace_id, "transport": transport}))


class Witness(BaseHTTPRequestHandler):
    """Persist only successful exports and count requests rejected during an outage."""

    def log_message(self, *_):
        pass

    def respond(self, code, body=b"{}", content_type="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/fixture-prometheus":
            self.respond(200, PROMETHEUS, "text/plain; version=0.0.4")
            return
        self.respond(404)

    def do_POST(self):
        signal = self.path.removeprefix("/v1/")
        if signal not in SIGNALS or self.path != f"/v1/{signal}":
            self.respond(404)
            return
        length = int(self.headers.get("Content-Length", "0"))
        if not 0 < length <= MAX_BODY:
            self.respond(413)
            return
        raw = self.rfile.read(length)
        if any(marker.encode() in raw for marker in MARKERS):
            UNSANITIZED.touch()
        if Path("/tmp/backend-offline").exists():
            counts = json.loads(ATTEMPTS.read_text()) if ATTEMPTS.exists() else {}
            counts[signal] = counts.get(signal, 0) + 1
            ATTEMPTS.write_text(json.dumps(counts))
            self.respond(503, b'{"message":"synthetic temporary outage"}')
            return
        package = json.loads(raw)
        entry = (json.dumps({"signal": signal, "payload": package}) + "\n").encode()
        current_size = STORAGE.stat().st_size if STORAGE.exists() else 0
        if current_size + len(entry) > MAX_DISK:
            self.respond(507)
            return
        with STORAGE.open("ab") as destination:
            destination.write(entry)
        self.respond(200)


if __name__ == "__main__":
    if sys.argv[1] == "witness":
        HTTPServer((LOOPBACK, WITNESS_PORT), Witness).serve_forever()
    else:
        send(sys.argv[2], sys.argv[1], json.load(sys.stdin))
