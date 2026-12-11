"""Exercise the real Newark preview entrypoint with offline transports."""

import json
import os
from pathlib import Path
import shlex
import shutil
import socket
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/sites"))
from test_entrypoints import ROOT, EntrypointFixture


REMOTE_CONFIG = "root@hass.home.arpa:/config/"
RELEASE = "2026.12.1"
SECRET = "fixture-private-value"
PACKAGE = Path("packages/nas_backup_health.yaml")


def fixture_tool(tool, arguments):
    fixture = Path(os.environ["FIXTURE_ROOT"])
    live = fixture / "live-config"
    mode = os.environ["PREVIEW_FIXTURE_MODE"]
    with Path(os.environ["FIXTURE_EVENTS"]).open("a") as stream:
        stream.write(json.dumps({"tool": tool, "args": arguments}) + "\n")

    if tool == "ssh":
        assert arguments[-2:] == ["root@hass.home.arpa", "ha core info --raw-json"]
        assert arguments[arguments.index("-i") + 1] == os.environ["PREVIEW_FIXTURE_IDENTITY"]
        print(json.dumps({"data": {"version": RELEASE}}))
    elif tool == "npm":
        assert arguments == ["run", "generate"]
        generated = Path("../generated")
        generated.mkdir(exist_ok=True)
        (generated / "scenes.yaml").write_text("[]\n")
        (generated / "scripts.yaml").write_text("synthetic_script:\n  sequence: []\n")
    elif tool == "rsync":
        if "-e" in arguments:
            shell = arguments.index("-e")
            del arguments[shell : shell + 2]
        source_index, destination_index = [
            i for i, argument in enumerate(arguments) if not argument.startswith("-")
        ]
        if arguments[destination_index] == REMOTE_CONFIG:
            assert "-anic" in arguments or ("--dry-run" in arguments and "--checksum" in arguments)
            if mode == "record-candidate":
                shutil.copytree(arguments[source_index], fixture / "validated-candidate")
            arguments[destination_index] = str(live) + "/"
        if arguments[source_index] == REMOTE_CONFIG:
            if mode == "transfer-failure":
                (Path(arguments[destination_index]) / "partial").write_text(SECRET)
                sys.exit("Synthetic partial transfer")
            arguments[source_index] = str(live) + "/"
        assert not any(":" in arguments[i] for i in (source_index, destination_index))
        executable = os.environ["PREVIEW_FIXTURE_RSYNC"]
        os.execv(executable, [executable, *arguments])
    elif tool in {"podman", "docker"}:
        provider_socket = os.environ["PREVIEW_FIXTURE_SOCKET"]
        if tool == "podman" and arguments[:2] == ["--remote=false", "info"]:
            print("true" if mode == "remote-podman" else "false")
            return
        if tool == "podman" and arguments[:2] == ["machine", "info"]:
            print("preview-fixture")
            return
        if tool == "podman" and arguments[:2] == ["machine", "inspect"]:
            assert arguments[-1] == "preview-fixture"
            print(provider_socket)
            return
        if tool == "docker" and arguments[:2] == ["context", "inspect"]:
            print("ssh://other.example.invalid" if mode == "remote-docker"
                  else f"unix://{provider_socket}")
            return
        endpoint = "--url" if tool == "podman" else "--host"
        if mode == "native-podman":
            assert arguments[:2] == ["--remote=false", "run"]
        else:
            assert arguments[:3] == [endpoint, f"unix://{provider_socket}", "run"]
        stage_mount = arguments[arguments.index("--volume") + 1]
        stage_path, destination, access = stage_mount.rsplit(":", 2)
        staged = Path(stage_path)
        assert destination == "/config" and access == "ro"
        assert staged.parent.parent == fixture / "tmp"
        assert staged.parent.stat().st_mode & 0o077 == 0
        assert arguments.count("--volume") == 1
        assert arguments[arguments.index("--network") + 1] == "none"
        assert "--rm" in arguments and "no-new-privileges" in arguments
        assert f"ghcr.io/home-assistant/home-assistant:{RELEASE}" in arguments
        assert "check_config" in arguments[-2]
        assert "synthetic_script:" in (staged / "scripts.yaml").read_text()
        assert SECRET in (staged / "secrets.yaml").read_text()
        assert (staged / ".storage/core.config_entries").is_file()
        assert (staged / "custom_components/synthetic/manifest.json").is_file()
        assert not (staged / ".storage/auth").exists()
        assert not (staged / "home-assistant_v2.db").exists()
        assert not (staged / "obsolete.yaml").exists()
        if mode in {"retained-package", "record-candidate"}:
            assert (staged / PACKAGE).read_text() == f"retained_package: {SECRET}\n"
        elif mode == "enabled-package":
            assert (staged / PACKAGE).read_text() == "# candidate receiver\n"
        else:
            assert not (staged / PACKAGE).exists()
        assert not (staged / "packages/unrelated.yaml").exists()
        if mode == "invalid-include":
            assert "missing.yaml" in (staged / "configuration.yaml").read_text()
            sys.exit(f"Fatal error while loading config: {SECRET}")
        if mode == "invalid":
            assert "missing.yaml" in (staged / "configuration.yaml").read_text()
            print(json.dumps({"total_errors": 1, "total_warnings": 0, "errors": SECRET}))
            print(SECRET, file=sys.stderr)
            sys.exit(1)
    else:
        raise AssertionError(f"Unexpected fixture tool {tool}")


class PreviewTests(EntrypointFixture):
    def setUp(self):
        super().setUp()
        self.config = self.checkout / "new-hass-configs"
        shutil.copy2(ROOT / "tools/checkout/state.py", self.checkout / "tools/checkout/state.py")
        (self.bin / "readlink").symlink_to(shutil.which("readlink"))
        self.marker = self.state / "tree/new-hass-configs/optional-packages/nas_backup_health.enabled"
        self.live = self.base / "live-config"
        self.core = self.base / "core-service"
        self.core.write_text("pid=1234 running=true\n")
        for relative, content in (
            ("configuration.yaml", "# original\n"),
            ("scripts.yaml", "original_script:\n  sequence: []\n"),
            ("obsolete.yaml", "# slated for deletion\n"),
            ("secrets.yaml", f"synthetic_name: {SECRET}\n"),
            (".storage/core.config_entries", '{"version":1,"data":{"entries":[]}}\n'),
            (".storage/auth", "fixture-auth-storage\n"),
            ("custom_components/synthetic/manifest.json", '{"domain":"synthetic"}\n'),
            ("home-assistant_v2.db", "fixture-database\n"),
        ):
            target = self.live / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content)
        (self.config / "configuration.yaml").write_text(
            "homeassistant:\n  name: !secret synthetic_name\n"
            "script: !include scripts.yaml\nscene: !include scenes.yaml\n"
        )
        (self.config / "manual").mkdir()
        (self.config / "manual/scenes.yaml").write_text("# no manual scenes\n")
        lock = self.config / "config-generator/node_modules/.package-lock.json"
        lock.parent.mkdir(parents=True)
        lock.touch()
        socket_dir = tempfile.TemporaryDirectory(prefix="preview-socket-", dir="/tmp")
        self.addCleanup(socket_dir.cleanup)
        self.socket_path = Path(socket_dir.name) / "engine.sock"
        engine_socket = socket.socket(socket.AF_UNIX)
        engine_socket.bind(str(self.socket_path))
        self.addCleanup(engine_socket.close)
        self.write_executable(self.bin / "uname", "printf '%s\\n' Darwin\n")
        for tool in ("ssh", "rsync", "npm", "podman", "docker"):
            self.write_executable(self.bin / tool, "exec " + shlex.join([
                sys.executable, "-B", str(Path(__file__).resolve()), "--fixture-tool", tool,
            ]) + ' "$@"\n')
        self.env.update(PREVIEW_FIXTURE_RSYNC=shutil.which("rsync"),
                        PREVIEW_FIXTURE_IDENTITY=str(self.identity),
                        PREVIEW_FIXTURE_SOCKET=str(self.socket_path))

    def run_preview(self, mode="success"):
        before = {path: path.read_bytes() for path in self.live.rglob("*") if path.is_file()}
        core_before = self.core.read_bytes()
        result = self.run_command(self.just_command("check", child=True),
                                  env={"PREVIEW_FIXTURE_MODE": mode})
        self.assertEqual({path: path.read_bytes() for path in self.live.rglob("*")
                          if path.is_file()}, before)
        self.assertEqual(self.core.read_bytes(), core_before)
        self.assertEqual(list(self.tmp.glob("smarthome-config-preview.*")), [])
        self.assertNotIn(SECRET, result.stdout + result.stderr)
        return result

    def test_preview_generates_compares_and_checks_an_isolated_candidate(self):
        result = self.run_preview()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("scripts.yaml", result.stdout)
        self.assertRegex(result.stdout, r"deleting\s+obsolete\.yaml")
        self.assertIn("Isolated Core configuration check passed", result.stdout)

    def add_live_receiver(self):
        receiver = self.live / PACKAGE
        receiver.parent.mkdir()
        receiver.write_text(f"retained_package: {SECRET}\n")
        receiver.with_name("unrelated.yaml").write_text("# remove on deploy\n")
        return receiver

    def set_receiver_intent(self, content):
        self.marker.parent.mkdir(parents=True, exist_ok=True)
        self.marker.write_bytes(content)
        self.marker.chmod(0o600)

    def test_unknown_receiver_is_effective_input_and_only_its_path_is_retained(self):
        self.add_live_receiver()
        result = self.run_preview("retained-package")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Validating the retained", result.stdout)
        self.assertNotRegex(result.stdout, r"deleting\s+packages/nas_backup_health\.yaml")
        self.assertRegex(result.stdout, r"deleting\s+packages/unrelated\.yaml")

    def test_needed_ignores_unknown_receiver_but_detects_intentional_removal(self):
        receiver = self.add_live_receiver()
        result = self.run_preview("record-candidate")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        shutil.copytree(self.base / "validated-candidate", self.live, dirs_exist_ok=True,
                        copy_function=shutil.copy2)
        (self.live / "obsolete.yaml").unlink()
        receiver.with_name("unrelated.yaml").unlink()
        result = self.run_command(self.just_command("deploy-needed", child=True),
                                  env={"PREVIEW_FIXTURE_MODE": "success"})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "false")
        self.set_receiver_intent(b"disabled\n")
        result = self.run_command(self.just_command("deploy-needed", child=True),
                                  env={"PREVIEW_FIXTURE_MODE": "success"})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "true")

    def test_disabled_receiver_is_removed_from_effective_candidate(self):
        self.add_live_receiver()
        self.set_receiver_intent(b"disabled\n")
        result = self.run_preview()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertRegex(result.stdout, r"deleting\s+packages/nas_backup_health\.yaml")

    def test_legacy_enabled_receiver_uses_generated_candidate(self):
        self.add_live_receiver()
        self.set_receiver_intent(b"")
        receiver = self.config / PACKAGE
        receiver.parent.mkdir()
        template = self.config / "optional-packages/nas_backup_health.yaml.in"
        template.parent.mkdir()
        template.write_text("# candidate receiver\n")
        receiver.symlink_to("../optional-packages/nas_backup_health.yaml.in")
        result = self.run_preview("enabled-package")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("Validating the retained", result.stdout)

    def test_unknown_refuses_symlinked_live_receiver_instead_of_treating_it_as_absent(self):
        receiver = self.add_live_receiver()
        receiver.unlink()
        receiver.symlink_to("../secrets.yaml")
        result = self.run_preview()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Retained Newark NAS backup health package is unsafe", result.stderr)
        self.assertFalse(any(event["tool"] == "podman" and "run" in event["args"]
                             for event in self.records(self.events)))

    def test_malformed_intent_fails_before_live_comparison(self):
        self.set_receiver_intent(b"invalid!\n")
        result = self.run_preview()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Unsafe NAS backup health opt-in marker", result.stderr)
        self.assertEqual(self.records(self.events), [])

    def test_core_rejection_fails_without_exposing_private_output(self):
        (self.config / "configuration.yaml").write_text("script: !include missing.yaml\n")
        result = self.run_preview("invalid")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("errors 1, warnings 0", result.stderr)

    def test_missing_include_can_fail_before_core_returns_json(self):
        (self.config / "configuration.yaml").write_text("script: !include missing.yaml\n")
        result = self.run_preview("invalid-include")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Core could not load the candidate YAML", result.stderr)

    def test_partial_transfer_failure_cleans_up_and_skips_core(self):
        result = self.run_preview("transfer-failure")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Synthetic partial transfer", result.stderr)
        self.assertFalse(any(event["tool"] == "podman" and "run" in event["args"]
                             for event in self.records(self.events)))

    def test_container_endpoint_environment_overrides_are_refused(self):
        for variable in ("DOCKER_HOST", "DOCKER_CONTEXT", "CONTAINER_HOST", "CONTAINER_CONNECTION"):
            with self.subTest(variable=variable):
                result = self.run_command(self.just_command("check", child=True),
                                          env={variable: "fixture-override"})
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("Unset container endpoint overrides", result.stderr)
                self.assertEqual(self.records(self.events), [])

    def test_remote_docker_context_is_refused_before_ssh(self):
        (self.bin / "podman").unlink()
        result = self.run_preview("remote-docker")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("local Unix socket", result.stderr)
        self.assertEqual([event["tool"] for event in self.records(self.events)], ["docker"])

    def test_docker_fallback_pins_a_local_socket(self):
        (self.bin / "podman").unlink()
        result = self.run_preview()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_linux_podman_uses_its_native_engine(self):
        self.write_executable(self.bin / "uname", "printf '%s\\n' Linux\n")
        result = self.run_preview("native-podman")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_linux_remote_podman_client_is_refused_before_ssh(self):
        self.write_executable(self.bin / "uname", "printf '%s\\n' Linux\n")
        (self.bin / "docker").unlink()
        result = self.run_preview("remote-podman")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Start a local Podman engine", result.stderr)
        self.assertEqual([event["tool"] for event in self.records(self.events)], ["podman"])

    def test_preview_rejects_lehigh_before_dns_and_tools(self):
        self.assert_rejected(self.just_command("SITE=lehigh", "check", child=True),
                             {}, r"Newark.*only")
        self.assertEqual(self.records(self.dns_events), [])


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--fixture-tool":
        fixture_tool(sys.argv[2], sys.argv[3:])
    else:
        unittest.main()
