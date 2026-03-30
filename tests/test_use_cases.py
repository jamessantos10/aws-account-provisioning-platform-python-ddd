"""Unit tests for use cases using mocks — no AWS credentials required."""
from datetime import datetime, timezone
from typing import Optional
from unittest.mock import MagicMock, patch

import pytest

from aws_account_provisioning.application.use_cases import (
    GetProvisioningStatusUseCase,
    ProvisionAccountUseCase,
    ProvisioningRequest,
)
from aws_account_provisioning.domain.entities import ProvisioningRecord
from aws_account_provisioning.domain.exceptions import AccountNotFoundError
from aws_account_provisioning.domain.repositories import ProvisioningRepository
from aws_account_provisioning.domain.value_objects import (
    AccountId,
    AccountName,
    EnvironmentType,
    ProvisioningStatus,
)


class InMemoryRepository(ProvisioningRepository):
    def __init__(self):
        self._store: dict[str, ProvisioningRecord] = {}

    def save(self, record: ProvisioningRecord) -> None:
        self._store[record.account_name.value] = record

    def update(self, record: ProvisioningRecord) -> None:
        self._store[record.account_name.value] = record

    def find_by_account_name(self, name: AccountName) -> Optional[ProvisioningRecord]:
        return self._store.get(name.value)

    def list_all(self) -> list[ProvisioningRecord]:
        return list(self._store.values())


def make_logger():
    logger = MagicMock()
    logger.bind.return_value = logger
    return logger


def make_config():
    from pathlib import Path
    from aws_account_provisioning.infrastructure.config.loader import ConfigLoader
    loader = ConfigLoader(Path("config"))
    return loader.load()


class TestProvisionAccountUseCase:
    def test_creates_pending_record(self):
        repo = InMemoryRepository()
        orchestrator = MagicMock()
        config = make_config()
        logger = make_logger()

        use_case = ProvisionAccountUseCase(repo, orchestrator, config, logger)
        result = use_case.execute(ProvisioningRequest("new-account", "dev"))

        assert result.account_name == "new-account"
        record = repo.find_by_account_name(AccountName("new-account"))
        assert record is not None

    def test_idempotent_for_success(self):
        repo = InMemoryRepository()
        now = datetime.now(timezone.utc)
        existing = ProvisioningRecord(
            account_name=AccountName("existing"),
            environment=EnvironmentType.DEV,
            correlation_id="old-corr",
            status=ProvisioningStatus.SUCCESS,
            created_at=now,
            updated_at=now,
            account_id=AccountId("123456789012"),
        )
        repo.save(existing)

        orchestrator = MagicMock()
        config = make_config()
        logger = make_logger()

        use_case = ProvisionAccountUseCase(repo, orchestrator, config, logger)
        result = use_case.execute(ProvisioningRequest("existing", "dev"))

        assert result.status == "success"
        orchestrator.run.assert_not_called()

    def test_orchestrator_failure_marks_failed(self):
        repo = InMemoryRepository()
        orchestrator = MagicMock()
        orchestrator.run.side_effect = RuntimeError("boom")
        config = make_config()
        logger = make_logger()

        use_case = ProvisionAccountUseCase(repo, orchestrator, config, logger)
        result = use_case.execute(ProvisioningRequest("fail-account", "dev"))

        assert result.status == "failed"


class TestGetProvisioningStatusUseCase:
    def test_returns_record(self):
        repo = InMemoryRepository()
        now = datetime.now(timezone.utc)
        record = ProvisioningRecord(
            account_name=AccountName("my-account"),
            environment=EnvironmentType.DEV,
            correlation_id="c1",
            status=ProvisioningStatus.RUNNING,
            created_at=now,
            updated_at=now,
        )
        repo.save(record)

        use_case = GetProvisioningStatusUseCase(repo)
        result = use_case.execute("my-account")
        assert result.status == ProvisioningStatus.RUNNING

    def test_raises_not_found(self):
        repo = InMemoryRepository()
        use_case = GetProvisioningStatusUseCase(repo)
        with pytest.raises(AccountNotFoundError):
            use_case.execute("ghost-account")
