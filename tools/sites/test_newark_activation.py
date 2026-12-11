"""Exercise Newark activation and recovery without connecting to a controller."""

import fcntl
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys

from test_entrypoints import EntrypointFixture


SECRET = "fixture-secret-must-not-be-printed"
BEFORE = "old configuration\n"
AFTER = "new configuration\n"
HOST = "root@hass.home.arpa"
REMOTE_CONFIG = f"{HOST}:/config/"
RELEASE = "2026.12.1"
STAGE = r"/tmp/smarthome-newark-staging\.[a-zA-Z0-9]{8}"


def fixture_tool(tool, args):
    base = Path(os.environ["FIXTURE_ROOT"])
    live = base / "live-config"
    mode = os.environ["ACTIVATION_FIXTURE_MODE"]
    new_config = (live / "configuration.yaml").read_text() == AFTER
    with Path(os.environ["FIXTURE_EVENTS"]).open("a") as stream:
        stream.write(json.dumps({"tool": tool, "args": args}) + "\n")

    if tool == "ssh":
        assert args[-2] == HOST
        assert args[args.index("-i") + 1] == os.environ["ACTIVATION_FIXTURE_KEY"]
        command = args[-1]
        if command == "ha core info --raw-json":
            print(json.dumps({"data": {"version": RELEASE}}))
            return
        if command.startswith("umask 077;"):
            stage = Path(subprocess.check_output(["mktemp", "-d",
                         "/tmp/smarthome-newark-staging.XXXXXXXX"], text=True).strip())
            (base / "stage").write_text(str(stage))
            print(stage)
            return
        executable, read_stdin, separator, stage, *filters = shlex.split(command)
        assert (executable, read_stdin, separator) == ("bash", "-s", "--")
        assert stage == (base / "stage").read_text()
        if mode == "altered-upload":
            with (Path(stage) / "candidate.tar").open("ab") as stream:
                stream.write(b"candidate modified after validation")
        script = sys.stdin.read().replace("config=/config\n", f"config={shlex.quote(str(live))}\n")
        sys.exit(subprocess.run(["bash", "-s", "--", stage, *filters], input=script, text=True).returncode)

    if tool == "rsync":
        if "-e" in args:
            shell = args.index("-e")
            del args[shell:shell + 2]
            source, destination = [i for i, option in enumerate(args) if not option.startswith("-")]
            if args[source] == REMOTE_CONFIG:
                args[source] = str(live) + "/"
                assert Path(args[destination]).parent.parent == base / "tmp"
            else:
                target = args[destination].removeprefix(f"{HOST}:")
                assert re.fullmatch(STAGE + r"/candidate.tar", target)
                assert Path(args[source]).name == "candidate.tar"
                assert {"--no-owner", "--no-group"} <= set(args)
                args[destination] = target
            syncing = restoring = False
        elif "." in args:
            source, destination = [arg for arg in args if not arg.startswith("-")]
            assert source == "." and Path(destination).name == "candidate"
            syncing = restoring = False
        else:
            stage_root = (base / "stage").read_text()
            assert all(argument.startswith((str(live) + "/", stage_root + "/"))
                       for argument in args[-2:])
            copying = args[0] == "-a" and args[-1] == str(live) + "/"
            syncing = copying and args[-2].endswith("/candidate/")
            restoring = copying and args[-2].endswith("/previous/")
        if restoring and mode == "failed-restore":
            sys.exit(23)
        if syncing and mode in {"partial-sync", "failed-restore"}:
            source = Path(args[-2])
            shutil.copy2(source / "configuration.yaml", live / "configuration.yaml")
            shutil.copy2(source / "new-on-deploy.yaml", live / "new-on-deploy.yaml")
            (live / "gone-on-deploy.yaml").unlink()
            sys.exit(23)
        real_rsync = os.environ["ACTIVATION_FIXTURE_RSYNC"]
        rsync_path = str(Path(real_rsync).parent) + os.pathsep + os.defpath
        subprocess.run([real_rsync, *args], check=True, env={**os.environ, "PATH": rsync_path})
        return

    if tool == "podman":
        assert args[0] == "--remote=false"
        if args[1] == "info":
            print("false")
            return
        assert args[1] == "run"
        assert args[args.index("--network") + 1] == "none"
        assert f"ghcr.io/home-assistant/home-assistant:{RELEASE}" in args
        path, destination, access = args[args.index("--volume") + 1].rsplit(":", 2)
        assert (destination, access) == ("/config", "ro")
        checked = Path(path)
        assert (checked / "configuration.yaml").read_text() == AFTER
        assert (checked / "new-on-deploy.yaml").is_file()
        assert (checked / "automations.yaml").read_text() == "synthetic external file\n"
        assert (checked / "secrets.yaml").read_text() == SECRET
        assert (checked / "custom_components/manifest.json").read_text() == "installed manifest\n"
        assert not (checked / "gone-on-deploy.yaml").exists()
        assert not (checked / ".storage/auth").exists()
        if mode == "invalid-candidate":
            print(json.dumps({"total_errors": 1, "total_warnings": 0, "errors": SECRET}))
            print(SECRET, file=sys.stderr)
            sys.exit(1)
        if mode == "checkout-edited-during-check":
            (base / "checkout/new-hass-configs/configuration.yaml").write_text("unchecked edit\n")
        return

    if tool == "flock":
        assert args == ["-n", "9"]
        fcntl.flock(9, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return

    if tool == "ha":
        assert args[0] == "core"
        if args[1] == "info":
            version = "2026.12.2" if mode == "core-updated" else RELEASE
            print(json.dumps({"data": {"port": 8123, "version": version}}))
        elif args[1] == "stats":
            print('{"result":"ok"}')
        else:
            copies = list(live.glob(".recovery-newark-deploy.*/previous"))
            assert len(copies) == 1
            assert (copies[0] / "configuration.yaml").read_text() == BEFORE
            assert not (copies[0] / "secrets.yaml").exists()
            assert not (copies[0] / ".storage").exists()
            if new_config and ((args[1] == "check" and mode == "check-failure")
                               or (args[1] == "restart" and mode == "restart-failure")):
                sys.exit(SECRET)
            if new_config and args[1] == "restart" and mode == "concurrent-edit":
                (live / "configuration.yaml").write_text("concurrent edit\n")
        return

    if tool == "curl":
        assert args[-1] == "http://homeassistant:8123/api/"
        unhealthy = mode == "baseline-failure" or (new_config and mode == "health-failure")
        print("503" if unhealthy else "401", end="")
        return

    raise AssertionError(f"Unexpected fixture tool {tool}")


class NewarkActivationTests(EntrypointFixture):
    def setUp(self):
        super().setUp()
        self.config = self.checkout / "new-hass-configs"
        self.live = self.base / "live-config"
        self.live.mkdir()
        (self.live / "configuration.yaml").write_text(BEFORE)
        (self.live / "gone-on-deploy.yaml").write_text("previous file\n")
        (self.live / "secrets.yaml").write_text(SECRET)
        (self.live / ".storage").mkdir()
        (self.live / ".storage/auth").write_text(SECRET)
        (self.live / "custom_components").mkdir()
        (self.live / "custom_components/manifest.json").write_text("installed manifest\n")
        (self.config / "configuration.yaml").write_text(AFTER)
        (self.config / "new-on-deploy.yaml").write_text("candidate file\n")
        external_file = self.state / "automations.yaml"
        external_file.write_text("synthetic external file\n")
        (self.config / "automations.yaml").symlink_to(external_file)
        (self.config / "secrets.yaml").write_text("ignored workstation version\n")
        (self.config / "custom_components").mkdir()
        (self.config / "custom_components/manifest.json").write_text("ignored workstation version\n")
        for tool in ("ssh", "rsync", "flock", "ha", "curl", "podman"):
            self.write_executable(self.bin / tool, "exec " + shlex.join([
                sys.executable, "-B", str(Path(__file__).resolve()), "--fixture-tool", tool,
            ]) + ' "$@"\n')
        self.write_executable(self.bin / "sleep", "exit 0\n")
        self.write_executable(self.bin / "uname", "printf '%s\\n' Linux\n")
        for tool in ("jq", "sha256sum"):
            executable = shutil.which(tool)
            if not executable:
                self.skipTest(f"{tool} is required to exercise the remote transaction")
            (self.bin / tool).symlink_to(executable)
        self.env.update(SMARTHOME_WIKI_DEPLOY_ACTIVE="1",
                        ACTIVATION_FIXTURE_KEY=str(self.identity),
                        ACTIVATION_FIXTURE_RSYNC=shutil.which("rsync"))

    def apply(self, mode="success"):
        result = self.run_command(self.just_command("deploy-apply", child=True),
                                  env={"ACTIVATION_FIXTURE_MODE": mode})
        stage_receipt = self.base / "stage"
        if stage_receipt.exists():
            stage = Path(stage_receipt.read_text())
            self.addCleanup(shutil.rmtree, stage, ignore_errors=True)
            self.assertFalse(stage.exists(), result.stdout + result.stderr)
        self.assertEqual(list(self.tmp.glob("smarthome-config-apply.*")), [])
        self.assertEqual((self.live / "secrets.yaml").read_text(), SECRET)
        self.assertEqual((self.live / ".storage/auth").read_text(), SECRET)
        self.assertEqual((self.live / "custom_components/manifest.json").read_text(), "installed manifest\n")
        self.assertNotIn(SECRET, result.stdout + result.stderr)
        return result

    def restart_count(self):
        return sum(event["tool"] == "ha" and event["args"] == ["core", "restart"]
                   for event in self.records(self.events))

    def assert_restored(self, result, message, restarts):
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn(message, result.stderr)
        self.assertIn("Restored the previous managed configuration.", result.stderr)
        self.assertEqual((self.live / "configuration.yaml").read_text(), BEFORE)
        self.assertTrue((self.live / "gone-on-deploy.yaml").is_file())
        self.assertFalse((self.live / "new-on-deploy.yaml").exists())
        self.assertEqual(list(self.live.glob(".recovery-newark-deploy.*")), [])
        self.assertEqual(self.restart_count(), restarts)

    def test_recovery_copy_survives_restart_and_is_removed_after_health(self):
        result = self.apply()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("post-restart health passed", result.stdout)
        self.assertEqual((self.live / "configuration.yaml").read_text(), AFTER)
        self.assertTrue((self.live / "new-on-deploy.yaml").is_file())
        self.assertFalse((self.live / "automations.yaml").is_symlink())
        self.assertEqual((self.live / "automations.yaml").read_text(), "synthetic external file\n")
        self.assertFalse((self.live / "gone-on-deploy.yaml").exists())
        self.assertEqual(list(self.live.glob(".recovery-newark-deploy.*")), [])
        self.assertEqual(self.restart_count(), 1)

    def test_validation_failure_stops_before_remote_staging(self):
        result = self.apply("invalid-candidate")
        self.assertIn("errors 1, warnings 0", result.stderr)
        self.assertIn("config.validate", result.stderr)
        self.assertFalse((self.base / "stage").exists())
        self.assert_untouched(result)

    def test_checkout_edits_during_validation_do_not_change_the_deployment(self):
        result = self.apply("checkout-edited-during-check")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual((self.config / "configuration.yaml").read_text(), "unchecked edit\n")
        self.assertEqual((self.live / "configuration.yaml").read_text(), AFTER)
        events = self.records(self.events)
        validation = next(i for i, event in enumerate(events)
                          if event["tool"] == "podman" and "run" in event["args"])
        staging = next(i for i, event in enumerate(events)
                       if event["tool"] == "ssh" and event["args"][-1].startswith("umask 077;"))
        self.assertLess(validation, staging)

    def test_modified_upload_is_refused_before_writing_config(self):
        result = self.apply("altered-upload")
        self.assertIn("Uploaded candidate differs from the validated archive", result.stderr)
        self.assert_untouched(result)

    def test_core_update_is_refused_before_writing_config(self):
        result = self.apply("core-updated")
        self.assertIn("Installed Core version changed after candidate validation", result.stderr)
        self.assert_untouched(result)

    def assert_untouched(self, result):
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual((self.live / "configuration.yaml").read_text(), BEFORE)
        self.assertTrue((self.live / "gone-on-deploy.yaml").is_file())
        self.assertFalse((self.live / "new-on-deploy.yaml").exists())
        self.assertEqual(list(self.live.glob(".recovery-newark-deploy.*")), [])
        self.assertEqual(self.restart_count(), 0)

    def test_partial_sync_is_rolled_back_without_restarting(self):
        self.assert_restored(self.apply("partial-sync"), "Could not sync the candidate", 0)

    def test_failed_supervisor_check_restores_without_restarting(self):
        self.assert_restored(self.apply("check-failure"), "Supervisor rejected the candidate", 0)

    def test_failed_restart_recovers_prior_core(self):
        self.assert_restored(self.apply("restart-failure"), "Core restart failed", 2)

    def test_unhealthy_candidate_recovers_prior_core(self):
        self.assert_restored(self.apply("health-failure"), "Core did not recover", 2)

    def test_unhealthy_baseline_refuses_to_write(self):
        result = self.apply("baseline-failure")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Core baseline is unhealthy", result.stderr)
        self.assertEqual((self.live / "configuration.yaml").read_text(), BEFORE)
        self.assertEqual(list(self.live.glob(".recovery-newark-deploy.*")), [])
        self.assertEqual(self.restart_count(), 0)

    def test_concurrent_edit_is_preserved_with_recovery_copy(self):
        result = self.apply("concurrent-edit")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Managed files changed during restart", result.stderr)
        self.assertIn("Recovery copy retained", result.stderr)
        self.assertEqual((self.live / "configuration.yaml").read_text(), "concurrent edit\n")
        copies = list(self.live.glob(".recovery-newark-deploy.*/previous/configuration.yaml"))
        self.assertEqual([copy.read_text() for copy in copies], [BEFORE])
        self.assertEqual(self.restart_count(), 1)

    def test_failed_restore_retains_recovery_input_and_blocks_retry(self):
        result = self.apply("failed-restore")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Recovery copy retained", result.stderr)
        copies = list(self.live.glob(".recovery-newark-deploy.*"))
        self.assertEqual(len(copies), 1)
        self.assertEqual(copies[0].stat().st_mode & 0o077, 0)
        self.assertEqual((copies[0] / "previous/configuration.yaml").read_text(), BEFORE)
        retry = self.apply()
        self.assertNotEqual(retry.returncode, 0)
        self.assertIn("A prior activation requires recovery", retry.stderr)
        self.assertEqual(list(self.live.glob(".recovery-newark-deploy.*")), copies)
        self.assertEqual(self.restart_count(), 0)

    def test_locked_destination_refuses_activation(self):
        descriptor = os.open(self.live, os.O_RDONLY)
        self.addCleanup(os.close, descriptor)
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        result = self.apply()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("holds the configuration lock", result.stderr)
        self.assertEqual((self.live / "configuration.yaml").read_text(), BEFORE)
        self.assertEqual(list(self.live.glob(".recovery-newark-deploy.*")), [])

    def test_conflicting_write_paths_fail_before_ssh(self):
        for variable, value in (("HASS_CONFIG_REMOTE_DIR", "/wrong"), ("HASS_CONFIG_TMP_DIR", "/wrong")):
            with self.subTest(variable=variable):
                self.assert_rejected(self.just_command("deploy-apply", child=True),
                                     {variable: value}, "path override conflicts with SITE=newark")
                self.assertEqual(self.records(self.dns_events), [])


if __name__ == "__main__" and len(sys.argv) > 2 and sys.argv[1] == "--fixture-tool":
    fixture_tool(sys.argv[2], sys.argv[3:])
