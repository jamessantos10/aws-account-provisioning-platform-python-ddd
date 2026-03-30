from pathlib import Path

import yaml

from aws_account_provisioning.application.config import (
    AccessPoliciesConfig,
    AppConfig,
    EnvironmentsConfig,
    GuardrailsConfig,
    RetryConfig,
)
from aws_account_provisioning.domain.exceptions import ConfigurationError


class ConfigLoader:
    """Loads and validates YAML config files against Pydantic schemas. Supports hot-reload."""

    def __init__(self, base_path: Path) -> None:
        self._base_path = base_path
        self._config: AppConfig | None = None

    def load(self) -> AppConfig:
        self._config = self._build_config()
        return self._config

    def reload(self) -> AppConfig:
        self._config = self._build_config()
        return self._config

    @property
    def config(self) -> AppConfig:
        if self._config is None:
            raise RuntimeError("ConfigLoader.load() must be called before accessing config")
        return self._config

    def _build_config(self) -> AppConfig:
        environments = self._load_environments()
        guardrails = self._load_guardrails()
        access_policies = self._load_access_policies()
        return AppConfig(
            environments=environments,
            guardrails=guardrails,
            access_policies=access_policies,
        )

    def _load_yaml(self, filename: str) -> dict:
        path = self._base_path / filename
        if not path.exists():
            raise ConfigurationError(filename, f"File not found at {path}")
        try:
            with open(path) as f:
                return yaml.safe_load(f) or {}
        except yaml.YAMLError as exc:
            raise ConfigurationError(filename, str(exc)) from exc

    def _load_environments(self) -> EnvironmentsConfig:
        data = self._load_yaml("environments.yaml")
        try:
            return EnvironmentsConfig(**data)
        except Exception as exc:
            raise ConfigurationError("environments.yaml", str(exc)) from exc

    def _load_guardrails(self) -> GuardrailsConfig:
        data = self._load_yaml("guardrails.yaml")
        try:
            return GuardrailsConfig(**data)
        except Exception as exc:
            raise ConfigurationError("guardrails.yaml", str(exc)) from exc

    def _load_access_policies(self) -> AccessPoliciesConfig:
        data = self._load_yaml("access_policies.yaml")
        try:
            return AccessPoliciesConfig(**data)
        except Exception as exc:
            raise ConfigurationError("access_policies.yaml", str(exc)) from exc
