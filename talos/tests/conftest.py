from pathlib import Path
import socket
from types import SimpleNamespace

import pytest

from talos import site_context


@pytest.fixture
def canonical_ha(monkeypatch, tmp_path):
    """A selected site with temporary state and DNS, retaining the real guards."""
    monkeypatch.setenv("SITE", "newark")
    monkeypatch.setenv("SMARTHOME_STATE_DIR", str(tmp_path / "controller-state"))
    for name in (
        "HA_HOST", "HA_PORT", "HA_USER", "HASS_HOST", "HASS_SERVER",
        "HASS_CONFIG_REMOTE", "HASS_SSH_IDENTITY",
    ):
        monkeypatch.delenv(name, raising=False)

    ctx = site_context._sites.context()
    identity = Path(ctx["ha_ssh_identity"])
    identity.parent.mkdir(parents=True)
    identity.write_text("synthetic test key; never used for authentication\n")
    dns_calls = []

    def registered_dns(host, port, *, type):
        dns_calls.append((host, port, type))
        assert (host, port, type) == (ctx["ha_hostname"], 8123, socket.SOCK_STREAM)
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ctx["ha_address"], port))]

    monkeypatch.setattr(socket, "getaddrinfo", registered_dns)
    return SimpleNamespace(
        host=ctx["ha_hostname"], address=ctx["ha_address"],
        identity=identity, dns_calls=dns_calls,
    )
