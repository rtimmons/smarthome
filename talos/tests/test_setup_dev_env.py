from pathlib import Path


def test_setup_ssh_uses_shared_site_validation_and_dedicated_identity() -> None:
    script = (Path(__file__).parents[1] / "setup_dev_env.sh").read_text()
    section = script.split("# 5.", 1)[1].split("# 6.", 1)[0]

    assert 'source "$REPO_ROOT/new-hass-configs/sync-tools/ha-ssh.sh"' in section
    assert 'ssh "${HA_SSH_ARGS[@]}" -o ConnectTimeout=5 "$HASS_CONFIG_REMOTE"' in section
    assert 'if [ "${SITE:-newark}" = lehigh ]; then' in section
    assert "Skipping HA SSH: Lehigh is not commissioned" in section
    assert section.index("SITE:-newark") < section.index("source ") < section.index("HA_SSH_ERROR=$(ssh")
    assert "validation failed; no connection attempted" in section
    assert "~/.ssh/id_rsa.pub" not in script
    assert "HA_IDENTITY=" not in section
    assert "git rev-parse" not in section
    assert "Permission denied" in section
    assert "ha-ssh-key-copy" in section
    assert "no alternate credentials, hosts, or IP addresses will be tried" in section
