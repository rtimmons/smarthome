"""Exercise the stock SigNoz Community backend in a disposable loopback pilot."""

import hashlib
import json
import re
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path
from uuid import uuid4

from fixture import MARKERS
from runner import HERE, images, insist, podman, poll_until, run, timing_fixture

BACKEND = {
    "signoz": ("docker.io/signoz/signoz@"
               "sha256:81c11d3fdddcefcc6dd182e31d56e5792da0736f6e3f70bb4d11c8e52d34ef41"),
    "ingester": ("docker.io/signoz/signoz-otel-collector@"
                 "sha256:8f5c26d6761ea7352de62a04b5e5fd3f67f13155f76f97a34d61212a72cdffbd"),
    "clickhouse": ("docker.io/clickhouse/clickhouse-server@"
                   "sha256:0e357d893e6de02911780531651595fd9216983716cfc5f92628905056fcb5f5"),
    "keeper": ("docker.io/clickhouse/clickhouse-keeper@"
               "sha256:4a409fe0efb8dee94d82def57d83e4872f8d69e78c448af468ec0cee60e8e9fd"),
}
FOUNDRY = ("https://raw.githubusercontent.com/SigNoz/foundry/v0.5.0/"
           "docs/examples/docker/compose/pours/deployment/")
ASSETS = {
    "keeper-0.yaml": (
        FOUNDRY + "telemetrykeeper/clickhousekeeper/keeper-0.yaml",
        "de3e11f3dc9db3c5cdef9473d404c86341fe1277966df7b4372f5dd2be32b827",
    ),
    "clickhouse.yaml": (
        FOUNDRY + "telemetrystore/clickhouse/config-0-0.yaml",
        "17155c5eb0546bd6ec36d994624346a3015c1677c027205d92b8293537e19400",
    ),
    "functions.yaml": (
        FOUNDRY + "telemetrystore/clickhouse/functions.yaml",
        "2dda7e1b49e1392e1654dd697653f6b0ca404f14b5977f6b7fd1c2cde9919113",
    ),
    "ingester.yaml": (
        FOUNDRY + "ingester/ingester.yaml",
        "7160eba2520564127cfa40e548663bb001abf62e8997d923b5c99ed0c0a80e1d",
    ),
    "histogram.tar.gz": (
        "https://github.com/SigNoz/signoz/releases/download/histogram-quantile%2Fv0.0.1/"
        "histogram-quantile_linux_arm64.tar.gz",
        "e5605ebffa82a450ebbcdf6cf19dad546e1e40d52dbf3e03cfd2d2d5b7394211",
    ),
}
CH_DSN = "tcp://127.0.0.1:9000"
FIXTURE_METRICS = {
    ("ha_fixture_online", ""): 1,
    ("pilot.ha.supervisor.memory", ""): 32 * 1024**2,
    ("pilot.usenet.queue.depth", ""): 2,
    **{("pilot.led.receiver.frames", f"receiver-{i:02d}"): 100 + i for i in range(1, 6)},
}
RAW_TTL = {
    "signoz_traces.signoz_index_v3": "toDateTime(timestamp)",
    "signoz_logs.logs_v2": "toDateTime(timestamp / 1000000000)",
    "signoz_metrics.time_series_v4": "toDateTime(unix_milli / 1000)",
    "signoz_metrics.samples_v4": "toDateTime(unix_milli / 1000)",
}


def backend_images():
    insist(podman("info", "--format", "{{.Host.Arch}}").strip() == "arm64",
           "The stock SigNoz benchmark has reviewed ARM64 pins")
    edge, fixture = images()
    return {**BACKEND, "edge": edge, "fixture": fixture}


def validate_asset(path):
    expected = ASSETS[path.name][1]
    insist(hashlib.sha256(path.read_bytes()).hexdigest() == expected, f"Unexpected bytes in {path.name}")


def stage(directory):
    refs = backend_images()
    directory.mkdir(parents=True, exist_ok=True)
    for path, (url, _) in ASSETS.items():
        with tempfile.TemporaryDirectory(dir=directory) as temporary:
            candidate = Path(temporary) / path
            run(["curl", "-fsSL", "--max-time", "20", "--max-filesize", "2097152",
                 "--output", str(candidate), url])
            validate_asset(candidate)
            candidate.replace(directory / path)
    for image in refs.values():
        print(podman("pull", image).strip())


def local_configs(staged, local):
    for name in ASSETS:
        validate_asset(staged / name)
    for name in ("keeper-0.yaml", "clickhouse.yaml", "functions.yaml", "ingester.yaml"):
        config = (staged / name).read_text()
        for hostname in ("signoz-telemetrykeeper-clickhousekeeper-0",
                         "signoz-telemetrystore-clickhouse-0-0", "0.0.0.0"):
            config = config.replace(hostname, "127.0.0.1")
        if name == "clickhouse.yaml":
            config = config.replace("path: config-0-0.yaml", "path: clickhouse.yaml")
            config += (
                "\nbackground_schedule_pool_size: 16\nbackground_buffer_flush_schedule_pool_size: 4\n"
                "background_message_broker_schedule_pool_size: 4\nbackground_distributed_schedule_pool_size: 4\n"
                "max_thread_pool_size: 160\nmax_server_memory_usage: 536870912\n"
                "mark_cache_size: 67108864\nuncompressed_cache_size: 16777216\n"
            )
        (local / name).write_text(config)
    with tarfile.open(staged / "histogram.tar.gz") as package:
        with package.extractfile("histogram-quantile") as executable:
            helper = local / "histogramQuantile"
            helper.write_bytes(executable.read())
            helper.chmod(0o755)
    collector = (HERE / "collector.yaml").read_text()
    (local / "edge.yaml").write_text(collector.replace(
        "endpoint: http://127.0.0.1:14319", "endpoint: http://127.0.0.1:4318"
    ))


class StockPilot:
    def __init__(self, local, refs):
        self.local = local
        self.refs = refs
        self.prefix = f"smarthome-otel-stock-{uuid4().hex[:8]}"
        self.containers = []
        self.volumes = []

    def name(self, key):
        return f"{self.prefix}-{key}"

    def background(self, key, memory, *command, image=None, options=(), mounts=(), files=(), attach=False):
        network = f"container:{self.name('fixture')}" if key not in ("fixture", "assets") else "none"
        mount_options = []
        for volume, target in mounts:
            mount_options.extend(("-v", f"{self.name(volume)}:{target}"))
        podman("create", "--name", self.name(key), "--network", network, "--pull", "never",
               "--memory", memory, "--cpus", "1", "--pids-limit", "192", "--http-proxy=false",
               "--security-opt", "no-new-privileges", "--log-opt", "max-size=2m",
               *options, *mount_options, self.refs[image or key], *command)
        self.containers.append(key)
        for source, target in files:
            podman("cp", str(source), f"{self.name(key)}:{target}")
        start = ["start", "--attach"] if attach else ["start"]
        podman(*start, self.name(key))

    def exec(self, key, *args, **options):
        return podman("exec", self.name(key), *args, **options)

    def reserve(self):
        memory = self.exec("fixture", "cat", "/proc/meminfo")
        available = int(next(line.split()[1] for line in memory.splitlines() if line.startswith("MemAvailable:")))
        insist(available >= 1280 * 1024, f"Shared container-machine headroom fell below 1280 MiB ({available//1024} MiB)")

    def ready(self, port, path="", seconds=25):
        def listening():
            self.reserve()
            check = (
                f"import urllib.request; urllib.request.urlopen('http://127.0.0.1:{port}/{path}', timeout=.5)"
                if path else f"import socket; socket.create_connection(('127.0.0.1',{port}),.5).close()"
            )
            result = subprocess.run(["podman", "exec", self.name("fixture"), "python", "-c", check],
                                    capture_output=True, timeout=3)
            return result.returncode == 0

        poll_until(listening, seconds=seconds)

    def start(self):
        for role in ("keeper", "clickhouse", "signoz"):
            podman("volume", "create", self.name(role))
            self.volumes.append(role)
        self.background("fixture", "96m", "python", "-B", "/fixture.py", "witness",
                        options=("--read-only",), files=((HERE / "fixture.py", "/fixture.py"),))
        insist(self.exec("fixture", "ls", "/sys/class/net").strip() == "lo"
               and len(self.exec("fixture", "cat", "/proc/net/route").splitlines()) == 1,
               "Pilot network isolation failed")
        insist(all(line.split()[-1] == "lo" for line in
                   self.exec("fixture", "cat", "/proc/net/ipv6_route").splitlines()),
               "Pilot has a non-loopback IPv6 route")
        self.reserve()
        disk_kib = int(self.exec("fixture", "df", "-Pk", "/").splitlines()[-1].split()[3])
        insist(disk_kib >= 8 * 1024**2, "The Podman machine needs at least 8 GiB free for this run")
        self.background("keeper", "128m", "--config-file=/etc/clickhouse-keeper/keeper.yaml",
                        options=("--entrypoint", "/usr/bin/clickhouse-keeper"),
                        mounts=(("keeper", "/var/lib/clickhouse-keeper"),),
                        files=((self.local / "keeper-0.yaml", "/etc/clickhouse-keeper/keeper.yaml"),))
        self.ready(9181)
        self.background("assets", "64m", "sh", "-ec",
                        "mkdir -p /data/user_scripts && cp /opt/histogramQuantile /data/user_scripts/histogramQuantile",
                        image="fixture", mounts=(("clickhouse", "/data"),), attach=True,
                        files=((self.local / "histogramQuantile", "/opt/histogramQuantile"),))
        self.background("clickhouse", "768m", "--config-file=/etc/clickhouse-server/clickhouse.yaml",
                        options=("--entrypoint", "/usr/bin/clickhouse-server"),
                        mounts=(("clickhouse", "/var/lib/clickhouse"),),
                        files=((self.local / "clickhouse.yaml", "/etc/clickhouse-server/clickhouse.yaml"),
                               (self.local / "functions.yaml", "/etc/clickhouse-server/functions.yaml")))
        self.ready(8123, "ping")
        self.background("migrator", "256m", "-ec",
                        " && ".join(f"/signoz-otel-collector migrate {step}" for step in
                                    ("ready", "bootstrap", "sync up", "async up")),
                        image="ingester",
                        options=("--entrypoint", "/bin/sh", "--env",
                                 f"SIGNOZ_OTEL_COLLECTOR_CLICKHOUSE_DSN={CH_DSN}"))

        def migrated():
            self.reserve()
            state = podman("inspect", "--format", "{{.State.Status}} {{.State.ExitCode}}", self.name("migrator"))
            if state.startswith("exited"):
                insist(state.strip() == "exited 0", f"SigNoz migrations failed ({state.strip()})")
                return True
            return False

        poll_until(migrated, seconds=90)
        self.background("signoz", "384m", options=(
            "--env", "SIGNOZ_SQLSTORE_PROVIDER=sqlite", "--env", "SIGNOZ_STATSREPORTER_ENABLED=false",
            "--env", f"SIGNOZ_TELEMETRYSTORE_CLICKHOUSE_DSN={CH_DSN}", "--env", "GOMEMLIMIT=300MiB",
        ), mounts=(("signoz", "/var/lib/signoz"),))
        self.ready(8080, "api/v1/health")
        self.background("ingester", "320m", "--config=/etc/ingester.yaml",
                        options=("--env", "GOMEMLIMIT=240MiB", "--env", "LOW_CARDINAL_EXCEPTION_GROUPING=false",
                                 "--env", f"SIGNOZ_OTEL_COLLECTOR_CLICKHOUSE_DSN={CH_DSN}"),
                        files=((self.local / "ingester.yaml", "/etc/ingester.yaml"),))
        self.ready(4318)

    def connect_edge(self):
        self.background("edge", "192m", "--config=/collector.yaml", options=("--read-only",),
                        files=((self.local / "edge.yaml", "/collector.yaml"),))
        self.ready(14318)

    def measure(self, edge_loaded=False):
        components = ["keeper", "clickhouse", "signoz", "ingester"]
        if edge_loaded:
            components.extend(("edge", "fixture"))
        stats = json.loads(podman("stats", "--no-stream", "--format", "json",
                                  *(self.name(role) for role in components)))
        directories = {
            "keeper": "/var/lib/clickhouse-keeper",
            "clickhouse": "/var/lib/clickhouse",
            "signoz": "/var/lib/signoz",
        }
        return {
            "containers": {item["name"].removeprefix(self.prefix + "-"): item["mem_usage"] for item in stats},
            "storage_kib": {role: int(self.exec(role, "du", "-sk", directory).split()[0])
                            for role, directory in directories.items()},
        }

    def send(self, case, commit, timing):
        result = json.loads(podman("exec", "-i", self.name("fixture"), "python", "-B", "/fixture.py",
                                   case, commit, input=timing))
        insist(set(result["transport"].values()) == {200}, f"Edge Collector rejected {case}")
        insist(re.fullmatch(r"[0-9a-f]{32}", result["trace_id"]), "Malformed synthetic trace ID")
        insist(result["outcome"] == ("error" if case == "error" else "ok"), f"Unexpected {case} outcome")
        return result

    def query(self, sql):
        return self.exec("clickhouse", "clickhouse-client", "--multiquery", "--query", sql)

    def cleanup(self):
        for target, keys in ((("rm", "--force"), self.containers), (("volume", "rm"), self.volumes)):
            for key in reversed(keys):
                try:
                    podman(*target, self.name(key))
                except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
                    print(f"Could not remove pilot resource {self.name(key)}", file=sys.stderr)


def rows(data):
    return [json.loads(line) for line in data.splitlines()]


def verify_stock(pilot, commit, cases):
    raw = {table: pilot.query(f"SELECT * FROM {table} FORMAT JSONEachRow") for table in RAW_TTL}
    log_resource = pilot.query("SELECT * FROM signoz_logs.logs_v2_resource FORMAT JSONEachRow")
    text = "".join(raw.values()) + log_resource
    for role in ("edge", "ingester"):
        output = subprocess.run(["podman", "logs", pilot.name(role)], check=True, text=True,
                                capture_output=True, timeout=20)
        text += output.stdout + output.stderr
    insist(not any(marker in text for marker in MARKERS), "A seeded marker reached stock backend storage or output")

    spans = rows(raw["signoz_traces.signoz_index_v3"])
    events = rows(raw["signoz_logs.logs_v2"])
    for case, result in cases.items():
        trace = result["trace_id"]
        bead = "pilot-fixture-" + case
        related = [span for span in spans if span["trace_id"] == trace
                   and span["attributes_string"].get("bead.id") == bead
                   and span["resources_string"].get("service.version") == commit]
        by_name = {span["name"]: span for span in related}
        insist(len(related) == 3 and set(by_name) == {
            "just.checkout-test", "talos.timing-fixture", "printer.mock-dispatch"
        }, f"Three correlated spans did not persist for {case}")
        root, printer = by_name["just.checkout-test"], by_name["printer.mock-dispatch"]
        insist(printer["parent_span_id"] == root["span_id"]
               and printer["attributes_string"]["workflow.outcome"] == result["outcome"],
               f"Printer ancestry or outcome mismatch for {case}")
        logs = [event for event in events if event["attributes_string"].get("bead.id") == bead]
        insist(len(logs) == 2 and any(event["span_id"] == printer["span_id"] and event["trace_id"] == trace
                                     for event in logs), f"Stock backend lost the printer log for {case}")
        insist(any(event["attributes_string"].get("workflow.phase") == "supervisor" and not event["trace_id"]
                   and event["resources_string"].get("service.version") == commit for event in logs),
               f"Stock backend lost the asynchronous Supervisor log for {case}")

    series = {(row["metric_name"], row["fingerprint"]): row.get("attrs", {}).get("receiver", "")
              for row in rows(raw["signoz_metrics.time_series_v4"])}
    chart_data = []
    for sample in rows(raw["signoz_metrics.samples_v4"]):
        metric = sample["metric_name"]
        receiver = series.get((metric, sample["fingerprint"]))
        if (metric, receiver) in FIXTURE_METRICS:
            chart_data.append({"metric": metric, "receiver": receiver,
                               "unix_ms": int(sample["unix_milli"]), "value": sample["value"]})
    observed = {(sample["metric"], sample["receiver"]): sample["value"] for sample in chart_data}
    insist(observed == FIXTURE_METRICS, "Stock backend fixture series or values differ")
    return chart_data


def check(staged, repo):
    refs = backend_images()
    for image in refs.values():
        podman("image", "exists", image)
    commit = run(["git", "rev-parse", "HEAD"], cwd=repo).strip()
    with tempfile.TemporaryDirectory(prefix="smarthome-signoz-") as directory:
        local = Path(directory)
        local_configs(staged, local)
        pilot = StockPilot(local, refs)
        try:
            pilot.start()
            idle = pilot.measure()
            pilot.connect_edge()
            timing = timing_fixture(repo)
            cases = {"ok": pilot.send("ok", commit, timing),
                     "error": pilot.send("error", commit, timing_fixture(repo, deliberately_fail=True))}
            for _ in range(12):
                pilot.reserve()
                pilot.send("load", commit, timing)
            poll_until(lambda: int(pilot.query("SELECT count() FROM signoz_traces.signoz_index_v3")) >= 42,
                       seconds=25)
            loaded = pilot.measure(edge_loaded=True)

            podman("stop", "--time", "1", pilot.name("ingester"))
            started = time.monotonic()
            try:
                outage_timing = timing_fixture(repo)
                since = str(int(time.time()))
                cases["backend-outage"] = pilot.send("backend-outage", commit, outage_timing)

                def refused():
                    logs = subprocess.run(["podman", "logs", "--since", since, pilot.name("edge")],
                                          check=True, text=True, capture_output=True, timeout=3)
                    return any('"otelcol.signal": "traces"' in entry and "connection refused" in entry
                               for entry in (logs.stdout + logs.stderr).splitlines())

                poll_until(refused, seconds=4)
            finally:
                podman("start", pilot.name("ingester"))
            outage_seconds = time.monotonic() - started
            pilot.ready(4318, seconds=10)
            outage_id = cases["backend-outage"]["trace_id"]
            poll_until(lambda: pilot.query(
                f"SELECT count() FROM signoz_traces.signoz_index_v3 WHERE trace_id='{outage_id}'"
            ).strip() == "3", seconds=25)
            pilot.reserve()
            metrics = verify_stock(pilot, commit, cases)
            final_storage = pilot.measure(edge_loaded=True)["storage_kib"]
            insist(sum(final_storage.values()) <= 512 * 1024, "Pilot volumes exceeded 512 MiB")
            changes = "; ".join(f"ALTER TABLE {table} MODIFY TTL {timestamp} + INTERVAL 1 DAY"
                                for table, timestamp in RAW_TTL.items())
            pilot.query("SET materialize_ttl_after_modify=0; " + changes)
            for table in RAW_TTL:
                insist("toIntervalDay(1)" in pilot.query("SHOW CREATE TABLE " + table),
                       f"One-day raw retention was not applied to {table}")
            print(json.dumps({
                "commit": commit, "runs": cases, "metrics": metrics,
                "idle": idle, "loaded": loaded, "final_storage_kib": final_storage,
                "workload_and_retry_seconds": outage_seconds,
                "raw_signal_ttl_days": 1,
                "isolation": "IPv4 and IPv6 loopback only, no published ports",
            }, indent=2))
        finally:
            pilot.cleanup()


if __name__ == "__main__":
    if sys.argv[1] == "stage":
        stage(Path(sys.argv[2]).resolve())
    else:
        try:
            check(Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve())
        except subprocess.CalledProcessError as error:
            raise SystemExit(error.stderr.strip() or str(error)) from error
