import ipaddress
import json
import subprocess
import unittest
from unittest.mock import Mock, patch

import acceptance as probe
from config import load_registry


def completed(stdout):
    return subprocess.CompletedProcess([], 0, stdout, "")


class AcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.registry = load_registry()
        self.client = probe.Client("en0", "192.168.8.42", "192.168.8.1", ipaddress.IPv4Network("192.168.8.0/24"))

    def test_wrong_gateway_stops_before_any_dns_or_app_requests(self):
        with (
            patch.object(probe.sys, "platform", "darwin"),
            patch.object(probe, "route", return_value={"gateway": "192.168.8.1", "interface": "en0"}),
            patch.object(probe, "command") as command,
            patch.object(probe, "tcp_connect") as connection,
        ):
            report = probe.run("newark", "baseline", self.registry)
        self.assertFalse(report["ok"])
        self.assertEqual(report["checks"][0]["result"], "wrong_default_gateway")
        command.assert_not_called()
        connection.assert_not_called()

    def test_only_default_routes_interface_supplies_the_source_address(self):
        interface = "en0: flags=8863<UP> mtu 1500\n\tinet 192.168.8.42 netmask 0xffffff00\n"
        with (
            patch.object(probe.sys, "platform", "darwin"),
            patch.object(probe, "route", return_value={"gateway": "192.168.8.1", "interface": "en0"}),
            patch.object(probe, "command", return_value=completed(interface)) as command,
        ):
            self.assertEqual(probe.Client.verify(self.registry["lehigh"]), self.client)
        command.assert_called_once_with("/sbin/ifconfig", "en0")

    def test_dhcp_evidence_is_separate_from_source_route(self):
        reply = "yiaddr = 192.168.8.42\ndomain_name_server (ip_mult): {192.168.8.1, 192.0.2.1}\n"
        with patch.object(probe, "command", return_value=completed(reply)):
            self.assertEqual(self.client.dhcp_dns(), "different_or_missing_resolver")
        with patch.object(probe, "command", return_value=completed("")):
            self.assertEqual(self.client.dhcp_dns(), "lease_unavailable")

    def test_remote_destination_route_cannot_escape_through_a_tunnel(self):
        with (
            patch.object(probe, "route", return_value={"gateway": "192.168.8.1", "interface": "utun7"}),
            patch.object(probe, "command") as command,
            self.assertRaisesRegex(probe.ProbeError, "unexpected_destination_route"),
        ):
            probe.gateway_lookup(self.client, "192.168.1.1", "hass.home.arpa", "udp")
        command.assert_not_called()

    def test_wire_dns_distinguishes_nxdomain_truncation_and_an_unrelated_answer(self):
        header = ";; ->>HEADER<<- opcode: QUERY, status: {}, id: 1\n;; flags: qr {}; QUERY: 1\n"
        name = "hass.home.arpa"
        reply = probe.parse_dns(header.format("NXDOMAIN", "rd ra"), name)
        self.assertEqual(reply, probe.DNSReply("NXDOMAIN", set()))
        for flags, answer, error in [
            ("rd ra tc", "", "truncated_dns_reply"),
            ("rd ra", "other.home.arpa. 1 IN A 192.168.1.163", "unexpected_dns_answer"),
        ]:
            with self.subTest(flags=flags, answer=answer), self.assertRaisesRegex(probe.ProbeError, error):
                probe.parse_dns(header.format("NOERROR", flags) + answer, name)

    def test_wire_dns_binds_the_client_and_udp_cannot_fall_back_to_tcp(self):
        name = "hass.home.arpa"
        response = (
            ";; ->>HEADER<<- opcode: QUERY, status: NOERROR, id: 1\n"
            ";; flags: qr rd ra; QUERY: 1\n"
            "hass.home.arpa. 1 IN A 192.168.1.163\n"
        )
        with (
            patch.object(self.client, "verify_route") as route,
            patch.object(probe, "command", return_value=completed(response)) as command,
        ):
            for transport, flag in [("udp", "+notcp"), ("tcp", "+tcp")]:
                reply = probe.gateway_lookup(self.client, "192.168.1.1", name, transport)
                self.assertEqual(reply.addresses, {ipaddress.ip_address("192.168.1.163")})
                args = command.call_args.args
                self.assertEqual(args[:7], ("/usr/bin/dig", "-4", "-b", self.client.address,
                                            "@192.168.1.1", f"{name}.", "A"))
                self.assertIn(flag, args)
                self.assertIn("+ignore", args)
                route.assert_called_with("192.168.1.1")

    def test_exact_private_dns_rejects_a_matching_answer_with_an_extra_address(self):
        report = probe.Report("lehigh", "shared")
        address = ipaddress.ip_address("192.168.1.163")
        wire = probe.DNSReply("NOERROR", {address})
        with (
            patch.object(probe, "system_lookup", return_value={address, ipaddress.ip_address("fd42::1")}),
            patch.object(probe, "gateway_lookup", return_value=wire),
        ):
            probe.dns_checks(report, self.client, "hass.home.arpa", str(address))
        self.assertEqual([row["status"] for row in report.checks], ["fail", "pass", "pass"])
        self.assertNotIn("fd42::1", json.dumps(report.as_dict()))

    def test_https_pins_connect_address_without_disabling_certificate_verification(self):
        with (
            patch.object(self.client, "verify_route"),
            patch.object(probe, "command", return_value=completed("403 0.010000")) as command,
        ):
            result = probe.http_request(self.client, "server.example", "192.0.2.1", 443, "https")
        self.assertEqual(result, (403, True, None))
        args = command.call_args.args
        self.assertEqual(args[:2], ("/usr/bin/curl", "-q"))
        self.assertIn("server.example:443:192.0.2.1", args)
        self.assertIn(self.client.address, args)
        self.assertIn("*", args)
        self.assertNotIn("--insecure", args)
        self.assertNotIn("--location", args)

    def test_baseline_records_remote_dns_failure_and_proxy_denial_shared_stage_fails(self):
        local_address = ipaddress.ip_address(self.registry["lehigh"]["home_assistant"]["address"])
        public = {ipaddress.ip_address("93.184.215.14")}
        local = self.registry["lehigh"]["home_assistant"]["hostname"]
        lookups = {probe.PUBLIC_HOST: public, local: {local_address}}
        client = Mock(gateway=self.client.gateway)
        client.dhcp_dns.return_value = "lease_unavailable"

        def dns(_, resolver, name, transport):
            addresses = lookups.get(name, set())
            return probe.DNSReply("NOERROR" if addresses else "NXDOMAIN", addresses)

        def http(_, name, address, port, scheme):
            return (403, True, None) if name == "wiki.home.rytim.com" else (200, scheme == "https", None)

        with (
            patch.object(probe.Client, "verify", return_value=client),
            patch.object(probe, "system_lookup", side_effect=lambda name: lookups.get(name, set())),
            patch.object(probe, "gateway_lookup", side_effect=dns),
            patch.object(probe, "tcp_connect"),
            patch.object(probe, "http_request", side_effect=http),
        ):
            baseline = probe.run("lehigh", "baseline", self.registry)
            shared = probe.run("lehigh", "shared", self.registry)
        self.assertTrue(baseline["ok"])
        self.assertFalse(shared["ok"])
        self.assertEqual(baseline["destination_observation"], "not_collected")
        self.assertTrue(all(row["status"] == "observed" for row in baseline["checks"]
                            if row.get("rcode") == "NXDOMAIN" or row.get("http_status") == 403))
        self.assertNotIn(self.client.address, json.dumps(baseline))


if __name__ == "__main__":
    unittest.main()
