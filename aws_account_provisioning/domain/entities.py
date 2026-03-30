from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

from aws_account_provisioning.domain.value_objects import (
    AccountId,
    AccountName,
    EnvironmentType,
    ProvisioningStatus,
)


@dataclass(frozen=True)
class Account:
    name: AccountName
    environment: EnvironmentType
    email: str
    account_id: Optional[AccountId] = None

    def __post_init__(self) -> None:
        if not self.email:
            raise ValueError("Account email must not be empty")


@dataclass
class StepRecord:
    step_name: str
    required: bool
    started_at: Optional[datetime] = None
    ended_at: Optional[datetime] = None
    success: Optional[bool] = None
    error: Optional[str] = None


@dataclass
class ProvisioningRecord:
    account_name: AccountName
    environment: EnvironmentType
    correlation_id: str
    status: ProvisioningStatus
    created_at: datetime
    updated_at: datetime
    account_id: Optional[AccountId] = None
    steps: list = field(default_factory=list)
    failure_reason: Optional[str] = None
    completed_at: Optional[datetime] = None

    def mark_running(self) -> None:
        self.status = ProvisioningStatus.RUNNING
        self.updated_at = datetime.now(timezone.utc)

    def mark_success(self, account_id: AccountId) -> None:
        self.status = ProvisioningStatus.SUCCESS
        self.account_id = account_id
        self.completed_at = datetime.now(timezone.utc)
        self.updated_at = self.completed_at

    def mark_failed(self, reason: str) -> None:
        self.status = ProvisioningStatus.FAILED
        self.failure_reason = reason
        self.completed_at = datetime.now(timezone.utc)
        self.updated_at = self.completed_at


@dataclass(frozen=True)
class Guardrail:
    name: str
    guardrail_type: str  # "scp" | "cloudtrail" | "config" | "budget" | "tags"
    config: dict
    required: bool = True


@dataclass(frozen=True)
class IAMRole:
    role_name: str
    trust_policy: dict
    managed_policy_arns: tuple
    tags: dict = field(default_factory=dict)
    sso_enabled: bool = False
