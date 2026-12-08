"""Check registration and audit boundaries without any stored credentials."""

from contextlib import redirect_stderr, redirect_stdout
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import preflight


class PreflightTests(unittest.TestCase):
    def test_template_selects_both_sites_with_only_expected_credential_names(self):
        with (
            patch.object(preflight, "check_tool_list") as check_tools,
            tempfile.TemporaryDirectory() as state,
            patch.dict("os.environ", {"SMARTHOME_STATE_DIR": state}),
            redirect_stdout(io.StringIO()) as output,
        ):
            preflight.preflight(preflight.DIRECTORY / "codex.toml")
        self.assertEqual(
            [call.args[:2] for call in check_tools.call_args_list],
            [("newark", "UBIQUITI_API_KEY"), ("lehigh", "UBIQUITI_LEHIGH_API_KEY")],
        )
        self.assertIn("tree/sites/newark/unifi/audit.jsonl", output.getvalue())
        self.assertIn("tree/sites/lehigh/unifi/audit.jsonl", output.getvalue())

    def test_lehigh_requires_the_named_absolute_site_bound_launcher(self):
        base = {"command": str(preflight.LAUNCHER), "env": {"SITE": "lehigh"}}
        invalid = (
            None,
            base | {"command": "network-infra/unifi-mcp/run.sh"},
            base | {"env": {}},
            base | {"env": {"SITE": "newark"}},
            base | {"env": {"SITE": "lehigh", "UBIQUITI_API_KEY": "synthetic-other-key"}},
            base | {"env_vars": ["UBIQUITI_API_KEY"]},
            base | {"args": ["--check"]},
            base | {"enabled": False},
        )
        for registration in invalid:
            with self.subTest(registration=registration), self.assertRaises(preflight.PreflightError):
                preflight.check_registration("unifi_lehigh", registration, "lehigh", "UBIQUITI_LEHIGH_API_KEY")

    def test_symlink_to_another_sites_audit_is_rejected_before_startup(self):
        with tempfile.TemporaryDirectory() as state:
            sites = Path(state) / "tree/sites"
            (sites / "lehigh").mkdir(parents=True)
            (sites / "lehigh/unifi").symlink_to(sites / "newark/unifi", target_is_directory=True)
            with (
                patch.dict("os.environ", {"SMARTHOME_STATE_DIR": state}),
                patch.object(preflight, "check_tool_list") as check_tools,
                self.assertRaisesRegex(preflight.PreflightError, "unifi_lehigh: audit path"),
            ):
                preflight.preflight(preflight.DIRECTORY / "codex.toml")
            check_tools.assert_not_called()

    def test_malformed_owner_file_diagnostic_omits_input(self):
        with tempfile.TemporaryDirectory() as scratch:
            config = Path(scratch) / "codex.toml"
            config.write_text('UBIQUITI_API_KEY = "synthetic-secret-with-invalid-toml\n')
            with patch("sys.argv", ["preflight.py", str(config)]), redirect_stderr(io.StringIO()) as errors:
                self.assertEqual(preflight.main(), 1)
        self.assertIn("TOMLDecodeError", errors.getvalue())
        self.assertNotIn("synthetic-secret-with-invalid-toml", errors.getvalue())
