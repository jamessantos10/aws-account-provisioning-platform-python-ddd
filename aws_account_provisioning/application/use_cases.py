import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Optional

from aws_account_provisioning.domain.entities import ProvisioningRecord
from aws_account_provisioning.domain.exceptions import AccountNotFoundError
from aws_account_provisioning.domain.repositories import ProvisioningRepository
from aws_account_provisioning.domain.value_objects import (
    AccountName,
    EnvironmentType,
    ProvisioningStatus,
)

if TYPE_CHECKING:
    from aws_account_provisioning.application.config import AppConfig
    from aws_account_provisioning.application.orchestrator import ProvisioningOrchestrator
    from aws_account_provisioning.infrastructure.config.loader import ConfigLoader
    from aws_account_provisioning.infrastructure.logging.logger import StructuredLogger


@dataclass
class ProvisioningRequest:
    account_name: str
    environment: str


@dataclass
class ProvisioningResult:
    correlation_id: str
    account_name: str
    status: str
    account_id: Optional[str] = None
    message: Optional[str] = None


class ProvisionAccountUseCase:
    def __init__(
        self,
        repository: ProvisioningRepository,
        orchestrator: "ProvisioningOrchestrator",
        config: "AppConfig",
        logger: "StructuredLogger",
    ) -> None:
        self._repo = repository
        self._orchestrator = orchestrator
        self._config = config
        self._logger = logger

    def execute(self, request: ProvisioningRequest) -> ProvisioningResult:
        account_name = AccountName(request.account_name)
        environment = EnvironmentType(request.environment)
        correlation_id = str(uuid.uuid4())

        log = self._logger.bind(
            correlation_id=correlation_id,
            account_name=request.account_name,
            environment=request.environment,
        )

        # Idempotency: return existing record if already provisioned
        existing = self._repo.find_by_account_name(account_name)
        if existing and existing.status == ProvisioningStatus.SUCCESS:
            log.info("Account already provisioned, returning existing record")
            return ProvisioningResult(
                correlation_id=existing.correlation_id,
                account_name=str(existing.account_name),
                status=existing.status.value,
                account_id=str(existing.account_id) if existing.account_id else None,
                message="Account already exists",
            )

        now = datetime.now(timezone.utc)
        record = ProvisioningRecord(
            account_name=account_name,
            environment=environment,
            correlation_id=correlation_id,
            status=ProvisioningStatus.PENDING,
            created_at=now,
            updated_at=now,
        )
        self._repo.save(record)
        log.info("Provisioning record created", status="pending")

        try:
            self._orchestrator.run(record, self._config, log)
        except Exception as exc:
            log.error("Orchestrator failed", error=str(exc))
            record.mark_failed(str(exc))
            self._repo.update(record)

        return ProvisioningResult(
            correlation_id=correlation_id,
            account_name=str(account_name),
            status=record.status.value,
            account_id=str(record.account_id) if record.account_id else None,
        )


class GetProvisioningStatusUseCase:
    def __init__(self, repository: ProvisioningRepository) -> None:
        self._repo = repository

    def execute(self, account_name: str) -> ProvisioningRecord:
        name = AccountName(account_name)
        record = self._repo.find_by_account_name(name)
        if record is None:
            raise AccountNotFoundError(account_name)
        return record


class ReloadConfigUseCase:
    def __init__(self, config_loader: "ConfigLoader", logger: "StructuredLogger") -> None:
        self._loader = config_loader
        self._logger = logger

    def execute(self) -> None:
        self._logger.info("Reloading configuration")
        self._loader.reload()
        self._logger.info("Configuration reloaded successfully")
