"""
Minimal deployment system tests that focus on what actually exists.

These tests verify the core deployment functionality without mocking
functions that don't exist.
"""

import subprocess

import click
import pytest
from unittest.mock import Mock
from talos import addon_builder
from talos.addon_builder import DeploymentError


class TestDeploymentError:
    """Test DeploymentError functionality."""
    
    def test_deployment_error_creation(self):
        """Test DeploymentError creation with context."""
        error = DeploymentError(
            "Deployment failed",
            error_type="DEPLOYMENT_FAILED",
            context={"step": "build", "command": "ha addon build"},
            troubleshooting_steps=["Check addon configuration", "Review build logs"]
        )
        
        assert str(error) == "Deployment failed"
        assert error.error_type == "DEPLOYMENT_FAILED"
        assert error.context["step"] == "build"
        assert len(error.troubleshooting_steps) == 2

    def test_deployment_error_display(self, capsys):
        """Test error display formatting."""
        error = DeploymentError(
            "Test error",
            error_type="TEST_ERROR",
            context={"addon": "test-addon"},
            troubleshooting_steps=["Step 1", "Step 2"]
        )
        
        error.display_error()
        captured = capsys.readouterr()
        
        assert "❌ Deployment Error" in captured.out
        assert "TEST_ERROR" in captured.out
        assert "Test error" in captured.out


class TestDeploymentValidation:
    """Test deployment validation functionality."""
    
    def test_validate_deployment_prerequisites_success(self, monkeypatch, canonical_ha):
        """Test successful prerequisite validation."""
        identity = str(canonical_ha.identity)
        monkeypatch.setenv("HASS_SSH_IDENTITY", identity)
        # Mock successful SSH and HA core checks
        mock_run = Mock(side_effect=[
            Mock(returncode=0, stdout="", stderr=""),  # SSH test succeeds
            Mock(returncode=0, stdout='{"result": "ok", "data": {"version": "2025.12.1"}}', stderr=""),  # HA core check succeeds
            Mock(returncode=0, stdout="Filesystem      Size  Used Avail Use% Mounted on\n/dev/sda1        100G   20G   77G  21% /", stderr="")  # Disk space check
        ])
        monkeypatch.setattr("subprocess.run", mock_run)
        
        # Should not raise an exception
        addon_builder.validate_deployment_prerequisites(canonical_ha.host, 22, "root")

        first_command = mock_run.call_args_list[0].args[0]
        assert first_command[:2] == ["ssh", "-i"]
        assert identity in first_command
        assert "IdentitiesOnly=yes" in first_command
        assert "IdentityAgent=none" in first_command
    
    def test_validate_deployment_prerequisites_auth_failure_requires_key_copy(self, monkeypatch, canonical_ha):
        """Authentication failures stop and point to the dedicated-key setup."""
        mock_run = Mock(
            side_effect=subprocess.CalledProcessError(
                255,
                ["ssh"],
                stderr="Permission denied (publickey)",
            )
        )
        monkeypatch.setattr("subprocess.run", mock_run)
        
        with pytest.raises(DeploymentError) as exc_info:
            addon_builder.validate_deployment_prerequisites(canonical_ha.host, 22, "root")

        error = exc_info.value
        assert error.error_type == "SSH_AUTHENTICATION_FAILED"
        assert any("just ha-ssh-key-copy" in step for step in error.troubleshooting_steps)
        assert not any("unlock 1Password" in step for step in error.troubleshooting_steps)
        assert mock_run.call_count == 1

    def test_validate_deployment_prerequisites_dns_failure_is_not_auth(self, monkeypatch, canonical_ha):
        """An SSH DNS failure after preflight preserves the selected hostname."""
        mock_run = Mock(
            side_effect=subprocess.CalledProcessError(
                255,
                ["ssh"],
                stderr=f"ssh: Could not resolve hostname {canonical_ha.host}",
            )
        )
        monkeypatch.setattr("subprocess.run", mock_run)

        with pytest.raises(DeploymentError) as exc_info:
            addon_builder.validate_deployment_prerequisites(canonical_ha.host, 22, "root")

        error = exc_info.value
        assert error.error_type == "SSH_HOSTNAME_RESOLUTION_FAILED"
        assert any("outside the Codex sandbox" in step for step in error.troubleshooting_steps)
        assert any("Do not substitute an IP" in step for step in error.troubleshooting_steps)
        assert any("id_ed25519_codex_smarthome" in step for step in error.troubleshooting_steps)
        assert not any("unlock 1Password" in step for step in error.troubleshooting_steps)
        assert mock_run.call_count == 1

    def test_home_assistant_transport_accepts_canonical_identity_override(self, monkeypatch, canonical_ha):
        monkeypatch.setenv("HASS_SSH_IDENTITY", str(canonical_ha.identity))

        assert addon_builder.ssh_transport_args(22) == [
            "-i", str(canonical_ha.identity),
            "-o", "IdentitiesOnly=yes",
            "-o", "IdentityAgent=none",
            "-p", "22",
        ]
        assert addon_builder.scp_transport_args(22) == [
            "-i", str(canonical_ha.identity),
            "-o", "IdentitiesOnly=yes",
            "-o", "IdentityAgent=none",
            "-P", "22",
        ]

    def test_home_assistant_transport_accepts_link_to_external_identity(
        self, monkeypatch, tmp_path, canonical_ha
    ):
        current = tmp_path / "linked" / ".ssh" / "id_ed25519_codex_smarthome"
        current.parent.mkdir(parents=True)
        current.symlink_to(canonical_ha.identity)
        monkeypatch.setenv("HASS_SSH_IDENTITY", str(current))

        assert addon_builder.ssh_transport_args(22)[:2] == ["-i", str(canonical_ha.identity)]

    @pytest.mark.parametrize("helper", [addon_builder.ssh_transport_args, addon_builder.scp_transport_args])
    def test_home_assistant_transport_rejects_foreign_identity(
        self, monkeypatch, tmp_path, canonical_ha, helper
    ):
        foreign = tmp_path / "foreign-key"
        foreign.write_text("synthetic")
        monkeypatch.setenv("HASS_SSH_IDENTITY", str(foreign))

        with pytest.raises(click.ClickException, match="identity override does not match"):
            helper(22)

    @pytest.mark.parametrize(
        ("stderr", "expected"),
        [
            ("sign_and_send_pubkey: agent refused operation", "SSH_AUTHENTICATION_FAILED"),
            ("Warning: Identity file /missing not accessible", "SSH_AUTHENTICATION_FAILED"),
            ("connect to host homeassistant.local port 22: Connection refused", "SSH_CONNECTION_FAILED"),
            ("Temporary failure in name resolution", "SSH_HOSTNAME_RESOLUTION_FAILED"),
        ],
    )
    def test_classify_ssh_failure(self, stderr, expected):
        assert addon_builder.classify_ssh_failure(stderr) == expected


class TestAddonDiscovery:
    """Test addon discovery functionality."""
    
    def test_discover_addons_returns_dict(self):
        """Test that discover_addons returns a dictionary."""
        addons = addon_builder.discover_addons()
        
        assert isinstance(addons, dict)
        # Should have at least some addons
        assert len(addons) > 0
        
        # Each addon should have required keys
        for addon_name, addon_data in addons.items():
            assert isinstance(addon_name, str)
            assert isinstance(addon_data, dict)


class TestUtilityFunctions:
    """Test utility functions."""
    
    def test_deployment_error_has_required_attributes(self):
        """Test that DeploymentError has all required attributes."""
        error = DeploymentError("Test message")
        
        # Check required attributes exist
        assert hasattr(error, 'error_type')
        assert hasattr(error, 'context')
        assert hasattr(error, 'troubleshooting_steps')
        assert hasattr(error, 'timestamp')
        assert hasattr(error, 'display_error')
        
        # Check default values
        assert error.error_type == "DEPLOYMENT_ERROR"
        assert error.context == {}
        assert error.troubleshooting_steps == []
    
    def test_deployment_error_with_all_parameters(self):
        """Test DeploymentError with all parameters."""
        context = {"addon": "test", "step": "build"}
        steps = ["Step 1", "Step 2"]
        
        error = DeploymentError(
            "Test message",
            error_type="CUSTOM_ERROR",
            context=context,
            troubleshooting_steps=steps
        )
        
        assert str(error) == "Test message"
        assert error.error_type == "CUSTOM_ERROR"
        assert error.context == context
        assert error.troubleshooting_steps == steps


@pytest.mark.unit
class TestBasicFunctionality:
    """Test basic functionality that should always work."""
    
    def test_addon_builder_module_imports(self):
        """Test that addon_builder module imports correctly."""
        # These should not raise ImportError
        from talos.addon_builder import DeploymentError, discover_addons, validate_deployment_prerequisites
        
        # Check they are callable
        assert callable(discover_addons)
        assert callable(validate_deployment_prerequisites)
    
    def test_deployment_error_inheritance(self):
        """Test that DeploymentError inherits from Exception."""
        error = DeploymentError("Test")
        
        assert isinstance(error, Exception)
        assert isinstance(error, DeploymentError)
    
    def test_module_has_required_exports(self):
        """Test that module exports required functions."""
        import talos.addon_builder as ab
        
        required_functions = [
            'discover_addons',
            'validate_deployment_prerequisites'
        ]
        
        required_classes = [
            'DeploymentError'
        ]
        
        for func_name in required_functions:
            assert hasattr(ab, func_name), f"Missing function: {func_name}"
            assert callable(getattr(ab, func_name)), f"Not callable: {func_name}"
        
        for class_name in required_classes:
            assert hasattr(ab, class_name), f"Missing class: {class_name}"
            assert isinstance(getattr(ab, class_name), type), f"Not a class: {class_name}"


@pytest.mark.parametrize("failure", ["scp", "ssh"])
def test_artifact_failure_stops_and_reports_phase(monkeypatch, tmp_path, failure, canonical_ha):
    calls = []
    def run(argv, **kwargs):
        calls.append(argv[0])
        if argv[0] == failure:
            raise subprocess.CalledProcessError(1, argv, output="", stderr="fixture failure")
        return subprocess.CompletedProcess(argv, 0, stdout="", stderr="")
    logs = Mock(return_value="fixture logs")
    monkeypatch.setattr(addon_builder, "run_cmd", run)
    monkeypatch.setattr(addon_builder, "get_addon_logs", logs)
    with pytest.raises(DeploymentError) as error:
        addon_builder.deploy_artifact(tmp_path / "fixture.tar.gz", "fixture", canonical_ha.host, 22, "root")
    assert error.value.error_type == ("UPLOAD_FAILED" if failure == "scp" else "REMOTE_DEPLOYMENT_FAILED")
    assert calls == (["scp"] if failure == "scp" else ["scp", "ssh"])
    assert logs.call_count == (0 if failure == "scp" else 1)


def test_internal_deploy_carries_manifest_policy_into_shared_engine(monkeypatch, tmp_path, canonical_ha):
    monkeypatch.setattr(addon_builder, "load_manifest", lambda: {})
    monkeypatch.setattr(addon_builder, "build_context", lambda *a: {
        "addon": {"slug": "fixture", "port": 3000, "deploy_health_path": "/ready", "disabled": True},
        "paths": {"remote_home": "/root", "remote_addons": "/addons"},
    })
    monkeypatch.setattr(addon_builder, "build_addon", lambda *a, **k: tmp_path / "fixture.tar.gz")
    run = Mock(return_value=subprocess.CompletedProcess([], 0, stdout="", stderr=""))
    monkeypatch.setattr(addon_builder, "run_cmd", run)
    addon_builder.deploy_addon("fixture", canonical_ha.host, 22, "root", False, validate_prereqs=False)
    assert run.call_args_list[0].args[0][-1] == f"root@{canonical_ha.host}:/root/fixture.tar.gz"
    script = run.call_args_list[1].args[0][-1]
    assert "HEALTH_PORT=3000" in script and "HEALTH_PATH=/ready" in script
    assert "DISABLED=true" in script
