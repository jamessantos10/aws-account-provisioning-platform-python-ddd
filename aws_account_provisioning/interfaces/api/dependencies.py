"""FastAPI dependency injection wiring."""
from functools import lru_cache
from pathlib import Path

import boto3
from fastapi import Depends

from aws_account_provisioning.application.config import AppConfig
from aws_account_provisioning.application.orchestrator import ProvisioningOrchestrator
from aws_account_provisioning.application.use_cases import (
    GetProvisioningStatusUseCase,
    ProvisionAccountUseCase,
    ReloadConfigUseCase,
)
from aws_account_provisioning.infrastructure.aws.budgets import AWSBudgetsClient
from aws_account_provisioning.infrastructure.aws.iam import AWSIAMClient
from aws_account_provisioning.infrastructure.aws.organizations import AWSOrganizationsClient
from aws_account_provisioning.infrastructure.aws.security import AWSSecurityClient
from aws_account_provisioning.infrastructure.config.loader import ConfigLoader
from aws_account_provisioning.infrastructure.logging.logger import StructuredLogger
from aws_account_provisioning.infrastructure.persistence.file_repository import (
    FileProvisioningRepository,
)


@lru_cache
def get_config_loader() -> ConfigLoader:
    loader = ConfigLoader(Path("config"))
    loader.load()
    return loader


@lru_cache
def get_app_config() -> AppConfig:
    return get_config_loader().config


@lru_cache
def get_logger() -> StructuredLogger:
    config = get_app_config()
    return StructuredLogger(level=config.log_level)


@lru_cache
def get_repository():
    config = get_app_config()
    if config.persistence_backend == "dynamodb":
        from aws_account_provisioning.infrastructure.persistence.dynamodb_repository import (
            DynamoDBProvisioningRepository,
        )
        session = boto3.Session()
        return DynamoDBProvisioningRepository(config.dynamodb_table_name, session)
    return FileProvisioningRepository(Path(config.file_backend_path))


@lru_cache
def get_orchestrator() -> ProvisioningOrchestrator:
    config = get_app_config()
    session = boto3.Session()
    retry = config.retry
    return ProvisioningOrchestrator(
        repository=get_repository(),
        aws_orgs=AWSOrganizationsClient(session, retry),
        aws_iam=AWSIAMClient(session, retry),
        aws_security=AWSSecurityClient(session, retry),
        aws_budgets=AWSBudgetsClient(session, retry),
    )


def get_provision_use_case() -> ProvisionAccountUseCase:
    return ProvisionAccountUseCase(
        repository=get_repository(),
        orchestrator=get_orchestrator(),
        config=get_app_config(),
        logger=get_logger(),
    )


def get_status_use_case() -> GetProvisioningStatusUseCase:
    return GetProvisioningStatusUseCase(repository=get_repository())


def get_reload_use_case() -> ReloadConfigUseCase:
    return ReloadConfigUseCase(config_loader=get_config_loader(), logger=get_logger())
