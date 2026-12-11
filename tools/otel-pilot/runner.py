"""Run and verify the standalone Smarthome synthetic telemetry pilot."""

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from uuid import uuid4

from fixture import ATTEMPTS, MARKERS, SIGNALS, STORAGE, UNSANITIZED

HERE = Path(__file__).resolve().parent
IMAGES = {
    "arm64": (
        "ghcr.io/open-telemetry/opentelemetry-collector-releases/opentelemetry-collector@"
        "sha256:78b16f973dca101ae981cb7048ccad406bf48faa889244ab61fe2c4b2ad394b6",
        "docker.io/library/python@"
        "sha256:bdf9d8de510470d335cd33c4395ac64e368ee8f3194671b064cb0b575fe18130",
    ),
    "amd64": (
        "ghcr.io/open-telemetry/opentelemetry-collector-releases/opentelemetry-collector@"
        "sha256:1f521278916286b9e59d77fcdee568f8b6496a2815cb91c59bebb3adea61d2f1",
        "docker.io/library/python@"
        "sha256:b8f5174b16f934d2047c97e786a23feea51dd7e91b157ed72338bc3d0a26aee5",
    ),
}
CONTAINER_OPTIONS = (
    "--pull", "never", "--read-only", "--http-proxy=false",
    "--cap-drop", "all", "--security-opt", "no-new-privileges",
    "--pids-limit", "64", "--cpus", "1",
    "--log-opt", "max-size=1m",
)


def run(args, **options):
    return subprocess.run(args, check=True, text=True, capture_output=True, timeout=45, **options).stdout


def podman(*args, **options):
    return run(["podman", *args], **options)


def insist(condition, message):
    if not condition:
        raise RuntimeError(message)


def images():
    architecture = podman("info", "--format", "{{.Host.Arch}}").strip()
    insist(architecture in IMAGES, f"No reviewed pins for {architecture}")
    return IMAGES[architecture]


def timing_fixture(repo, deliberately_fail=False):
    sys.path.insert(0, str(repo / "talos/src"))
    from rich.console import Console
    from talos.timing import DeployTimer

    class MockDispatchError(Exception):
        pass

    timer = DeployTimer(Console())
    with timer.phase("talos.timing-fixture", phase="talos"):
        environment = {
            key: os.environ[key]
            for key in ("PATH", "HOME", "TMPDIR", "LANG", "LC_ALL")
            if key in os.environ
        }
        environment["PYTHONDONTWRITEBYTECODE"] = "1"
        run(["just", "--no-dotenv", "checkout-test"], cwd=repo, env=environment)

    try:
        with timer.phase("printer.mock-dispatch", phase="printer"):
            if deliberately_fail:
                raise MockDispatchError
    except MockDispatchError:
        pass

    with tempfile.TemporaryDirectory(prefix="smarthome-timing-") as directory:
        path = Path(directory) / "timings.json"
        timer.write_json(path)
        return path.read_text()


def poll_until(predicate, seconds=8):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(0.1)
    raise RuntimeError("Timed out awaiting isolated pilot evidence")


def read_storage(container):
    return podman("exec", container, "sh", "-c", f"test ! -f {STORAGE} || cat {STORAGE}")


def records(storage, signal):
    suffix = SIGNALS[signal]
    key = {"traces": "spans", "logs": "logRecords", "metrics": "metrics"}[signal]
    for line in storage.splitlines():
        sample = json.loads(line)
        if sample["signal"] == signal:
            for resource in sample["payload"]["resource" + suffix]:
                for scope in resource["scope" + suffix]:
                    for record in scope.get(key, ()):
                        yield resource["resource"], record


def dimensions(record):
    return {attribute["key"]: attribute["value"]["stringValue"]
            for attribute in record.get("attributes", ())}


def verify_delivery(storage, commit, traces):
    for case, result in traces.items():
        bead = "pilot-fixture-" + case
        matching = [(resource, span) for resource, span in records(storage, "traces")
                    if dimensions(span).get("bead.id") == bead
                    and dimensions(resource).get("service.version") == commit]
        if len(matching) < 3:
            return False

        matching = [span for _, span in matching]
        insist(len(matching) == 3, f"Unexpected span count for {case}")
        spans = {span["name"]: span for span in matching}
        insist(set(spans) == {"just.checkout-test", "talos.timing-fixture", "printer.mock-dispatch"},
               f"Unexpected span names for {case}")
        insist(all(span["traceId"] == result["trace_id"] for span in matching), f"Broken trace for {case}")
        root = spans["just.checkout-test"]
        printer = spans["printer.mock-dispatch"]
        insist(printer["parentSpanId"] == root["spanId"], f"Broken printer ancestry for {case}")
        phase = "error" if printer["status"]["code"] == 2 else "ok"
        insist(dimensions(root)["workflow.outcome"] == phase == result["outcome"], f"Wrong outcome for {case}")

        related = [(resource, log) for resource, log in records(storage, "logs")
                   if dimensions(log).get("bead.id") == bead]
        if len(related) < 2:
            return False
        for resource, log in related:
            insist(dimensions(resource)["service.version"] == commit, "Broken deployment correlation")
            phase = dimensions(log)["workflow.phase"]
            if phase == "printer":
                insist(log["traceId"] == root["traceId"] and log["spanId"] == printer["spanId"],
                       f"Broken printer log correlation for {case}")
            else:
                insist(phase == "supervisor" and "traceId" not in log, "Broken asynchronous log schema")
                insist("workflow.outcome" not in dimensions(log), "Invalid value survived in allowed key")

    expected = {
        "ha_fixture_online": {None: 1},
        "pilot.ha.supervisor.memory": {None: 32 * 1024**2},
        "pilot.usenet.queue.depth": {None: 2},
        "pilot.led.receiver.frames": {f"receiver-{i:02d}": 100 + i for i in range(1, 6)},
    }
    actual = {}
    for resource, metric in records(storage, "metrics"):
        name = metric["name"]
        insist(name in expected, f"Unexpected metric: {name}")
        if name != "ha_fixture_online":
            insist(dimensions(resource)["service.version"] == commit, "Broken metric version")
        actual.setdefault(name, {})
        for point in metric["gauge"]["dataPoints"]:
            receiver = dimensions(point).get("receiver")
            actual[name][receiver] = int(point.get("asInt", point.get("asDouble")))
    return actual == expected


def check(repo):
    collector_image, witness_image = images()
    for image in (collector_image, witness_image):
        podman("image", "exists", image)
    suffix = uuid4().hex[:8]
    witness = f"smarthome-otel-witness-{suffix}"
    collector = f"smarthome-otel-collector-{suffix}"
    created = []

    def create(name, network, memory, image, source, destination, *command):
        podman("create", "--name", name, "--network", network, "--memory", memory,
               "--tmpfs", "/tmp:size=8m,mode=1777", *CONTAINER_OPTIONS, image, *command)
        created.append(name)
        podman("cp", str(HERE / source), f"{name}:{destination}")
        podman("start", name)

    def send(case, fail=False, data=None):
        if data is None:
            data = timing_fixture(repo, fail)
        result = json.loads(podman("exec", "-i", witness, "python", "-B", "/fixture.py",
                                  case, commit, input=data))
        insist(result["outcome"] == ("error" if fail else "ok"), f"Workload outcome changed for {case}")
        status = 0 if case == "collector-outage" else 200
        insist(all(code == status for code in result["transport"].values()),
               f"Unexpected OTLP transport for {case}: {result['transport']}")
        return result

    def samples():
        return json.loads(podman("stats", "--no-stream", "--format", "json", witness, collector))

    def outage_attempts():
        data = podman("exec", witness, "sh", "-c", f"test ! -f {ATTEMPTS} || cat {ATTEMPTS}")
        return json.loads(data) if data else {}

    def verified_storage(traces):
        storage = read_storage(witness)
        return storage if verify_delivery(storage, commit, traces) else None

    commit = run(["git", "rev-parse", "HEAD"], cwd=repo).strip()
    try:
        create(witness, "none", "96m", witness_image, "fixture.py", "/fixture.py",
               "python", "-B", "/fixture.py", "witness")
        create(collector, f"container:{witness}", "192m", collector_image,
               "collector.yaml", "/collector.yaml", "--config", "/collector.yaml")
        route_file = podman("exec", witness, "cat", "/proc/net/route").splitlines()
        v6 = podman("exec", witness, "cat", "/proc/net/ipv6_route").splitlines()
        interfaces = podman("exec", witness, "ls", "/sys/class/net").splitlines()
        insist(len(route_file) == 1 and all(row.split()[-1] == "lo" for row in v6)
               and interfaces == ["lo"], "The pilot namespace has a route outside loopback")
        poll_until(lambda: podman("exec", witness, "python", "-c",
                                  "import socket; print(socket.socket().connect_ex((\"127.0.0.1\", 14318)))").strip() == "0")
        idle = samples()
        idle_bytes = len(read_storage(witness).encode())

        started = time.monotonic()
        successful = send("ok")
        healthy_seconds = time.monotonic() - started
        cases = {"ok": successful, "error": send("error", fail=True)}
        poll_until(lambda: verified_storage(cases))

        healthy_timing = timing_fixture(repo)
        for _ in range(12):
            send("load", data=healthy_timing)
        loaded = samples()

        podman("exec", witness, "touch", "/tmp/backend-offline")
        workload_started = time.monotonic()
        outage = send("backend-outage")
        backend_seconds = time.monotonic() - workload_started
        poll_until(lambda: outage_attempts().get("traces"), seconds=5)
        insist(outage["trace_id"] not in read_storage(witness), "Outage export received during rejection")
        podman("exec", witness, "rm", "/tmp/backend-offline")
        cases["backend-outage"] = outage
        storage = poll_until(lambda: verified_storage(cases))
        logs = subprocess.run(["podman", "logs", collector], check=True, text=True, capture_output=True, timeout=20)
        podman("exec", witness, "test", "!", "-e", str(UNSANITIZED))
        for marker in MARKERS:
            insist(marker not in storage + logs.stdout + logs.stderr,
                   "A seeded marker survived in an export, witness storage or Collector logs")

        podman("stop", "--time", "2", collector)
        started = time.monotonic()
        offline = send("collector-outage")
        collector_seconds = time.monotonic() - started

        print(json.dumps({
            "commit": commit,
            "runs": {**cases, "collector-outage": offline},
            "witness_bytes": {"idle": idle_bytes, "loaded": len(storage.encode())},
            "measurements": {"idle": idle, "loaded": loaded},
            "backend_rejected_exports": outage_attempts(),
            "workload_and_send_seconds": {
                "healthy": healthy_seconds,
                "backend_outage": backend_seconds,
                "collector_outage": collector_seconds,
            },
            "isolation": "IPv4 and IPv6 loopback only, no published ports",
        }, indent=2))
    finally:
        for name in reversed(created):
            podman("rm", "--force", name)


if __name__ == "__main__":
    if sys.argv[1] == "stage":
        for image in images():
            print(podman("pull", image).strip())
    else:
        try:
            check(Path(sys.argv[2]).resolve())
        except subprocess.CalledProcessError as error:
            raise SystemExit(error.stderr.strip() or str(error)) from error
