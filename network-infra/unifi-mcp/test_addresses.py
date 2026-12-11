"""Offline address lookup and reservation reconciliation acceptance tests."""
import contextlib
from datetime import date
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import addresses


class AddressInventoryTests(unittest.TestCase):
    today = date(2026, 12, 12)

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.snapshot_path = Path(temp.name) / "observations.json"
        self.plan = addresses.AddressPlan(addresses.context("newark"), self.today)
        self.snapshot = {
            "schema": 1,
            "site": "newark",
            "controller_host": "192.168.1.1",
            "controller_site_id": "default",
            "default_lan": "192.168.1.0/24",
            "observed_on": "2026-12-10",
            "source": "unifi-mcp",
            "complete": True,
            "reservations": [
                {"role": role, "address": ip} for role, ip in (
                    ("home-assistant", "192.168.1.163"),
                    ("nas", "192.168.1.66"),
                    ("label-printer", "192.168.1.192"),
                    ("canon-printer", "192.168.1.150"),
                    ("former-led-grid", "192.168.1.98"),
                    ("3d-printer", "192.168.1.118"),
                    ("thermostat", "192.168.1.19"),
                )
            ],
        }

    def compare(self, *, plan=None):
        self.snapshot_path.write_text(json.dumps(self.snapshot))
        plan = plan or self.plan
        saved = addresses.read_observation(self.snapshot_path, plan, self.today)
        with contextlib.redirect_stdout(io.StringIO()) as output:
            result = addresses.check(plan, *saved)
        return result, output.getvalue()

    def test_accepts_reservations_inside_and_below_dynamic_pool(self):
        result, output = self.compare()
        self.assertEqual(result, 0)
        self.assertIn("MATCH: 3d-printer 192.168.1.118, inside dynamic pool", output)
        self.assertIn("MATCH: thermostat 192.168.1.19, outside dynamic pool", output)
        self.assertIn("UniFi MCP (2026-12-10, 2 days old)", output)
        self.assertIn("routed-networks-and-services (2026-10-22, 51 days old)", output)

    def test_duplicate_fixed_address_and_reservation_mismatch(self):
        self.snapshot["reservations"][-1]["address"] = "192.168.1.118"
        result, output = self.compare()
        self.assertEqual(result, 1)
        self.assertIn("duplicate fixed address 192.168.1.118, 2 reservations", output)
        self.assertIn("thermostat expected 192.168.1.19, observed 192.168.1.118", output)
        self.assertIn("infrastructure-address-inventory (2026-10-22, 51 days old)", output)

    def test_reservations_cannot_use_gateway_or_broadcast(self):
        self.snapshot["reservations"] += [
            {"role": None, "address": address} for address in ("192.168.1.1", "192.168.6.255")
        ]
        result, output = self.compare()
        self.assertEqual(result, 1)
        self.assertIn("192.168.1.1 is not a usable reservation address", output)
        self.assertIn("192.168.6.255 is not a usable reservation address", output)

    def test_unmapped_owner_is_a_mismatch_at_a_known_reservation(self):
        self.snapshot["complete"] = False
        self.snapshot["reservations"][-1]["role"] = None
        result, output = self.compare()
        self.assertEqual(result, 1)
        self.assertIn("thermostat reservation at 192.168.1.19 has no matching owner", output)

    def test_partial_read_distinguishes_unknown_coverage(self):
        self.snapshot["complete"] = False
        self.snapshot["reservations"].pop()
        result, output = self.compare()
        self.assertEqual(result, 2)
        self.assertIn("UNKNOWN: thermostat", output)
        self.assertNotIn("MISMATCH", output)

    def test_shared_default_id_cannot_select_the_other_physical_controller(self):
        self.snapshot["controller_host"] = "192.168.8.1"
        with self.assertRaisesRegex(ValueError, "does not match the selected site"):
            self.compare()

    def test_lehigh_endpoint_does_not_imply_a_reservation(self):
        lehigh = addresses.AddressPlan(addresses.context("lehigh"), self.today)
        self.snapshot.update(site="lehigh", controller_host="192.168.8.1", default_lan="192.168.8.0/24", reservations=[])
        result, output = self.compare(plan=lehigh)
        self.assertEqual(result, 0)
        self.assertIn("No fixed-IP reservations in the saved observation", output)
        self.assertNotIn("MISMATCH", output)

    def test_entry_points_find_owner_pool_and_uplink_without_network(self):
        cases = [
            (["newark", "lookup", "192.168.1.118"], "Prusa 3D printer", "192.168.1.20 – 192.168.1.254"),
            (["newark", "lookup", "192.168.6.1"], "sintheta-printer", "192.168.6.6 – 192.168.6.254"),
            (["lehigh", "lookup", "192.168.8.137"], "Home Assistant", "192.168.8.6 – 192.168.8.254"),
            (["newark", "show"], "Core switch port 23 to gateway LAN", "FiOS ONT to gateway WAN1"),
            (["lehigh", "show"], "Gateway LAN port 2 — Wired Home Assistant host", "verify WAN settings on-site (unknown)"),
        ]
        for args, *expected in cases:
            with (self.subTest(args=args),
                  patch("socket.socket", side_effect=AssertionError("Socket opened by offline lookup")),
                  contextlib.redirect_stdout(io.StringIO()) as output):
                self.assertEqual(addresses.main(args), 0)
                for text in expected:
                    self.assertIn(text, output.getvalue())


if __name__ == "__main__":
    unittest.main()
