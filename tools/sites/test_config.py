import copy
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from config import ROOT, SiteError, context, load_registry, require_ha, require_newark, network_observations


class SiteTests(unittest.TestCase):
    def setUp(self):
        self.registry = load_registry()
        self.env = {"SMARTHOME_STATE_DIR": "/tmp/synthetic-smarthome-state"}

    def ctx(self, site="newark"):
        return context(site, env=self.env, registry=self.registry)

    def validate(self, registry):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "registry.json"
            path.write_text(json.dumps({"schema": 1, "sites": registry}))
            return load_registry(path)

    def test_default_is_newark_even_when_lan_is_unknown(self):
        self.assertEqual(context(env=self.env)["site"], "newark")
        self.assertEqual(self.ctx()["ha_host"], "root@hass.home.arpa")
        self.assertEqual(self.ctx()["ha_server"], "http://hass.home.arpa:8123")

    def test_invalid_site_has_no_default_or_path_fallback(self):
        for name in ("", "cabin", "LEHIGH", "../newark", "unknown"):
            with self.subTest(name=name), self.assertRaises(SiteError):
                self.ctx(name)

    def test_private_paths_are_disjoint_and_preserve_the_newark_key(self):
        a, b = self.ctx(), self.ctx("lehigh")
        for key in ("private_root", "inventory_root", "backup_root", "ha_ssh_identity", "ha_config_root", "unifi_credential_env", "unifi_audit_path"):
            self.assertNotEqual(a[key], b[key], key)
        self.assertEqual(a["ha_ssh_identity"], str(Path(self.env["SMARTHOME_STATE_DIR"]).resolve() / "tree/.ssh/id_ed25519_codex_smarthome"))
        self.assertIn("/tree/sites/lehigh/ssh/", b["ha_ssh_identity"])

    def test_uncommissioned_lehigh_cannot_contact_ha(self):
        self.registry["lehigh"]["home_assistant"].update(commissioned=False, hostname=None, address=None)
        with patch("config.socket.getaddrinfo") as dns, self.assertRaisesRegex(SiteError, "uncommissioned"):
            require_ha(self.ctx("lehigh"), resolve=True)
        dns.assert_not_called()

    def test_cabin_http_port_controls_url_and_dns_preflight(self):
        ha = self.registry["lehigh"]["home_assistant"]
        ha.update(commissioned=True, hostname="cabin.example.invalid", address="192.168.8.50")
        for port, authority in ((80, ha["hostname"]), (8080, f"{ha['hostname']}:8080")):
            with self.subTest(port=port):
                ha["http_port"] = port
                ctx = self.ctx("lehigh")
                self.assertEqual(ctx["ha_server"], f"http://{authority}")
                answer = (socket.AF_INET, socket.SOCK_STREAM, 6, "", (ha["address"], port))
                with patch("config.socket.getaddrinfo", return_value=[answer]) as dns:
                    require_ha(ctx, resolve=True)
                dns.assert_called_once_with(ha["hostname"], port, type=socket.SOCK_STREAM)

    def test_invalid_http_port_is_rejected(self):
        for port in (0, 65536, True, "80", None):
            self.registry["lehigh"]["home_assistant"]["http_port"] = port
            with self.subTest(port=port), self.assertRaisesRegex(SiteError, "invalid HA HTTP port"):
                self.validate(self.registry)

    def test_site_subnets_and_keys_cannot_overlap(self):
        for mutation in ("lan", "key", "config", "credential", "address", "mdns"):
            registry = copy.deepcopy(self.registry)
            ha = registry["lehigh"]["home_assistant"]
            if mutation == "lan": registry["lehigh"]["lan"] = "192.168.1.0/24"
            if mutation == "key": ha["ssh_identity"] = registry["newark"]["home_assistant"]["ssh_identity"]
            if mutation == "config": ha["config_root"] = "new-hass-configs"
            if mutation == "credential": registry["lehigh"]["unifi"]["credential_env"] = "UBIQUITI_API_KEY"
            if mutation == "address": ha["address"] = "192.168.1.163"
            if mutation == "mdns": ha["hostname"] = "homeassistant.local"
            with self.subTest(mutation=mutation), self.assertRaises(SiteError):
                self.validate(registry)

    def test_state_inside_checkout_is_refused(self):
        with self.assertRaises(SiteError):
            context(env={"SMARTHOME_STATE_DIR": str(ROOT / "scratch-state")})

    def test_matching_dns_passes_and_wrong_site_or_mixed_dns_fails(self):
        ctx = self.ctx()
        def answer(address):
            return (2, 1, 6, "", (address, 8123))
        with patch("config.socket.getaddrinfo", return_value=[answer(ctx["ha_address"])]):
            require_ha(ctx, resolve=True)
        for addresses in (["192.168.8.10"], [ctx["ha_address"], "192.168.8.10"], []):
            with patch("config.socket.getaddrinfo", return_value=list(map(answer, addresses))), self.assertRaises(SiteError):
                require_ha(ctx, resolve=True)

    def test_dns_failure_never_retries_with_numeric_address(self):
        with patch("config.socket.getaddrinfo", side_effect=OSError) as dns, self.assertRaisesRegex(SiteError, "no credential or IP fallback"):
            require_ha(self.ctx(), resolve=True)
        self.assertEqual(dns.call_count, 1)

    def test_legacy_workflow_rejects_site_and_endpoint_conflicts(self):
        with self.assertRaises(SiteError): require_newark(self.ctx("lehigh"), {})
        for name in ("HA_HOST", "HASS_HOST", "HASS_SERVER", "HASS_CONFIG_REMOTE"):
            with self.subTest(name=name), self.assertRaises(SiteError):
                require_newark(self.ctx(), {name: "synthetic-other-site"})

    def test_network_observation_does_not_select_site_or_invent_success(self):
        def run(command, **kwargs):
            output = "inet 192.168.8.177 netmask 0xffffff00" if command == ["ifconfig"] else "Operation not permitted"
            return subprocess.CompletedProcess(command, 0 if command == ["ifconfig"] else 1, output, "")
        result = network_observations(self.ctx("lehigh"), runner=run)
        self.assertEqual(result["matching_interface_addresses"], ["192.168.8.177"])
        self.assertFalse(result["observations"]["default_route"]["ok"])
        self.assertEqual(result["selected_site"], "lehigh")

    def test_just_site_parameter_and_environment_select_same_context(self):
        for env_site, args, expected in (
            (None, [], "newark"), ("lehigh", [], "lehigh"),
            (None, ["SITE=lehigh"], "lehigh"),
            ("newark", ["SITE=lehigh"], "lehigh"),
            ("lehigh", ["SITE=newark"], "newark"),
        ):
            env = dict(os.environ)
            env.pop("SITE", None)
            if env_site is not None: env["SITE"] = env_site
            result = subprocess.run(["just", *args, "site-info"], env=env, cwd=ROOT, capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["site"], expected)




if __name__ == "__main__":
    unittest.main()
