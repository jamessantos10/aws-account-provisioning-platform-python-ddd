from pathlib import Path

import pytest

from aws_account_provisioning.domain.exceptions import ConfigurationError
from aws_account_provisioning.infrastructure.config.loader import ConfigLoader


class TestConfigLoader:
    def test_loads_valid_config(self):
        loader = ConfigLoader(Path("config"))
        config = loader.load()
        assert config.environments.dev is not None
        assert config.guardrails.prod is not None
        assert config.access_policies.hml is not None

    def test_reload_returns_same_structure(self):
        loader = ConfigLoader(Path("config"))
        config1 = loader.load()
        config2 = loader.reload()
        assert config1.environments.dev.email_template == config2.environments.dev.email_template

    def test_missing_file_raises(self, tmp_path):
        loader = ConfigLoader(tmp_path)
        with pytest.raises(ConfigurationError) as exc_info:
            loader.load()
        assert "environments.yaml" in str(exc_info.value)

    def test_malformed_yaml_raises(self, tmp_path):
        (tmp_path / "environments.yaml").write_text("not: valid: yaml: [")
        with pytest.raises(ConfigurationError):
            ConfigLoader(tmp_path)._load_yaml("environments.yaml")

    def test_workflow_steps_ordered(self):
        loader = ConfigLoader(Path("config"))
        config = loader.load()
        steps = config.environments.dev.workflow_steps
        assert steps[0].handler == "create_account"
