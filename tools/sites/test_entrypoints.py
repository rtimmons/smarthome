"""Offline integration tests for site guards at real command boundaries.

Every test runs in a miniature checkout. The checked-in recipe and guard files
are copied unchanged; builds, checkout preparation, modules, wiki publication,
and transports are inert sentinels. Even a missing guard cannot reach a device.
"""
from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
FIXTURES = Path(__file__).resolve().parent / "fixtures"


class EntrypointFixture(unittest.TestCase):
    COPY = (
        "Justfile",
        ".python-version",
        ".nvmrc",
        "talos/just/common.just",
        "talos/just/nvm.just",
        "tools/sites/run",
        "tools/sites/config.py",
        "tools/sites/home-assistant.cjs",
        "tools/sites/lehigh_deploy.py",
        "tools/sites/lehigh-deploy-remote.sh",
        "tools/sites/newark-activate-remote.sh",
        "sites/registry.json",
        "sites/lehigh/home-assistant/packages/smarthome.yaml",
        "new-hass-configs/Justfile",
        "new-hass-configs/sync-tools/ha-ssh.sh",
        "new-hass-configs/sync-tools/deploy-config.sh",
        "new-hass-configs/sync-tools/deploy-zwave-driver-hotfix.sh",
        "new-hass-configs/zwave-driver-plugins/transport-service-security.cjs",
        "tools/workspace/seerr-recovery-ha.py",
        "network-infra/dns/manage.py",
        "network-infra/dns/discovery.py",
        "network-infra/dns/policy.json",
        "tools/plex-secondary.cjs",
        "git-host/compose.yaml",
        "git-host/manage.py",
        "git-host/qnap_ssh.py",
        "git-host/verify-remote.py",
    )

    def write_host_pin(self, identity, hostname):
        # Synthetic SSH public-key wire format without a private counterpart.
        key = b"\x00\x00\x00\x0bssh-ed25519\x00\x00\x00\x20" + bytes(range(32))
        path = identity.with_name("known_hosts")
        path.write_text(f"{hostname} ssh-ed25519 {base64.b64encode(key).decode()}\n")
        path.chmod(0o600)
        return path

    def assert_pinned_host(self, arguments, path):
        self.assertEqual(arguments[arguments.index("-F") + 1], "/dev/null")
        self.assertIn("StrictHostKeyChecking=yes", arguments)
        self.assertIn("GlobalKnownHostsFile=/dev/null", arguments)
        self.assertIn("UpdateHostKeys=no", arguments)
        pin_options = [arg.partition("=")[2] for arg in arguments if arg.startswith("UserKnownHostsFile=")]
        self.assertEqual(len(pin_options), 1)
        self.assertEqual(shlex.split(pin_options[0]), [str(path)])

    @classmethod
    def setUpClass(cls):
        cls.just = shutil.which("just")
        if not cls.just:
            raise unittest.SkipTest("just is required for entrypoint integration tests")
        pin = (ROOT / ".nvmrc").read_text().strip()
        pinned_node = ROOT / "build/nvm/versions/node" / pin / "bin/node"
        cls.node = str(pinned_node) if pinned_node.is_file() else shutil.which("node")

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="smarthome-entrypoints-")
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name).resolve()
        self.checkout = self.base / "checkout"
        self.bin = self.base / "bin"
        self.bin.mkdir()
        self.state = self.base / "external-state"
        self.home = self.base / "home"
        self.home.mkdir()
        self.tmp = self.base / "tmp"
        self.tmp.mkdir()
        self.events = self.base / "events.jsonl"
        self.dns_events = self.base / "dns.jsonl"
        for relative in self.COPY:
            destination = self.checkout / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / relative, destination)
        for source in FIXTURES.iterdir():
            if source.is_file():
                shutil.copy2(source, self.base / source.name)

        registry_path = self.checkout / "sites/registry.json"
        registry = json.loads(registry_path.read_text())
        self.ha = registry["sites"]["newark"]["home_assistant"]
        lehigh_ha = registry["sites"]["lehigh"]["home_assistant"]
        self.lehigh_ha = lehigh_ha.copy()
        lehigh_ha.update(commissioned=False, hostname=None, address=None)
        registry_path.write_text(json.dumps(registry))
        self.identity = self.state / "tree" / self.ha["ssh_identity"]
        self.lehigh_identity = self.state / "tree" / lehigh_ha["ssh_identity"]
        self.identity.parent.mkdir(parents=True)
        self.identity.write_text("synthetic dedicated key; never valid for authentication\n")
        self.identity.with_suffix(".pub").write_text("synthetic public key\n")
        (self.checkout / ".ssh").symlink_to(self.identity.parent, target_is_directory=True)
        self.hostile_identity = self.base / "synthetic-other-key"
        self.hostile_identity.write_text("synthetic unrelated identity\n")
        self.private_config = self.state / "notification.json"
        self.token = self.base / "synthetic-token"
        self.token.write_text("synthetic-plex-token\n")
        media_state = self.state / "tree/usenet-infra"
        media_state.mkdir(parents=True)
        (media_state / ".env").write_text("")

        # A login Bash may replace PATH in /etc/profile. BASH_ENV restores the
        # restricted fixture PATH before each actual recipe begins.
        startup = self.base / "bash-env"
        startup.write_text("export PATH=" + shlex.quote(str(self.bin)) + "\n")
        self.env = {
            "PATH": str(self.bin),
            "HOME": str(self.home),
            "TMPDIR": str(self.tmp),
            "BASH_ENV": str(startup),
            "LC_ALL": "C",
            "SITE": "newark",
            "SMARTHOME_STATE_DIR": str(self.state),
            "PYTHONDONTWRITEBYTECODE": "1",
            "FIXTURE_ROOT": str(self.base),
            "FIXTURE_EVENTS": str(self.events),
            "FIXTURE_DNS_EVENTS": str(self.dns_events),
            "FIXTURE_HA_HOSTNAME": self.ha["hostname"],
            "FIXTURE_HA_ADDRESS": self.ha["address"],
            "QNAP_SSH_KEY": str(self.hostile_identity),
            "QNAP_SSH_KNOWN_HOSTS": str(self.base / "known_hosts"),
            "QNAP_SSH_TARGET": "fixture@nas.example.invalid",
        }
        # Only these local utilities and the installed just binary are real.
        # No inherited PATH entry, SSH agent, token, dotenv file, or HOME is used.
        for name in ("bash", "dirname", "basename", "cat", "chmod", "cp", "date",
                     "grep", "head", "mkdir", "mktemp", "rm", "sed", "tar", "tr", "awk"):
            executable = shutil.which(name)
            if executable:
                (self.bin / name).symlink_to(executable)
        (self.bin / "just").symlink_to(self.just)
        self.python = self.bin / "python3"
        self.write_executable(self.python, "exec " + shlex.join([
            sys.executable, "-B", str(self.base / "entrypoint_runner.py"),
        ]) + ' "$@"\n')
        (self.bin / "python").symlink_to(self.python)
        self.write_executable(self.checkout / "talos/scripts/python_use.sh",
                              "export TALOS_PYTHON_BIN=" + shlex.quote(str(self.python)) + "\n")

        for name in ("ssh", "scp", "rsync", "curl", "wget", "nc", "dig", "dns-sd",
                     "node", "npm", "npx", "uv", "pyenv", "docker", "git",
                     "ssh-copy-id", "ssh-keygen", "fixture-downstream"):
            self.sentinel(self.bin / name, name)
        for relative, name in (
            ("talos/scripts/nvm_use.sh", "node-runtime"),
            ("talos/build.sh", "talos-build"),
            ("talos/build/bin/talos", "talos"),
            ("tools/workspace/modules.sh", "modules"),
            ("wiki/run", "wiki"),
            ("new-hass-configs/sync-tools/fetch-config.sh", "fetch-config"),
            ("new-hass-configs/sync-tools/pre-deploy-check.sh", "sync-check"),
        ):
            self.sentinel(self.checkout / relative, name)
        # The root recipe invokes this one through Python, so use Python source.
        checkout_state = self.checkout / "tools/checkout/state.py"
        checkout_state.parent.mkdir(parents=True)
        checkout_state.write_text(
            "import runpy, sys\n"
            "if sys.argv[1:] == ['nas-backup-health-intent']:\n"
            "    print('unknown')\n"
            "    raise SystemExit(0)\n"
            "sys.argv[1:1] = ['checkout-prepare']\n"
            + "runpy.run_path(" + repr(str(self.base / "entrypoint_sentinel.py"))
            + ", run_name='__main__')\n"
        )

    @staticmethod
    def write_executable(path, body):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("#!/bin/bash\n" + body)
        path.chmod(0o755)

    def sentinel(self, path, name):
        self.write_executable(path, "exec " + shlex.join([
            sys.executable, "-B", str(self.base / "entrypoint_sentinel.py"), name,
        ]) + ' "$@"\n')

    @staticmethod
    def records(path):
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def run_command(self, command, *, env=None, cwd=None, input_text=None):
        for log in (self.events, self.dns_events):
            log.unlink(missing_ok=True)
        return subprocess.run(command, cwd=cwd or self.checkout, env=self.env | (env or {}),
                              input=input_text, capture_output=True, text=True, timeout=20)

    def just_command(self, *arguments, child=False):
        directory = self.checkout / "new-hass-configs" if child else self.checkout
        return [str(self.bin / "just"), "--no-dotenv", "--justfile", str(directory / "Justfile"),
                "--working-directory", str(directory), *arguments]

    def rejection_cases(self):
        return (
            ("lehigh", {"SITE": "lehigh"}, r"Newark.*only|SITE=newark only"),
            ("invalid", {"SITE": "unknown"}, r"SITE must be newark or lehigh"),
            *((name, {name: value}, r"conflicts with SITE|does not match.*SITE") for name, value in (
                ("HA_HOST", "other.example.invalid"),
                ("HASS_HOST", "root@other.example.invalid"),
                ("HASS_SERVER", "http://other.example.invalid:8123"),
                ("HASS_CONFIG_REMOTE", "root@other.example.invalid"),
                ("HASS_SSH_IDENTITY", str(self.hostile_identity)),
                ("HA_PORT", "2222"),
                ("HA_USER", "other-user"),
            )),
        )

    def assert_rejected(self, command, env, message):
        result = self.run_command(command, env=env)
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertRegex(result.stderr, message)
        self.assertEqual(self.records(self.events), [], result.stdout + result.stderr)
        return result


class EntrypointTests(EntrypointFixture):
    def test_live_deploy_requires_a_site_before_preflight(self):
        self.env.pop("SITE")
        commands = [
            self.just_command("deploy"),
            self.just_command("deploy-verbose"),
            self.just_command("_deploy-newark", "normal", "all"),
            self.just_command("talos-deploy", "normal", "all"),
            self.just_command("deploy-force", "--backup"),
            self.just_command("deploy", child=True),
            self.just_command("deploy-apply", child=True),
            self.just_command("deploy-force", "--backup", child=True),
            self.just_command("restore", "fixture", child=True),
        ]
        script = self.checkout / "new-hass-configs/sync-tools/deploy-config.sh"
        commands.extend([str(self.bin / "bash"), str(script), mode] for mode in ("apply", "deploy"))
        driver = self.checkout / "tools/sites/lehigh_deploy.py"
        commands.extend([str(self.python), str(driver), mode] for mode in ("normal", "verbose"))
        for command in commands:
            for env, message in (({}, "requires explicit SITE"), ({"SITE": ""}, "requires explicit SITE"),
                                 ({"SITE": "unknown"}, "SITE must be newark or lehigh")):
                with self.subTest(command=command[1:], env=env):
                    self.assert_rejected(command, env, message)
                    self.assertEqual(self.records(self.dns_events), [])

    def test_root_newark_recipes_reject_before_any_downstream_work(self):
        recipes = (
            ("talos-deploy", "normal", "all"),
            ("fetch-config",),
            ("homekit-apply",),
            ("addon-state-backup",),
            ("usenet-notification-install", str(self.private_config)),
            ("nas-run", "fixture-downstream"),
            ("plex-secondary", "status", str(self.token)),
            ("zwave-driver-hotfix", "install"),
        )
        for recipe in recipes:
            for name, environment, message in self.rejection_cases():
                with self.subTest(recipe=recipe[0], case=name):
                    self.assert_rejected(self.just_command(*recipe), environment, message)

    def test_forgejo_root_checks_site_before_wiki_or_nas(self):
        self.env.pop("SITE")
        for recipe, expected_tool in ((("git-host",), "uv"), (("git-host", "deploy"), "wiki")):
            command = self.just_command(*recipe)
            for site, message in (("lehigh", "Newark.*only"), ("unknown", "SITE must be newark or lehigh")):
                with self.subTest(recipe=recipe, site=site):
                    self.assert_rejected(command, {"SITE": site}, message)
                    self.assertEqual(self.records(self.dns_events), [])
            for env in ({}, {"SITE": ""}, {"SITE": "newark"}):
                with self.subTest(recipe=recipe, env=env):
                    result = self.run_command(command, env=env)
                    self.assertEqual(result.returncode, 97, result.stdout + result.stderr)
                    self.assertEqual([event["tool"] for event in self.records(self.events)], [expected_tool])
                    self.assertEqual(self.records(self.dns_events), [])

    def test_direct_forgejo_commands_check_site_before_nas_transport(self):
        self.env.pop("SITE")
        self.hostile_identity.chmod(0o600)
        Path(self.env["QNAP_SSH_KNOWN_HOSTS"]).touch()
        project = self.checkout / "git-host"
        commands = [
            (project / "manage.py", "status"),
            (project / "manage.py", "deploy"),
            (project / "manage.py", "backup-verify"),
            (project / "verify-remote.py",),
        ]
        for args in commands:
            command = [str(self.python), *map(str, args)]
            for site, message in (("lehigh", "Newark.*only"), ("unknown", "SITE must be newark or lehigh")):
                with self.subTest(command=args, site=site):
                    self.assert_rejected(command, {"SITE": site}, message)
                    self.assertEqual(self.records(self.dns_events), [])
            for env in ({}, {"SITE": ""}, {"SITE": "newark"}):
                with self.subTest(command=args, env=env):
                    result = self.run_command(command, env=env)
                    self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                    events = self.records(self.events)
                    self.assertEqual([event["tool"] for event in events], ["ssh"], result.stderr)
                    self.assertIn(self.env["QNAP_SSH_TARGET"], events[0]["args"])
                    self.assertEqual(self.records(self.dns_events), [])

    def test_just_site_argument_reaches_root_and_child_guards(self):
        for child in (False, True):
            deploy = ("deploy",) if child else ("talos-deploy", "normal", "all")
            for recipe in (deploy, ("fetch-config",), ("zwave-driver-hotfix", "install")):
                for site, message in (("lehigh", r"Newark.*only"),
                                      ("unknown", r"SITE must be newark or lehigh")):
                    with self.subTest(child=child, recipe=recipe[0], site=site):
                        self.assert_rejected(self.just_command("SITE=" + site, *recipe, child=child), {}, message)

    def test_uncommissioned_generic_api_recipes_reject_before_builds(self):
        for child in (False, True):
            for site, message in (("lehigh", "uncommissioned"),
                                  ("unknown", "SITE must be newark or lehigh")):
                with self.subTest(child=child, site=site):
                    self.assert_rejected(self.just_command("ha-state", "light.synthetic", child=child),
                                         {"SITE": site}, message)

    def test_direct_python_entrypoints_reject_site_and_environment_conflicts(self):
        commands = (
            [str(self.python), str(self.checkout / "tools/workspace/seerr-recovery-ha.py"), str(self.private_config)],
            [str(self.python), str(self.checkout / "network-infra/dns/manage.py"), "check"],
            [str(self.python), str(self.checkout / "network-infra/dns/manage.py"), "auto-stop"],
        )
        for command in commands:
            for name, environment, message in self.rejection_cases():
                with self.subTest(command=command[1:], case=name):
                    self.assert_rejected(command, environment, message)
                    self.assertFalse(self.private_config.exists())

    def test_direct_plex_commands_reject_before_any_http_call(self):
        if not self.node:
            self.skipTest("Node is unavailable")
        for action in ("status", "configure", "libraries"):
            command = [self.node, "--require", str(self.base / "entrypoint_block_network.cjs"),
                       str(self.checkout / "tools/plex-secondary.cjs"), action, str(self.token)]
            for name, environment, message in self.rejection_cases():
                with self.subTest(action=action, case=name):
                    self.assert_rejected(command, environment, message)


class LehighDeployEntrypointTests(EntrypointFixture):
    def setUp(self):
        super().setUp()
        registry_path = self.checkout / "sites/registry.json"
        registry = json.loads(registry_path.read_text())
        registry["sites"]["lehigh"]["home_assistant"] = self.lehigh_ha
        registry_path.write_text(json.dumps(registry))
        self.lehigh_identity.parent.mkdir(parents=True)
        self.lehigh_identity.write_text("synthetic dedicated Lehigh identity\n")
        self.lehigh_identity.chmod(0o600)
        self.env.update(FIXTURE_HA_HOSTNAME=self.lehigh_ha["hostname"], FIXTURE_HA_ADDRESS=self.lehigh_ha["address"])
        fixture_bootstrap = b"default_config:\n"
        snapshot = self.base / "lehigh-snapshot.json"
        snapshot.write_text(json.dumps({
            "version": "2026.10.4", "dependencies": "0" * 64,
            "bootstrap_hash": hashlib.sha256(fixture_bootstrap).hexdigest(),
            "package_hash": "absent", "package": "",
            "bootstrap": base64.b64encode(fixture_bootstrap).decode(),
        }))
        self.write_executable(self.bin / "uv", 'while [[ "$1" != python ]]; do shift; done\nshift\n'
                              + 'exec ' + shlex.quote(str(self.python)) + ' "$@"\n')
        self.write_executable(self.bin / "ssh", 'export FIXTURE_ALLOW_TRANSPORT=1\n'
                              + 'export FIXTURE_EVENTS=' + shlex.quote(str(self.events)) + '\n'
                              + shlex.join([sys.executable, "-B", str(self.base / "entrypoint_sentinel.py"), "ssh"])
                              + ' "$@" || exit $?\ncat ' + shlex.quote(str(snapshot)) + '\n')

    def test_real_just_selects_cabin_in_both_forms_and_previews_without_apply(self):
        for selector, env in (((), {"SITE": "lehigh"}), (("SITE=lehigh",), {"SITE": "newark"})):
            for recipe in ("deploy-dry-run", "deploy-dry-run-verbose"):
                with self.subTest(selector=selector, recipe=recipe):
                    result = self.run_command(self.just_command(*selector, recipe), env=env | {"HASS_TOKEN": "synthetic"})
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertIn("Lehigh candidate", result.stdout)
                    events = self.records(self.events)
                    self.assertEqual([event["tool"] for event in events], ["ssh"])
                    args = events[0]["args"]
                    self.assertEqual(shlex.split(args[-1])[-1], "snapshot")
                    self.assertIn("root@" + self.lehigh_ha["hostname"], args)
                    self.assertEqual(args[args.index("-i") + 1], str(self.lehigh_identity))
                    self.assertNotIn(self.lehigh_ha["address"], args)
                    self.assertIn("IdentityAgent=none", args)
                    self.assertFalse(any(arg.startswith("UserKnownHostsFile=") for arg in args))

    def test_preview_uses_only_lehigh_host_pins_and_refuses_a_newark_pin(self):
        command = self.just_command("SITE=lehigh", "deploy-dry-run")
        path = self.write_host_pin(self.lehigh_identity, self.lehigh_ha["hostname"])
        newark = self.write_host_pin(self.identity, self.ha["hostname"])
        result = self.run_command(command)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        args = self.records(self.events)[0]["args"]
        self.assert_pinned_host(args, path)
        self.assertNotIn(str(newark), json.dumps(args))

        self.write_host_pin(self.lehigh_identity, self.ha["hostname"])
        self.assert_rejected(command, {}, "registered HA hostname")
        self.assertEqual(self.records(self.dns_events), [])

    def test_newark_write_selection_and_default_preview(self):
        (self.bin / "just").unlink()
        self.write_executable(self.bin / "just", 'if [[ "$*" == deploy-preflight ]]; then exit 0; fi\n'
                              + 'exec ' + shlex.quote(self.just) + ' "$@"\n')
        self.env.pop("SITE")
        default = self.run_command(self.just_command("deploy-dry-run"), env={"FIXTURE_NEWARK_ROUTE": "1"})
        events = self.records(self.events)
        self.assertEqual([event["tool"] for event in events], ["modules", "checkout-prepare", "node-runtime"],
                         default.stdout + default.stderr)

        for selector, env in (((), {"SITE": "newark"}), (("SITE=newark",), {"SITE": "lehigh"})):
            with self.subTest(selector=selector):
                result = self.run_command(self.just_command(*selector, "deploy", "printer", "--custom"),
                                          env=env | {"FIXTURE_NEWARK_ROUTE": "1"})
                self.assertNotEqual(result.returncode, 0)
                events = self.records(self.events)
                self.assertEqual([event["tool"] for event in events], ["modules", "checkout-prepare", "wiki"])
                self.assertEqual(events[-1]["args"], ["with-deployment", "--scope", "home-assistant", "--",
                                                      "just", "talos-deploy", "normal", "printer", "--custom"])

    def test_cabin_addon_refusal(self):
        for recipe in ("deploy", "deploy-verbose", "deploy-dry-run", "deploy-dry-run-verbose"):
            self.assert_rejected(self.just_command("SITE=lehigh", recipe, "printer"), {}, "Add-on and legacy")
            self.assertEqual(self.records(self.dns_events), [])

    def test_cabin_dns_identity_and_auth_fail_closed(self):
        command = self.just_command("SITE=lehigh", "deploy-dry-run")
        for mode in ("wrong", "mixed", "empty", "failed"):
            self.assert_rejected(command, {"FIXTURE_DNS_MODE": mode}, "DNS does not match|hostname resolution failed")
        self.assert_rejected(command, {"HASS_SSH_IDENTITY": str(self.identity)}, "identity override")
        self.assert_rejected(command, {"HASS_CONFIG_REMOTE_DIR": "/other"}, "conflicts with SITE=lehigh")
        self.assert_rejected(command, {"HASS_HOST": "root@foreign.invalid"}, "conflicts with SITE=lehigh")
        self.lehigh_identity.unlink()
        self.assert_rejected(command, {}, "Dedicated Lehigh key missing")
        self.assertEqual(self.records(self.dns_events), [])
        self.lehigh_identity.write_text("synthetic Lehigh identity\n")
        self.lehigh_identity.chmod(0o600)
        existing = (self.bin / "ssh").read_text()
        (self.bin / "ssh").write_text(existing.replace("#!/bin/bash\n", "#!/bin/bash\nexport FIXTURE_SSH_AUTH_FAILURE=1\n"))
        result = self.run_command(command)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("dedicated SSH authentication failed", result.stderr)
        self.assertEqual([event["tool"] for event in self.records(self.events)], ["ssh"])

    def test_apply_requires_an_explicit_reviewed_candidate(self):
        package = self.checkout / "sites/lehigh/home-assistant/packages/smarthome.yaml"
        package.write_text("input_boolean:\n  synthetic_pilot:\n    name: Pilot fixture\n")
        for recipe in ("deploy", "deploy-verbose"):
            result = self.run_command(self.just_command("SITE=lehigh", recipe))
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("LEHIGH_DEPLOY_APPROVAL", result.stderr)
            self.assertEqual([event["tool"] for event in self.records(self.events)], ["ssh"])


class ShellTransportTests(EntrypointFixture):
    def setUp(self):
        super().setUp()
        self.write_executable(self.bin / "uname", "printf '%s\\n' Linux\n")
        self.write_executable(self.bin / "podman", r"""
[[ "$1" == --remote=false ]] || exit 97
case "$2" in
    info) printf '%s\n' false ;;
    run) exit 0 ;;
    *) exit 97 ;;
esac
""")

    def test_child_fetch_explicit_newark_uses_newark_identity_with_ambient_lehigh(self):
        for selector in (("SITE=newark",), ("--set", "SITE", "newark")):
            with self.subTest(selector=selector):
                result = self.run_command(self.just_command(*selector, "fetch", child=True), env={
                    "SITE": "lehigh",
                    "FIXTURE_ALLOW_TRANSPORT": "1",
                })
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                events = self.records(self.events)
                self.assertEqual([event["tool"] for event in events], ["rsync", "rsync"])
                self.assert_canonical_transport(events)
                self.assertNotIn(str(self.lehigh_identity), json.dumps(events))
                self.assert_canonical_dns()

    def test_child_explicit_lehigh_rejects_with_ambient_newark_before_transport(self):
        for selector in (("SITE=lehigh",), ("--set", "SITE", "lehigh")):
            for recipe, message in ((("fetch",), r"Newark.*only"),
                                    (("restore", "fixture"), r"Newark.*only"),
                                    (("ha-state", "light.synthetic"), "uncommissioned")):
                with self.subTest(selector=selector, recipe=recipe[0]):
                    self.assert_rejected(self.just_command(*selector, *recipe, child=True),
                                         {"SITE": "newark", "FIXTURE_ALLOW_TRANSPORT": "1"}, message)
                    self.assertEqual(self.records(self.dns_events), [])

    def test_child_transports_preserve_identity_path_with_spaces_and_quotes(self):
        quoted_state = self.base / "external state with 'single' and \"double\" quotes"
        shutil.copytree(self.state, quoted_state)
        self.identity = quoted_state / self.identity.relative_to(self.state)
        self.lehigh_identity = quoted_state / self.lehigh_identity.relative_to(self.state)
        self.state = quoted_state
        self.env["SMARTHOME_STATE_DIR"] = str(self.state)
        (self.checkout / ".ssh").unlink()
        (self.checkout / ".ssh").symlink_to(self.identity.parent, target_is_directory=True)
        for recipe, transport_count in (("fetch", 2), ("backup", 1)):
            with self.subTest(recipe=recipe):
                result = self.run_command(self.just_command("SITE=newark", recipe, child=True), env={
                    "SITE": "lehigh",
                    "FIXTURE_ALLOW_TRANSPORT": "1",
                })
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                events = self.records(self.events)
                self.assertEqual([event["tool"] for event in events], ["rsync"] * transport_count)
                self.assert_canonical_transport(events)
                self.assertNotIn(str(self.lehigh_identity), json.dumps(events))
                self.assert_canonical_dns()

        pin = self.write_host_pin(self.identity, self.ha["hostname"])
        command = self.shell_commands()[0]
        result = self.run_command(command, env={
            "FIXTURE_ALLOW_TRANSPORT": "1",
            "SMARTHOME_WIKI_DEPLOY_ACTIVE": "1",
        })
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        events = self.transport_events()
        self.assert_canonical_transport(events)
        self.assertIn("rsync", [event["tool"] for event in events])
        for event in events:
            arguments = event["args"]
            if event["tool"] == "rsync":
                arguments = shlex.split(arguments[arguments.index("-e") + 1])
            self.assert_pinned_host(arguments, pin)

    def test_legacy_config_transports_use_recovered_newark_pin(self):
        pin = self.write_host_pin(self.identity, self.ha["hostname"])
        backup = self.checkout / "new-hass-configs/backups/fixture"
        backup.mkdir(parents=True)
        (backup / "configuration.yaml").write_text("synthetic: true\n")
        for recipe, expected in (
            (("fetch",), ["rsync", "rsync"]),
            (("backup",), ["rsync"]),
            (("restore", "fixture"), ["rsync", "rsync", "ssh", "ssh"]),
        ):
            with self.subTest(recipe=recipe):
                result = self.run_command(self.just_command("SITE=newark", *recipe, child=True),
                                          env={"SITE": "lehigh", "FIXTURE_ALLOW_TRANSPORT": "1"},
                                          input_text="y\n")
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                events = self.transport_events()
                self.assertEqual([event["tool"] for event in events], expected)
                self.assert_canonical_transport(events)
                self.assert_canonical_dns()
                for event in events:
                    arguments = event["args"]
                    if event["tool"] == "rsync":
                        arguments = shlex.split(arguments[arguments.index("-e") + 1])
                    self.assert_pinned_host(arguments, pin)
                if recipe[0] == "restore":
                    self.assertEqual([event["args"][-1] for event in events if event["tool"] == "ssh"],
                                     ["ha core check", "ha core restart"])

    def test_legacy_config_transports_refuse_wrong_recovered_host_before_authentication(self):
        self.write_host_pin(self.identity, "fixture.example.invalid")
        for recipe in (("fetch",), ("backup",), ("restore", "fixture")):
            with self.subTest(recipe=recipe):
                self.assert_rejected(self.just_command(*recipe, child=True),
                                     {"FIXTURE_ALLOW_TRANSPORT": "1"}, "registered HA hostname")

    def prepare_priority_config_fixture(self):
        for name in ("jq", "find", "wc"):
            executable = shutil.which(name)
            if not executable:
                self.skipTest(f"{name} is required for the priority config validator")
            (self.bin / name).symlink_to(executable)
        module = ROOT / "new-hass-configs"
        component = self.checkout / "new-hass-configs"
        shutil.copytree(module / "zwave-device-configs", component / "zwave-device-configs")
        shutil.copy2(module / "sync-tools/test-zwave-device-configs.sh",
                     component / "sync-tools/test-zwave-device-configs.sh")

    def test_priority_config_publish_pins_each_transport(self):
        self.prepare_priority_config_fixture()
        pin = self.write_host_pin(self.identity, self.ha["hostname"])
        self.env.pop("SITE")
        for child, selector, environment, directory in (
            (False, (), {}, "/app_configs/core_zwave_js"),
            (True, ("SITE=newark",), {"SITE": "lehigh"}, "/addon_configs/core_zwave_js"),
        ):
            with self.subTest(directory=directory):
                command = self.just_command(*selector, "zwave-deploy-device-configs", child=child)
                result = self.run_command(command, env=environment | {
                    "FIXTURE_ALLOW_TRANSPORT": "1",
                    "FIXTURE_ZWAVE_CONFIG_ROOT": directory,
                })
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                events = self.transport_events()
                self.assertEqual([event["tool"] for event in events], ["ssh", "rsync", "ssh"])
                self.assert_canonical_transport(events)
                self.assert_canonical_dns()
                lookup, transfer, restart = [event["args"] for event in events]
                self.assertIn("if [ -d /app_configs/core_zwave_js ]", lookup[-1])
                self.assertIn("elif [ -d /addon_configs/core_zwave_js ]", lookup[-1])
                self.assertEqual(transfer[-2:], ["zwave-device-configs/",
                                                 f"root@{self.ha['hostname']}:{directory}/config/"])
                self.assertEqual(restart[-1], "ha apps restart core_zwave_js")
                self.assert_pinned_host(lookup, pin)
                self.assert_pinned_host(shlex.split(transfer[transfer.index("-e") + 1]), pin)
                self.assert_pinned_host(restart, pin)

    def test_priority_config_publish_refuses_wrong_site_and_wrong_pin(self):
        for child in (False, True):
            with self.subTest(child=child):
                self.assert_rejected(self.just_command("SITE=lehigh", "zwave-deploy-device-configs", child=child),
                                     {"FIXTURE_ALLOW_TRANSPORT": "1"}, r"Newark.*only")
                self.assertEqual(self.records(self.dns_events), [])
        self.write_host_pin(self.identity, "fixture.example.invalid")
        for child in (False, True):
            with self.subTest(child=child):
                self.assert_rejected(self.just_command("SITE=newark", "zwave-deploy-device-configs", child=child),
                                     {"FIXTURE_ALLOW_TRANSPORT": "1"}, "registered HA hostname")

    def test_priority_config_publish_stops_on_invalid_lookup_or_transfer_failure(self):
        self.prepare_priority_config_fixture()
        pin = self.write_host_pin(self.identity, self.ha["hostname"])
        command = self.just_command("SITE=newark", "zwave-deploy-device-configs")
        for environment, expected, diagnostic in (
            ({"FIXTURE_ZWAVE_CONFIG_PROBE_FAILURE": "1"}, ["ssh"], "Z-Wave app configuration directory not found"),
            ({"FIXTURE_ZWAVE_CONFIG_ROOT": ""}, ["ssh"], "Unexpected Z-Wave app configuration directory"),
            ({"FIXTURE_ZWAVE_CONFIG_ROOT": "/fixture/unexpected"}, ["ssh"], "Unexpected Z-Wave app configuration directory"),
            ({"FIXTURE_ZWAVE_CONFIG_ROOT": "/app_configs/core_zwave_js\n/addon_configs/core_zwave_js"},
             ["ssh"], "Unexpected Z-Wave app configuration directory"),
            ({"FIXTURE_ZWAVE_CONFIG_COPY_FAILURE": "1"}, ["ssh", "rsync"], "Synthetic Z-Wave config transfer failure"),
        ):
            with self.subTest(environment=environment):
                result = self.run_command(command, env=environment | {"FIXTURE_ALLOW_TRANSPORT": "1"})
                self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn(diagnostic, result.stderr)
                events = self.transport_events()
                self.assertEqual([event["tool"] for event in events], expected)
                self.assert_canonical_transport(events)
                self.assert_pinned_host(events[0]["args"], pin)

    def test_shell_refuses_unsafe_trust_files_before_opening_transport(self):
        path = self.write_host_pin(self.identity, self.ha["hostname"])
        command = self.shell_commands()[0]
        env = {"FIXTURE_ALLOW_TRANSPORT": "1", "SMARTHOME_WIKI_DEPLOY_ACTIVE": "1"}
        path.chmod(0o644)
        self.assert_rejected(command, env, "Unsafe site SSH trust file")
        other = path.with_name("other")
        path.rename(other)
        other.chmod(0o600)
        path.symlink_to(other)
        self.assert_rejected(command, env, "Unsafe site SSH trust file")
        path.unlink()
        path.write_text(f"{self.ha['hostname']} ssh-ed25519 invalid\n")
        path.chmod(0o600)
        self.assert_rejected(command, env, "registered HA hostname")

    def test_direct_shell_entrypoints_reject_site_and_environment_conflicts(self):
        scripts = (
            ("deploy-config.sh", "precheck"),
            ("deploy-config.sh", "needed"),
            ("deploy-config.sh", "apply"),
            ("deploy-config.sh", "deploy"),
            ("deploy-zwave-driver-hotfix.sh", "install"),
            ("deploy-zwave-driver-hotfix.sh", "remove"),
        )
        for script, action in scripts:
            command = [str(self.bin / "bash"), str(self.checkout / "new-hass-configs/sync-tools" / script), action]
            for name, environment, message in self.rejection_cases():
                with self.subTest(script=script, action=action, case=name):
                    self.assert_rejected(command, environment, message)

    def shell_commands(self):
        directory = self.checkout / "new-hass-configs/sync-tools"
        return (
            [str(self.bin / "bash"), str(directory / "deploy-config.sh"), "apply"],
            [str(self.bin / "bash"), str(directory / "deploy-zwave-driver-hotfix.sh"), "install"],
        )

    def test_wrong_mixed_empty_and_failed_dns_stop_before_shell_transports(self):
        for command in self.shell_commands():
            for mode in ("wrong", "mixed", "empty", "failed"):
                with self.subTest(script=command[1], dns=mode):
                    self.assert_rejected(command, {"FIXTURE_DNS_MODE": mode},
                                         "DNS does not match|hostname resolution failed")
                    self.assertEqual(self.records(self.dns_events), [{"host": self.ha["hostname"], "port": 8123}])

    def test_missing_dedicated_key_stops_before_dns_or_transport(self):
        self.identity.unlink()
        for command in self.shell_commands():
            with self.subTest(script=command[1]):
                self.assert_rejected(command, {}, "key missing|key is missing")
                self.assertEqual(self.records(self.dns_events), [])

    def assert_canonical_transport(self, events):
        self.assertTrue(events)
        for event in events:
            self.assertIn(event["tool"], {"ssh", "scp", "rsync"})
            arguments = event["args"]
            if event["tool"] == "rsync":
                ssh = shlex.split(arguments[arguments.index("-e") + 1])
                self.assertEqual(ssh[0], "ssh")
                self.assertIn("root@" + self.ha["hostname"] + ":", " ".join(arguments))
                arguments = ssh[1:]
            else:
                self.assertIn("root@" + self.ha["hostname"], arguments)
            self.assertEqual(arguments[arguments.index("-i") + 1], str(self.identity))
            self.assertIn("IdentitiesOnly=yes", arguments)
            self.assertIn("IdentityAgent=none", arguments)
            self.assertNotIn(self.ha["address"], arguments)

    def transport_events(self):
        events = []
        for event in self.records(self.events):
            if event["tool"] == "rsync" and "-e" not in event["args"]:
                # The initial candidate copy is local. Every remote transfer
                # must still supply and use the dedicated SSH transport.
                self.assertFalse(any(":" in argument for argument in event["args"]))
            else:
                events.append(event)
        return events

    def assert_canonical_dns(self):
        events = self.records(self.dns_events)
        self.assertTrue(events)
        for event in events:
            self.assertEqual(event, {"host": self.ha["hostname"], "port": 8123})

    def test_accepted_newark_shell_commands_use_only_canonical_key_and_hostname(self):
        canonical = {
            "HA_HOST": self.ha["hostname"],
            "HASS_HOST": "root@" + self.ha["hostname"],
            "HASS_SERVER": "http://" + self.ha["hostname"] + ":8123",
            "HASS_CONFIG_REMOTE": "root@" + self.ha["hostname"],
            "HA_PORT": "22",
            "HA_USER": "root",
            # Existing checkout links must continue to name the same key.
            "HASS_SSH_IDENTITY": str(self.checkout / ".ssh" / self.identity.name),
            "FIXTURE_ALLOW_TRANSPORT": "1",
            "SMARTHOME_WIKI_DEPLOY_ACTIVE": "1",
        }
        for command in self.shell_commands():
            with self.subTest(script=command[1]):
                result = self.run_command(command, env=canonical)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assert_canonical_transport(self.transport_events())
                self.assert_canonical_dns()

    def test_ssh_authentication_failure_stops_after_one_attempt(self):
        for command in self.shell_commands():
            with self.subTest(script=command[1]):
                result = self.run_command(command, env={
                    "FIXTURE_ALLOW_TRANSPORT": "1",
                    "FIXTURE_SSH_AUTH_FAILURE": "1",
                    "SMARTHOME_WIKI_DEPLOY_ACTIVE": "1",
                })
                self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn("Permission denied", result.stderr)
                events = self.records(self.events)
                self.assertEqual(len(events), 1, events)
                self.assertEqual(events[0]["tool"], "ssh")
                self.assert_canonical_transport(events)


if __name__ == "__main__":
    unittest.main()
