"""Exercise site guards at the authenticated subprocess boundaries, fully offline."""
import socket
import subprocess
from unittest.mock import Mock

import click
import pytest

from talos import addon_backup, addon_builder


OPERATIONS = ("backup-ssh", "backup-scp", "logs", "core", "prerequisites", "artifact")


def invoke_transport(operation, tmp_path, host, port=22, user="root", identity=None):
    if operation.startswith("backup-"):
        transport = addon_backup.SshTransport(host, port, user, identity_file=identity)
        if operation == "backup-ssh":
            return transport.ssh("ha core info --raw-json")
        return transport.scp_from("/backup/fixture.tar", tmp_path / "fixture.tar")
    if operation == "logs":
        return addon_builder.get_addon_logs(host, port, user, "local_fixture")
    if operation == "core":
        return addon_builder.check_ha_core_status(host, port, user)
    if operation == "prerequisites":
        return addon_builder.validate_deployment_prerequisites(host, port, user)
    if operation == "artifact":
        return addon_builder.deploy_artifact(tmp_path / "fixture.tar.gz", "fixture", host, port, user)
    raise AssertionError(f"Unknown transport operation: {operation}")


@pytest.mark.parametrize("operation", OPERATIONS)
@pytest.mark.parametrize(
    ("rejection", "message"),
    [
        ("lehigh", "owns Newark configuration only"),
        ("invalid-site", "SITE must be newark or lehigh"),
        ("mdns-host", "destination conflicts"),
        ("foreign-host", "destination conflicts"),
        ("registered-ip", "destination conflicts"),
        ("wrong-port", "destination conflicts"),
        ("wrong-user", "destination conflicts"),
        ("foreign-key", "identity override does not match"),
        ("missing-key", "ha-ssh-key-copy"),
        ("foreign-dns", "DNS does not match"),
        ("mixed-dns", "DNS does not match"),
        ("empty-dns", "DNS does not match"),
        ("dns-failure", "hostname resolution failed"),
    ],
)
def test_direct_transports_reject_before_any_subprocess(
    monkeypatch, tmp_path, canonical_ha, operation, rejection, message
):
    host, port, user = canonical_ha.host, 22, "root"
    if rejection == "lehigh":
        monkeypatch.setenv("SITE", "lehigh")
    elif rejection == "invalid-site":
        monkeypatch.setenv("SITE", "unregistered")
    elif rejection == "mdns-host":
        host = "homeassistant.local"
    elif rejection == "foreign-host":
        host = "foreign.example"
    elif rejection == "registered-ip":
        host = canonical_ha.address
    elif rejection == "wrong-port":
        port = 2222
    elif rejection == "wrong-user":
        user = "operator"
    elif rejection == "foreign-key":
        foreign = tmp_path / "foreign-key"
        foreign.write_text("synthetic")
        monkeypatch.setenv("HASS_SSH_IDENTITY", str(foreign))
    elif rejection == "missing-key":
        canonical_ha.identity.unlink()
    else:
        def rejected_dns(*args, **kwargs):
            if rejection == "dns-failure":
                raise socket.gaierror("synthetic DNS failure")
            addresses = {
                "foreign-dns": ["192.0.2.45"],
                "mixed-dns": [canonical_ha.address, "192.0.2.45"],
                "empty-dns": [],
            }[rejection]
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, 8123)) for address in addresses]
        monkeypatch.setattr(socket, "getaddrinfo", rejected_dns)

    run = Mock(side_effect=AssertionError("Rejected transport reached subprocess"))
    monkeypatch.setattr(subprocess, "run", run)
    with pytest.raises(click.ClickException, match=message):
        invoke_transport(operation, tmp_path, host, port, user)
    run.assert_not_called()


@pytest.mark.parametrize("operation", ["backup-ssh", "backup-scp"])
def test_backup_transport_rejects_foreign_explicit_identity(
    monkeypatch, tmp_path, canonical_ha, operation
):
    foreign = tmp_path / "foreign-key"
    foreign.write_text("synthetic")
    run = Mock(side_effect=AssertionError("Foreign identity reached subprocess"))
    monkeypatch.setattr(subprocess, "run", run)

    with pytest.raises(click.ClickException, match="identity override does not match"):
        invoke_transport(operation, tmp_path, canonical_ha.host, identity=foreign)

    run.assert_not_called()
    assert canonical_ha.dns_calls == []


@pytest.mark.parametrize("operation", OPERATIONS)
@pytest.mark.parametrize(
    ("variable", "value"),
    [
        ("HA_HOST", "foreign.example"),
        ("HASS_HOST", "root@foreign.example"),
        ("HASS_SERVER", "http://foreign.example:8123"),
        ("HASS_CONFIG_REMOTE", "root@foreign.example"),
        ("HA_PORT", "2222"),
        ("HA_USER", "operator"),
    ],
)
def test_direct_transports_reject_conflicting_environment(
    monkeypatch, tmp_path, canonical_ha, operation, variable, value
):
    monkeypatch.setenv(variable, value)
    run = Mock(side_effect=AssertionError("Conflicting environment reached subprocess"))
    monkeypatch.setattr(subprocess, "run", run)

    with pytest.raises(click.ClickException, match=f"{variable} conflicts with SITE=newark"):
        invoke_transport(operation, tmp_path, canonical_ha.host)

    run.assert_not_called()
    assert canonical_ha.dns_calls == []


@pytest.mark.parametrize("operation", OPERATIONS)
def test_canonical_transports_pass_verified_identity_and_hostname_to_real_argv(
    monkeypatch, tmp_path, canonical_ha, operation
):
    calls = []

    def run(argv, **kwargs):
        calls.append((argv, kwargs))
        stdout = '{"result":"ok","data":{"version":"2026.1.0"}}'
        return subprocess.CompletedProcess(argv, 0, stdout, "")

    monkeypatch.setattr(subprocess, "run", run)
    invoke_transport(operation, tmp_path, canonical_ha.host)

    assert len(calls) == {"prerequisites": 3, "artifact": 2}.get(operation, 1)
    assert canonical_ha.dns_calls
    for argv, kwargs in calls:
        assert argv[0] in {"ssh", "scp"}
        assert argv[argv.index("-i") + 1] == str(canonical_ha.identity)
        assert "IdentitiesOnly=yes" in argv
        assert "IdentityAgent=none" in argv
        port_flag = "-P" if argv[0] == "scp" else "-p"
        assert argv[argv.index(port_flag) + 1] == "22"
        destinations = [arg for arg in argv if arg.startswith("root@")]
        assert len(destinations) == 1
        assert destinations[0].split(":", 1)[0] == f"root@{canonical_ha.host}"
        assert kwargs["check"] is True


@pytest.mark.parametrize("phase", ["scp", "ssh"])
@pytest.mark.parametrize(
    ("stderr", "error_type"),
    [
        ("Permission denied (publickey)", "SSH_AUTHENTICATION_FAILED"),
        ("Could not resolve hostname hass.home.arpa", "SSH_HOSTNAME_RESOLUTION_FAILED"),
    ],
)
def test_artifact_transport_failure_does_not_retry_for_logs_or_fallback(
    monkeypatch, tmp_path, canonical_ha, phase, stderr, error_type
):
    calls = []

    def run(argv, **kwargs):
        calls.append(argv)
        if argv[0] == phase:
            raise subprocess.CalledProcessError(255, argv, output="", stderr=stderr)
        return subprocess.CompletedProcess(argv, 0, "", "")

    monkeypatch.setattr(subprocess, "run", run)
    with pytest.raises(addon_builder.DeploymentError) as error:
        invoke_transport("artifact", tmp_path, canonical_ha.host)

    assert [argv[0] for argv in calls] == (["scp"] if phase == "scp" else ["scp", "ssh"])
    if phase == "ssh":
        assert error.value.error_type == error_type
    for argv in calls:
        assert argv[argv.index("-i") + 1] == str(canonical_ha.identity)
        assert "IdentityAgent=none" in argv
