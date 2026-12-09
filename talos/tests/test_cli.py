from __future__ import annotations

import json
from unittest.mock import Mock

import pytest
from click.testing import CliRunner

from talos import cli


def test_lehigh_deployment_stops_before_deployment_code(monkeypatch, canonical_ha):
    monkeypatch.setenv("SITE", "lehigh")
    def unexpected(*args, **kwargs):
        raise AssertionError("Deployment code must not run")
    monkeypatch.setattr(cli.addons_runner, "run_enhanced_deployment", unexpected)
    result = CliRunner().invoke(cli.app, ["deploy", "--dry-run"])
    assert result.exit_code != 0
    assert "owns Newark configuration only" in result.output


def test_host_override_cannot_deploy_newark_sources_to_cabin(monkeypatch, canonical_ha):
    monkeypatch.setenv("SITE", "newark")
    result = CliRunner().invoke(cli.app, ["deploy", "--ha-host", "192.168.8.10", "--dry-run"])
    assert result.exit_code != 0
    assert "conflicts with SITE=newark" in result.output


@pytest.mark.parametrize(
    ("command", "module", "function"),
    [
        (["deploy", "--dry-run"], cli.addons_runner, "run_enhanced_deployment"),
        (["addons", "deploy", "--dry-run"], cli.addons_runner, "run_enhanced_deployment"),
        (["addon", "deploy", "fixture", "--dry-run"], cli.addon_builder, "deploy_addon"),
        (["addon", "deploy-external", "--dry-run"], cli.external_addon, "deploy_external_addon"),
        (["backup", "addon-state"], cli.addon_backup, "create_addon_state_backup"),
        (["config", "precheck"], cli.hass_config, "precheck"),
        (["config", "needed"], cli.hass_config, "deploy_needed"),
        (["config", "apply"], cli.hass_config, "apply"),
        (["addons", "run", "deploy"], cli.addons_runner, "run_recipes"),
    ],
)
def test_foreign_identity_is_rejected_before_cli_dispatch(
    monkeypatch, tmp_path, canonical_ha, command, module, function
):
    foreign = tmp_path / "foreign-key"
    foreign.write_text("synthetic")
    monkeypatch.setenv("HASS_SSH_IDENTITY", str(foreign))
    dispatch = Mock(side_effect=AssertionError("CLI dispatched with a foreign identity"))
    monkeypatch.setattr(module, function, dispatch)

    result = CliRunner().invoke(cli.app, command)

    assert result.exit_code != 0
    assert "identity override does not match the selected SITE" in result.output
    dispatch.assert_not_called()
    assert canonical_ha.dns_calls == []


@pytest.mark.parametrize(
    ("command", "module", "function"),
    [
        (["deploy"], cli.hass_config, "precheck"),
        (["addons", "deploy"], cli.addons_runner, "run_enhanced_deployment"),
        (["addon", "deploy", "fixture"], cli.addon_builder, "deploy_addon"),
        (["addon", "deploy-external"], cli.external_addon, "deploy_external_addon"),
        (["config", "apply"], cli.hass_config, "apply"),
        (["addons", "run", "deploy"], cli.addons_runner, "run_recipes"),
    ],
)
def test_live_deploy_commands_reject_implicit_site(monkeypatch, canonical_ha, command, module, function):
    monkeypatch.delenv("SITE")
    dispatch = Mock(side_effect=AssertionError("Deployment dispatched without an explicit site"))
    monkeypatch.setattr(module, function, dispatch)

    result = CliRunner().invoke(cli.app, command)

    assert result.exit_code != 0
    assert "requires explicit SITE" in result.output
    dispatch.assert_not_called()
    assert canonical_ha.dns_calls == []


def test_dev_command_invokes_run_dev(monkeypatch):
    called = {"count": 0}

    def fake_run_dev() -> int:
        called["count"] += 1
        return 0

    monkeypatch.setattr(cli.dev_mod, "run_dev", fake_run_dev)

    result = CliRunner().invoke(cli.app, ["dev"])

    assert result.exit_code == 0
    assert called["count"] == 1


def test_addon_names_json_outputs_manifest():
    result = CliRunner().invoke(cli.app, ["addon", "names", "--json"])

    assert result.exit_code == 0
    names = json.loads(result.output.strip())
    assert isinstance(names, list)
    for expected in ("grid-dashboard", "sonos-api", "printer"):
        assert expected in names
