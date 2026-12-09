"""Use the workspace site registry without making Talos own site inventory."""
import importlib.util
from pathlib import Path
from .paths import REPO_ROOT

_spec = importlib.util.spec_from_file_location("smarthome_sites", REPO_ROOT / "tools/sites/config.py")
_sites = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_sites)


def require_newark(host=None, *, explicit=False):
    import click
    try:
        ctx = _sites.context(explicit=explicit)
        _sites.require_newark(ctx)
        if host is not None and host != ctx["ha_hostname"]:
            raise ValueError("Deployment host conflicts with SITE=newark")
    except ValueError as error:
        raise click.ClickException(str(error)) from None


def backup_root():
    return Path(_sites.context()["backup_root"]) / "addon-state"


def ha_identity():
    import click
    try:
        ctx = _sites.context()
        _sites.require_newark(ctx)
        return Path(ctx["ha_ssh_identity"])
    except ValueError as error:
        raise click.ClickException(str(error)) from None


def verify_ha_transport(host, port=22, user="root", identity=None):
    import click
    try:
        return _sites.verify_ha_ssh(_sites.context(), host=host, port=port, user=user, identity=identity)
    except ValueError as error:
        raise click.ClickException(str(error)) from None
