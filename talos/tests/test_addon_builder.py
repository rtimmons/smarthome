from __future__ import annotations

import json
import subprocess

from rich.console import Console

from talos import addon_builder
from talos.timing import DeployTimer
import pytest


def test_discover_addons_finds_known_services():
    addons = addon_builder.discover_addons()
    # Expect our core add-ons to be present; this guards against path mistakes.
    for name in ("grid-dashboard", "sonos-api", "mongodb", "printer"):
        assert name in addons


def test_build_context_reads_runtime_versions():
    addons = addon_builder.discover_addons()
    first = next(iter(addons.keys()))
    ctx = addon_builder.build_context(first, addons)
    addon = ctx["addon"]
    assert "node_version" in addon and addon["node_version"]
    assert "python_version" in addon and addon["python_version"]


@pytest.mark.parametrize("invalid", ["NET_ADMIN", [True], ["NET_ADMIN\nfull_access: true"]])
def test_capabilities_reject_invalid_manifest_values(invalid):
    addons = addon_builder.discover_addons()
    addons["directory"] = {**addons["directory"], "privileged": invalid}
    with pytest.raises(Exception, match="Invalid privileged"):
        addon_builder.build_context("directory", addons)


def test_directory_keeps_host_network_isolation_and_only_network_capability():
    context = addon_builder.build_context("directory", addon_builder.discover_addons())
    assert context["addon"]["host_network"] is False
    assert context["addon"]["privileged"] == ["NET_ADMIN"]
    rendered = addon_builder.render_template(addon_builder.jinja_env(), "config.yaml.j2", context)
    assert "NET_ADMIN" in rendered
    assert "full_access" not in rendered


def test_build_context_supports_per_addon_node_version():
    addons = addon_builder.discover_addons()
    ctx = addon_builder.build_context("node-sonos-http-api", addons)
    assert ctx["addon"]["node_version"] == "22.24.0"
    assert ctx["addon"]["node_major"] == "22"


def test_generated_mongodb_configuration_is_system_cold_backup():
    addons = addon_builder.discover_addons()
    context = addon_builder.build_context("mongodb", addons)
    rendered = addon_builder.render_template(
        addon_builder.jinja_env(), "config.yaml.j2", context
    )
    assert "startup: system" in rendered
    assert "backup: cold" in rendered


def test_generated_configuration_supports_backup_hooks_and_excludes():
    addons = addon_builder.discover_addons()
    addons["printer"] = {
        **addons["printer"],
        "backup": "hot",
        "backup_pre": "echo pre",
        "backup_post": "echo post",
        "backup_exclude": ["cache", "tmp/*"],
    }
    context = addon_builder.build_context("printer", addons)
    rendered = addon_builder.render_template(
        addon_builder.jinja_env(), "config.yaml.j2", context
    )
    assert "backup: hot" in rendered
    assert 'backup_pre: "echo pre"' in rendered
    assert 'backup_post: "echo post"' in rendered
    assert "- cache" in rendered
    assert "- tmp/*" in rendered


def test_cold_backup_rejects_hot_backup_hooks():
    addons = addon_builder.discover_addons()
    addons["mongodb"] = {**addons["mongodb"], "backup_pre": "unsafe"}
    with pytest.raises(Exception, match="cannot combine"):
        addon_builder.build_context("mongodb", addons)


def test_mongodb_has_versioned_cold_backup_metadata():
    context = addon_builder.build_context("mongodb", addon_builder.discover_addons())

    assert context["addon"]["version"] == "0.0.1"
    assert context["addon"]["startup"] == "system"
    assert context["addon"]["backup"] == "cold"


def test_remote_deploy_script_uses_quiet_wrapper_without_fixed_reload_sleep():
    script = addon_builder.render_remote_deploy_script(
        slug="grid_dashboard",
        remote_tar="/root/grid_dashboard.tar.gz",
        remote_addon_dir="/addons/grid_dashboard",
        remote_addons_dir="/addons",
        verbose=False,
        health_port=3000,
        health_path="/",
    )

    assert 'VERBOSE="false"' in script
    assert 'run_metric "remote.reload" reload_addons' in script
    assert 'run_metric "remote.stop" run_quiet ha apps stop' in script
    assert 'run_metric "remote.rebuild" run_quiet ha apps rebuild' in script
    assert "__TALOS_METRIC__" in script
    assert 'ha --raw-json apps info "$ADDON_ID"' in script
    assert 'http://supervisor/addons/"$ADDON_ID"/options' in script
    assert "HEALTH_PORT=3000" in script
    assert "HEALTH_PATH=/" in script
    assert "READINESS_ATTEMPTS=60" in script
    assert 'run_metric "remote.state" wait_for_started' in script
    assert 'run_metric "remote.readiness" wait_for_readiness' in script
    assert ".data.ip_address" in script
    assert '"http://${curl_host}:${HEALTH_PORT}${HEALTH_PATH}"' in script
    assert 'nc -z -w 2 "$addon_ip" "$HEALTH_PORT"' in script
    assert '${HEALTH_PATH}" 2>/dev/null' in script
    assert "127.0.0.1" not in script
    assert "Readiness probe exhausted retries at $LAST_HEALTH_TARGET" in script
    assert "sleep 2" not in script
    assert "need_port_mapping" not in script


def test_remote_metrics_are_recorded_and_hidden():
    timer = DeployTimer(Console(), enabled=True)
    visible = addon_builder._record_remote_metrics(
        "before\n__TALOS_METRIC__\tremote.stop\t1000\t1250\tok\nafter\n",
        "grid-dashboard",
        timer,
    )

    assert visible == "before\nafter"
    assert timer.events[0]["name"] == "addon.remote.stop"
    assert timer.events[0]["seconds"] == 0.25
    assert timer.events[0]["addon"] == "grid-dashboard"


@pytest.mark.parametrize("busy_attempts,reload_status,expected", [(120, 0, 0), (120, 9, 9), (300, 0, 1)])
def test_reload_lock_waits_for_parallel_workers_and_preserves_failure(busy_attempts, reload_status, expected):
    script = addon_builder.render_remote_deploy_script(
        slug="fixture", remote_tar="/tmp/fixture.tar.gz",
        remote_addon_dir="/addons/fixture", remote_addons_dir="/addons", verbose=False,
    )
    body = script.split("reload_addons() {\n", 1)[1].split("\n}\n", 1)[0]
    # Exercise the generated shell without touching a live lock or sleeping.
    harness = '''
attempts=0
released=false
RELOAD_LOCK_HELD=false
mkdir() { attempts=$((attempts + 1)); [ "$attempts" -gt "$1_BUSY" ]; }
rmdir() { released=true; }
sleep() { [ "$1" = 1 ]; }
run_quiet() { [ "$*" = "ha store reload" ] || exit 99; return "$RELOAD_STATUS"; }
log_error() { echo "$1" >&2; }
'''.replace('"$1_BUSY"', str(busy_attempts)).replace('"$RELOAD_STATUS"', str(reload_status))
    harness += 'reload_addons() {\n' + body + '\n}\n'
    harness += 'reload_addons; result=$?; echo "$attempts $released $RELOAD_LOCK_HELD"; exit "$result"\n'
    result = subprocess.run(["bash", "-c", harness], capture_output=True, text=True)
    assert result.returncode == expected
    if busy_attempts == 300:
        assert result.stdout.strip() == "300 false false"
        assert "Timed out waiting" in result.stderr
    else:
        assert result.stdout.strip() == "121 true false"


@pytest.mark.parametrize(
    ("mounts", "expected"),
    [
        (["/addons", "/local_apps"], "/local_apps"),
        (["/local_apps"], "/local_apps"),
        (["/addons"], "/addons"),
        (["/", "/config"], None),
    ],
)
def test_remote_deploy_requires_the_real_supervisor_source_mount(tmp_path, mounts, expected):
    script = addon_builder.render_remote_deploy_script(
        slug="grid_dashboard",
        remote_tar="/root/grid_dashboard.tar.gz",
        remote_addon_dir="/addons/grid_dashboard",
        remote_addons_dir="/addons",
        verbose=False,
    )
    mountinfo = tmp_path / "mountinfo"
    mountinfo.write_text("".join(
        f"1 0 8:8 /source {mount} rw - ext4 /dev/sda8 rw\n" for mount in mounts
    ))
    body = script.split("resolve_addons_dir() {\n", 1)[1].split("\n}\n", 1)[0]
    result = subprocess.run(
        ["bash", "-c", 'resolve_addons_dir() {\n' + body + '\n}\nresolve_addons_dir "$1"', "test", str(mountinfo)],
        capture_output=True, text=True,
    )
    if expected is None:
        assert result.returncode != 0
        assert not result.stdout
    else:
        assert result.returncode == 0
        assert result.stdout.strip() == expected
    assert script.index('REMOTE_ADDONS_DIR="$(resolve_addons_dir)"') < script.index('log_info "Stopping add-on')
    assert 'REMOTE_ADDON_DIR="${REMOTE_ADDONS_DIR}/${ADDON_SLUG}"' in script
    assert 'tar -xzf "$REMOTE_TAR" -C "$REMOTE_ADDONS_DIR"' in script


def test_generated_dockerfile_caches_dependencies_before_source():
    addons = addon_builder.discover_addons()
    context = addon_builder.build_context("grid-dashboard", addons)
    dockerfile = addon_builder.render_template(
        addon_builder.jinja_env(), "Dockerfile.j2", context
    )

    dependency_copy = "COPY app/package.json app/package-lock.json"
    source_copy = "COPY app/ /opt/grid-dashboard/app/"
    assert dockerfile.index(dependency_copy) < dockerfile.index("RUN npm ci")
    assert dockerfile.index("RUN npm ci") < dockerfile.index(source_copy)


def test_git_cloned_addons_require_an_immutable_ref_and_frozen_install():
    addons = addon_builder.discover_addons()
    context = addon_builder.build_context("node-sonos-http-api", addons)
    dockerfile = addon_builder.render_template(
        addon_builder.jinja_env(), "Dockerfile.j2", context
    )

    ref = "3776f0ee2261c924c7b7204de121a38100a08ca7"
    assert context["addon"]["git_clone"]["ref"] == ref
    assert f"git checkout --detach {ref}" in dockerfile
    assert 'test "$(git rev-parse HEAD)" =' in dockerfile
    assert "npm ci --omit=dev" in dockerfile
    assert "npm install --production" not in dockerfile
    assert dockerfile.index("dependency-lock/package-lock.json") < dockerfile.index(
        "npm ci --omit=dev"
    )
    assert dockerfile.index("/overlay/.") < dockerfile.index("npm ci --omit=dev")
    assert dockerfile.index("patch -p1") < dockerfile.index("npm ci --omit=dev")


def test_sonos_security_overlay_checks_every_runtime_import_after_install():
    repo_root = addon_builder.REPO_ROOT
    package = json.loads(
        (repo_root / "node-sonos-http-api/dependency-lock/package.json").read_text()
    )
    security_patch = (
        repo_root / "node-sonos-http-api/patches/dependency-security.patch"
    ).read_text()
    scanner = (
        repo_root
        / "node-sonos-http-api/overlay/tools/check-runtime-dependencies.js"
    ).read_text()

    assert package["scripts"]["postinstall"] == (
        "node tools/check-runtime-dependencies.js"
    )
    assert "diff --git a/lib/actions/siriusXM.js" in security_patch
    assert "-const request = require('request-promise');" in security_patch
    assert "require.resolve(specifier" in scanner
    assert "process.exit(1)" in scanner


def test_mongodb_image_matches_the_persisted_8_2_feature_compatibility_line():
    dockerfile = (addon_builder.REPO_ROOT / "mongodb/Dockerfile").read_text()

    assert dockerfile.startswith(
        "# MongoDB Community Edition 8.x for Home Assistant\nFROM mongo:8.2.12\n"
    )


def test_git_cloned_addons_reject_moving_refs():
    addons = addon_builder.discover_addons()
    addons["node-sonos-http-api"] = {
        **addons["node-sonos-http-api"],
        "git_clone": {
            **addons["node-sonos-http-api"]["git_clone"],
            "ref": "master",
        },
    }

    with pytest.raises(Exception, match="40-character commit SHA"):
        addon_builder.build_context("node-sonos-http-api", addons)


def test_python_context_exposes_runtime_and_build_dependencies():
    addons = addon_builder.discover_addons()
    context = addon_builder.build_context("printer", addons)

    assert "flask" in context["addon"]["python_dependencies"]
    assert "hatchling" in context["addon"]["python_build_dependencies"]
    assert context["addon"]["deploy_health_path"] == "/health/mongo"


def test_sonos_deploy_readiness_uses_operational_topology():
    context = addon_builder.build_context("sonos-api", addon_builder.discover_addons())

    assert context["addon"]["deploy_health_path"] == "/sonos/zones"


def test_python_dependencies_are_exported_from_uv_lock_with_hashes(tmp_path):
    addons = addon_builder.discover_addons()
    context = addon_builder.build_context("printer", addons)

    addon_builder.export_python_requirements(context["addon"], tmp_path)

    requirements = (tmp_path / "requirements.lock").read_text(encoding="utf-8")
    build_requirements = (tmp_path / "build-requirements.lock").read_text(
        encoding="utf-8"
    )
    assert "flask==" in requirements
    assert "pillow==12.3.0" in requirements
    assert "pytest==" not in requirements
    assert "--hash=sha256:" in requirements
    assert "hatchling==" in build_requirements
    assert "wheel==" in build_requirements
    assert "--hash=sha256:" in build_requirements


def test_python_dockerfile_installs_hash_locked_application_dependencies():
    addons = addon_builder.discover_addons()
    context = addon_builder.build_context("printer", addons)
    dockerfile = addon_builder.render_template(
        addon_builder.jinja_env(), "Dockerfile.j2", context
    )

    assert "COPY app/requirements.lock app/build-requirements.lock" in dockerfile
    assert "pip install --no-cache-dir --require-hashes --no-deps" in dockerfile
    assert "--no-build-isolation -r /tmp/app-metadata/requirements.lock" in dockerfile
    assert 'ENV PYTHONPATH="/opt/printer/app/src"' in dockerfile
    python_version = (addon_builder.REPO_ROOT / ".python-version").read_text().strip()
    assert f"FROM python:{python_version}-alpine" in dockerfile
    assert "pip install --no-cache-dir --upgrade" not in dockerfile


def test_slow_stopping_node_addons_exec_the_service_as_pid_one():
    grid_run = (addon_builder.REPO_ROOT / "grid-dashboard/ExpressServer/run.sh").read_text()
    sonos_run = (addon_builder.REPO_ROOT / "sonos-api/run.sh").read_text()

    assert "exec ./node_modules/.bin/tsx src/server/index.ts" in grid_run
    assert "exec node dist/server/index.js" in sonos_run
    assert "npm start" not in grid_run
    assert "npm start" not in sonos_run


def test_sonos_custom_launcher_defaults_to_home_assistant():
    sonos_run = (addon_builder.REPO_ROOT / "sonos-api/run.sh").read_text()

    assert "config_get 'backend_mode'" in sonos_run
    assert 'SONOS_BACKEND_MODE="home_assistant"' in sonos_run
    assert "node|shadow|home_assistant" in sonos_run
    assert "export SONOS_BACKEND_MODE" in sonos_run


def test_disabled_addon_is_packaged_for_manual_boot_without_watchdog():
    context = addon_builder.build_context("node-sonos-http-api", addon_builder.discover_addons())
    assert context["addon"]["disabled"] is True
    rendered = addon_builder.render_template(addon_builder.jinja_env(), "config.yaml.j2", context)
    assert "boot: manual" in rendered
    assert "watchdog:" not in rendered


def test_disabled_deployment_exits_before_start_and_fails_closed_without_token():
    import subprocess

    script = addon_builder.render_remote_deploy_script(
        "node_sonos_http_api", "/tmp/node.tar.gz", "/addons/node", "/addons", False,
        disabled=True,
    )
    branch = script[script.index('# A retained disabled'):script.index('log_info "Installing/rebuilding')]
    prelude = '''set -euo pipefail
DISABLED=true
ADDON_ID=local_node_sonos_http_api
read_addon_info() { echo '{"data":{"boot":"manual","watchdog":false,"state":"stopped"}}'; }
curl() { echo '{"result":"ok"}'; }
ha() { echo "stop:$*"; }
run_quiet() { "$@"; }
log_info() { :; }
'''
    success = subprocess.run(["bash", "-c", prelude + 'SUPERVISOR_TOKEN=test\n' + branch + 'echo UNEXPECTED_START'], capture_output=True, text=True)
    assert success.returncode == 0, success.stderr
    assert "apps stop local_node_sonos_http_api" in success.stdout
    assert "UNEXPECTED_START" not in success.stdout
    failure = subprocess.run(["bash", "-c", prelude + 'unset SUPERVISOR_TOKEN\n' + branch + 'echo UNEXPECTED_START'], capture_output=True, text=True)
    assert failure.returncode != 0
    assert "UNEXPECTED_START" not in failure.stdout
