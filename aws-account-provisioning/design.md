# Design Document: AWS Account Provisioning

## Overview

The AWS Account Provisioning system is a production-ready Python application that automates the full lifecycle of AWS account creation within an AWS Organization. It accepts a provisioning request (account name + environment), then orchestrates a multi-step workflow: account creation via AWS Organizations, security guardrail application, IAM access configuration, and status persistence throughout.

The system is built on three architectural pillars:

- **Domain-Driven Design (DDD)**: Core business concepts (Account, ProvisioningRecord, Guardrail, IAMRole) are modeled as rich domain entities with invariants enforced at construction time.
- **Clean Architecture**: Dependencies point inward — domain has no external dependencies, application layer depends only on domain, infrastructure depends on application interfaces.
- **Data-Driven Architecture**: All environment rules, guardrails, IAM policies, and workflow step ordering are externalized into YAML configuration files. No business rules are hardcoded.

### Technology Stack

| Concern | Technology |
|---|---|
| Language | Python 3.12+ |
| API Framework | FastAPI |
| AWS SDK | boto3 |
| Schema Validation | Pydantic v2 |
| Config Parsing | PyYAML |
| Property-Based Testing | Hypothesis |
| Unit Testing | pytest |
| Logging | structlog (JSON output) |

---

## Architecture

### Layer Diagram

```
┌─────────────────────────────────────────────────────────────┐
│                    Interface Layer                           │
│         FastAPI REST API  │  CLI (Typer/argparse)           │
└──────────────────────────┬──────────────────────────────────┘
                           │ DTOs / Commands
┌──────────────────────────▼──────────────────────────────────┐
│                   Application Layer                          │
│   ProvisionAccountUseCase  │  GetProvisioningStatusUseCase  │
│   ReloadConfigUseCase      │  ProvisioningOrchestrator      │
└──────────────────────────┬──────────────────────────────────┘
                           │ Domain interfaces
┌──────────────────────────▼──────────────────────────────────┐
│                     Domain Layer                             │
│  Account  │  ProvisioningRecord  │  Environment  │  Guardrail│
│  IAMRole  │  Value Objects       │  Domain Events           │
└──────────────────────────┬──────────────────────────────────┘
                           │ Implements interfaces
┌──────────────────────────▼──────────────────────────────────┐
│                 Infrastructure Layer                         │
│  AWSOrganizationsClient  │  AWSIAMClient  │  AWSSecurityClient│
│  AWSBudgetsClient        │  FileRepository │  DynamoDBRepository│
│  ConfigLoader            │  StructuredLogger                │
└─────────────────────────────────────────────────────────────┘
```

### Data Flow: Provisioning Request

```mermaid
sequenceDiagram
    participant Client
    participant API as FastAPI / CLI
    participant UC as ProvisionAccountUseCase
    participant Orch as ProvisioningOrchestrator
    participant Repo as ProvisioningRepository
    participant Org as AWSOrganizationsClient
    participant Sec as AWSSecurityClient
    participant IAM as AWSIAMClient
    participant Bud as AWSBudgetsClient

    Client->>API: POST /accounts {account_name, environment}
    API->>UC: execute(ProvisioningRequest)
    UC->>Repo: save(record, status=pending)
    UC->>Orch: run(account, config)
    Orch->>Repo: update(status=running)
    Orch->>Org: create_account(account_name, email)
    Org-->>Orch: account_id
    Orch->>Sec: apply_guardrails(account_id, guardrails)
    Orch->>IAM: configure_access(account_id, roles)
    Orch->>Bud: create_budget(account_id, budget_config)
    Orch->>Repo: update(status=success)
    UC-->>API: ProvisioningResult
    API-->>Client: 202 Accepted {correlation_id, status}
```

### Component Diagram

```mermaid
graph TD
    subgraph Interface
        A[FastAPI Router]
        B[CLI Command]
    end
    subgraph Application
        C[ProvisionAccountUseCase]
        D[GetProvisioningStatusUseCase]
        E[ReloadConfigUseCase]
        F[ProvisioningOrchestrator]
    end
    subgraph Domain
        G[Account]
        H[ProvisioningRecord]
        I[ProvisioningRepository interface]
        J[AWSAccountService interface]
    end
    subgraph Infrastructure
        K[FileRepository]
        L[DynamoDBRepository]
        M[AWSOrganizationsClient]
        N[AWSIAMClient]
        O[AWSSecurityClient]
        P[AWSBudgetsClient]
        Q[ConfigLoader]
        R[StructuredLogger]
    end

    A --> C
    A --> D
    A --> E
    B --> C
    C --> F
    C --> I
    D --> I
    F --> J
    K --> I
    L --> I
    M --> J
    N --> J
    O --> J
    P --> J
    Q --> C
    Q --> F
    R --> C
    R --> F
```

---

## Components and Interfaces

### Domain Interfaces

```python
# domain/repositories.py
from abc import ABC, abstractmethod
from typing import Optional
from domain.entities import ProvisioningRecord
from domain.value_objects import AccountName, ProvisioningStatus

class ProvisioningRepository(ABC):
    @abstractmethod
    def save(self, record: ProvisioningRecord) -> None: ...

    @abstractmethod
    def update(self, record: ProvisioningRecord) -> None: ...

    @abstractmethod
    def find_by_account_name(self, name: AccountName) -> Optional[ProvisioningRecord]: ...

    @abstractmethod
    def list_all(self) -> list[ProvisioningRecord]: ...
```

```python
# domain/services.py
from abc import ABC, abstractmethod
from domain.entities import Account, Guardrail, IAMRole
from domain.value_objects import AccountId

class AWSAccountService(ABC):
    @abstractmethod
    def account_exists(self, account_name: str) -> Optional[str]: ...  # returns account_id or None

    @abstractmethod
    def create_account(self, account_name: str, email: str) -> str: ...  # returns account_id

    @abstractmethod
    def apply_guardrails(self, account_id: str, guardrails: list[Guardrail]) -> None: ...

    @abstractmethod
    def configure_iam(self, account_id: str, roles: list[IAMRole]) -> None: ...

    @abstractmethod
    def create_budget(self, account_id: str, budget_config: dict) -> None: ...
```

### Application Use Cases

```python
# application/use_cases.py
from dataclasses import dataclass
from domain.repositories import ProvisioningRepository
from domain.services import AWSAccountService
from application.config import AppConfig
from application.logger import StructuredLogger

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
        config: AppConfig,
        logger: StructuredLogger,
    ) -> None: ...

    def execute(self, request: ProvisioningRequest) -> ProvisioningResult: ...

class GetProvisioningStatusUseCase:
    def __init__(self, repository: ProvisioningRepository) -> None: ...

    def execute(self, account_name: str) -> ProvisioningRecord: ...  # raises NotFoundError

class ReloadConfigUseCase:
    def __init__(self, config_loader: "ConfigLoader", logger: StructuredLogger) -> None: ...

    def execute(self) -> None: ...
```

### ProvisioningOrchestrator

```python
# application/orchestrator.py
from dataclasses import dataclass, field
from typing import Callable
from domain.entities import Account, ProvisioningRecord
from domain.repositories import ProvisioningRepository
from application.config import AppConfig, WorkflowStep
from application.logger import StructuredLogger

@dataclass
class StepResult:
    step_name: str
    success: bool
    started_at: datetime
    ended_at: datetime
    error: Optional[str] = None

class ProvisioningOrchestrator:
    """
    Executes the ordered list of workflow steps defined in environments.yaml.
    Each step is resolved to a handler method via a registry.
    Required steps halt the workflow on failure; optional steps log and continue.
    """

    def __init__(
        self,
        repository: ProvisioningRepository,
        aws_orgs: AWSOrganizationsClient,
        aws_iam: AWSIAMClient,
        aws_security: AWSSecurityClient,
        aws_budgets: AWSBudgetsClient,
        config: AppConfig,
        logger: StructuredLogger,
    ) -> None: ...

    def run(self, account: Account, record: ProvisioningRecord) -> list[StepResult]: ...

    def _resolve_step_handler(self, step: WorkflowStep) -> Callable: ...

    # Step handlers (one per workflow step type)
    def _step_create_account(self, ctx: StepContext) -> StepResult: ...
    def _step_apply_scps(self, ctx: StepContext) -> StepResult: ...
    def _step_enable_cloudtrail(self, ctx: StepContext) -> StepResult: ...
    def _step_enable_config(self, ctx: StepContext) -> StepResult: ...
    def _step_create_budget(self, ctx: StepContext) -> StepResult: ...
    def _step_apply_tags(self, ctx: StepContext) -> StepResult: ...
    def _step_configure_iam(self, ctx: StepContext) -> StepResult: ...
```

### AWS Infrastructure Adapters

```python
# infrastructure/aws/organizations.py
class AWSOrganizationsClient:
    def __init__(self, boto_session: boto3.Session, retry_config: RetryConfig) -> None: ...

    def account_exists(self, account_name: str) -> Optional[str]: ...
    def create_account(self, account_name: str, email: str) -> str: ...
    def poll_account_creation(self, request_id: str) -> AccountCreationState: ...
    def attach_scp(self, account_id: str, policy_id: str) -> None: ...
    def list_policies(self, filter: str = "SERVICE_CONTROL_POLICY") -> list[dict]: ...

# infrastructure/aws/iam.py
class AWSIAMClient:
    def __init__(self, boto_session: boto3.Session, retry_config: RetryConfig) -> None: ...

    def role_exists(self, role_name: str) -> bool: ...
    def create_role(self, role_name: str, trust_policy: dict, tags: list[dict]) -> str: ...
    def update_role(self, role_name: str, trust_policy: dict) -> None: ...
    def attach_managed_policy(self, role_name: str, policy_arn: str) -> None: ...
    def create_group(self, group_name: str) -> str: ...
    def add_role_to_group(self, group_name: str, role_name: str) -> None: ...

# infrastructure/aws/security.py
class AWSSecurityClient:
    def __init__(self, boto_session: boto3.Session, retry_config: RetryConfig) -> None: ...

    def enable_cloudtrail(self, account_id: str, config: CloudTrailConfig) -> None: ...
    def enable_aws_config(self, account_id: str, config: AWSConfigConfig) -> None: ...
    def verify_scp_exists(self, policy_id: str) -> bool: ...
    def apply_resource_tags(self, resource_arn: str, tags: dict[str, str]) -> None: ...

# infrastructure/aws/budgets.py
class AWSBudgetsClient:
    def __init__(self, boto_session: boto3.Session, retry_config: RetryConfig) -> None: ...

    def create_budget(self, account_id: str, config: BudgetConfig) -> None: ...
    def budget_exists(self, account_id: str, budget_name: str) -> bool: ...
```

### ConfigLoader

```python
# infrastructure/config/loader.py
from pathlib import Path
from application.config import AppConfig

class ConfigLoader:
    """
    Loads and validates YAML config files against Pydantic schemas.
    Supports hot-reload without application restart.
    """

    def __init__(self, base_path: Path) -> None: ...

    def load(self) -> AppConfig: ...
    def reload(self) -> AppConfig: ...

    def _load_environments(self) -> EnvironmentsConfig: ...
    def _load_guardrails(self) -> GuardrailsConfig: ...
    def _load_access_policies(self) -> AccessPoliciesConfig: ...
```

### StructuredLogger

```python
# infrastructure/logging/logger.py
import structlog
from typing import Any

class StructuredLogger:
    """
    JSON-formatted logger with injectable context.
    Binds correlation_id, account_name, environment, and step to every entry.
    Never logs credentials or PII.
    """

    def __init__(self, level: str = "INFO") -> None: ...

    def bind(self, **context: Any) -> "StructuredLogger": ...

    def info(self, message: str, **kwargs: Any) -> None: ...
    def warning(self, message: str, **kwargs: Any) -> None: ...
    def error(self, message: str, **kwargs: Any) -> None: ...
    def debug(self, message: str, **kwargs: Any) -> None: ...
```

### FastAPI Interface

```python
# interfaces/api/router.py
from fastapi import APIRouter, Depends
from application.use_cases import ProvisioningRequest, ProvisioningResult

router = APIRouter()

@router.post("/accounts", status_code=202, response_model=ProvisioningResult)
async def provision_account(
    request: ProvisioningRequest,
    use_case: ProvisionAccountUseCase = Depends(get_provision_use_case),
) -> ProvisioningResult: ...

@router.get("/accounts/{account_name}/status", response_model=ProvisioningStatusResponse)
async def get_account_status(
    account_name: str,
    use_case: GetProvisioningStatusUseCase = Depends(get_status_use_case),
) -> ProvisioningStatusResponse: ...

@router.post("/config/reload", status_code=200)
async def reload_config(
    use_case: ReloadConfigUseCase = Depends(get_reload_use_case),
) -> dict: ...
```

### CLI Interface

```python
# interfaces/cli/commands.py
import typer

app = typer.Typer()

@app.command("provision-account")
def provision_account(
    account_name: str = typer.Option(..., "--account-name"),
    environment: str = typer.Option(..., "--environment"),
) -> None:
    """Provision a new AWS account."""
    ...
```

---

## Data Models

### Domain Entities

```python
# domain/entities.py
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional
from domain.value_objects import AccountName, AccountId, EnvironmentType, ProvisioningStatus

@dataclass(frozen=True)
class Account:
    name: AccountName
    environment: EnvironmentType
    email: str
    account_id: Optional[AccountId] = None

    def __post_init__(self) -> None:
        # Invariant: email must be non-empty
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
    steps: list[StepRecord] = field(default_factory=list)
    failure_reason: Optional[str] = None
    completed_at: Optional[datetime] = None

    def mark_running(self) -> None:
        self.status = ProvisioningStatus.RUNNING
        self.updated_at = datetime.utcnow()

    def mark_success(self, account_id: AccountId) -> None:
        self.status = ProvisioningStatus.SUCCESS
        self.account_id = account_id
        self.completed_at = datetime.utcnow()
        self.updated_at = self.completed_at

    def mark_failed(self, reason: str) -> None:
        self.status = ProvisioningStatus.FAILED
        self.failure_reason = reason
        self.completed_at = datetime.utcnow()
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
    managed_policy_arns: list[str]
    tags: dict[str, str] = field(default_factory=dict)
    sso_enabled: bool = False
```

### Value Objects

```python
# domain/value_objects.py
import re
from enum import Enum
from dataclasses import dataclass

ACCOUNT_NAME_PATTERN = re.compile(r"^[a-zA-Z0-9\-_]{3,64}$")

@dataclass(frozen=True)
class AccountName:
    value: str

    def __post_init__(self) -> None:
        if not ACCOUNT_NAME_PATTERN.match(self.value):
            raise ValueError(
                f"AccountName '{self.value}' must match pattern {ACCOUNT_NAME_PATTERN.pattern}"
            )

@dataclass(frozen=True)
class AccountId:
    value: str

    def __post_init__(self) -> None:
        if not re.match(r"^\d{12}$", self.value):
            raise ValueError(f"AccountId must be a 12-digit string, got '{self.value}'")

class EnvironmentType(str, Enum):
    DEV = "dev"
    HML = "hml"
    PROD = "prod"

class ProvisioningStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
```

### Pydantic Config Schemas

```python
# application/config.py
from pydantic import BaseModel, Field
from typing import Literal

class WorkflowStep(BaseModel):
    name: str
    handler: str
    required: bool = True

class EnvironmentConfig(BaseModel):
    email_template: str  # e.g. "aws+{account_name}@example.com"
    workflow_steps: list[WorkflowStep]
    sso_enabled: bool = False

class EnvironmentsConfig(BaseModel):
    dev: EnvironmentConfig
    hml: EnvironmentConfig
    prod: EnvironmentConfig

class SCPConfig(BaseModel):
    policy_id: str
    description: str

class CloudTrailConfig(BaseModel):
    trail_name: str
    s3_bucket: str
    enable_log_validation: bool = True

class AWSConfigConfig(BaseModel):
    recorder_name: str
    delivery_channel_s3_bucket: str

class BudgetConfig(BaseModel):
    budget_name: str
    limit_amount: float
    limit_unit: str = "USD"
    notification_emails: list[str]
    threshold_percent: float = 80.0

class GuardrailsEnvironmentConfig(BaseModel):
    scps: list[SCPConfig]
    cloudtrail: CloudTrailConfig
    aws_config: AWSConfigConfig
    budget: BudgetConfig
    mandatory_tags: dict[str, str]

class GuardrailsConfig(BaseModel):
    dev: GuardrailsEnvironmentConfig
    hml: GuardrailsEnvironmentConfig
    prod: GuardrailsEnvironmentConfig

class IAMRoleConfig(BaseModel):
    role_name: str
    trust_policy: dict
    managed_policy_arns: list[str]
    sso_enabled: bool = False

class AccessGroupConfig(BaseModel):
    group_name: str
    roles: list[str]

class AccessPoliciesEnvironmentConfig(BaseModel):
    roles: list[IAMRoleConfig]
    groups: list[AccessGroupConfig]

class AccessPoliciesConfig(BaseModel):
    dev: AccessPoliciesEnvironmentConfig
    hml: AccessPoliciesEnvironmentConfig
    prod: AccessPoliciesEnvironmentConfig

class RetryConfig(BaseModel):
    max_attempts: int = 5
    base_delay_seconds: float = 1.0
    max_delay_seconds: float = 60.0

class AppConfig(BaseModel):
    environments: EnvironmentsConfig
    guardrails: GuardrailsConfig
    access_policies: AccessPoliciesConfig
    retry: RetryConfig = Field(default_factory=RetryConfig)
    persistence_backend: Literal["file", "dynamodb"] = "file"
    file_backend_path: str = "./data/provisioning"
    dynamodb_table_name: str = "provisioning-records"
    log_level: str = "INFO"
    workflow_timeout_seconds: int = 1800
```

### Persistence Backends

```python
# infrastructure/persistence/file_repository.py
import json
from pathlib import Path
from domain.repositories import ProvisioningRepository
from domain.entities import ProvisioningRecord
from domain.value_objects import AccountName

class FileProvisioningRepository(ProvisioningRepository):
    """Stores provisioning records as JSON files under base_path/{account_name}.json"""

    def __init__(self, base_path: Path) -> None: ...

    def save(self, record: ProvisioningRecord) -> None: ...
    def update(self, record: ProvisioningRecord) -> None: ...
    def find_by_account_name(self, name: AccountName) -> Optional[ProvisioningRecord]: ...
    def list_all(self) -> list[ProvisioningRecord]: ...

    def _record_path(self, name: AccountName) -> Path: ...
    def _serialize(self, record: ProvisioningRecord) -> dict: ...
    def _deserialize(self, data: dict) -> ProvisioningRecord: ...

# infrastructure/persistence/dynamodb_repository.py
import boto3
from domain.repositories import ProvisioningRepository

class DynamoDBProvisioningRepository(ProvisioningRepository):
    """
    Stores provisioning records in DynamoDB.
    Table schema: PK=account_name (String), SK="RECORD" (String)
    """

    def __init__(self, table_name: str, boto_session: boto3.Session) -> None: ...

    def save(self, record: ProvisioningRecord) -> None: ...
    def update(self, record: ProvisioningRecord) -> None: ...
    def find_by_account_name(self, name: AccountName) -> Optional[ProvisioningRecord]: ...
    def list_all(self) -> list[ProvisioningRecord]: ...
```

### YAML Configuration File Shapes

**config/environments.yaml**
```yaml
dev:
  email_template: "aws+{account_name}@example.com"
  sso_enabled: false
  workflow_steps:
    - name: create_account
      handler: create_account
      required: true
    - name: apply_scps
      handler: apply_scps
      required: true
    - name: enable_cloudtrail
      handler: enable_cloudtrail
      required: true
    - name: enable_config
      handler: enable_config
      required: false
    - name: create_budget
      handler: create_budget
      required: false
    - name: apply_tags
      handler: apply_tags
      required: true
    - name: configure_iam
      handler: configure_iam
      required: true
```

**config/guardrails.yaml**
```yaml
dev:
  scps:
    - policy_id: "p-xxxxxxxx"
      description: "Deny root account usage"
  cloudtrail:
    trail_name: "org-trail"
    s3_bucket: "org-cloudtrail-logs"
    enable_log_validation: true
  aws_config:
    recorder_name: "default"
    delivery_channel_s3_bucket: "org-config-logs"
  budget:
    budget_name: "monthly-budget"
    limit_amount: 500.0
    limit_unit: "USD"
    notification_emails: ["platform@example.com"]
    threshold_percent: 80.0
  mandatory_tags:
    Environment: "dev"
    ManagedBy: "provisioner"
```

**config/access_policies.yaml**
```yaml
dev:
  roles:
    - role_name: "AdminRole"
      trust_policy:
        Version: "2012-10-17"
        Statement:
          - Effect: Allow
            Principal:
              AWS: "arn:aws:iam::MANAGEMENT_ACCOUNT_ID:root"
            Action: "sts:AssumeRole"
      managed_policy_arns:
        - "arn:aws:iam::aws:policy/AdministratorAccess"
      sso_enabled: false
    - role_name: "ReadOnlyRole"
      trust_policy:
        Version: "2012-10-17"
        Statement:
          - Effect: Allow
            Principal:
              AWS: "arn:aws:iam::MANAGEMENT_ACCOUNT_ID:root"
            Action: "sts:AssumeRole"
      managed_policy_arns:
        - "arn:aws:iam::aws:policy/ReadOnlyAccess"
  groups:
    - group_name: "dev-admins"
      roles: ["AdminRole"]
    - group_name: "dev-readonly"
      roles: ["ReadOnlyRole"]
```

### Retry / Resilience

```python
# infrastructure/aws/retry.py
import random
import time
from functools import wraps
from application.config import RetryConfig

RETRYABLE_ERROR_CODES = frozenset({
    "ThrottlingException",
    "ServiceUnavailableException",
    "RequestLimitExceeded",
    "TooManyRequestsException",
    "InternalFailure",
})

def with_retry(retry_config: RetryConfig):
    """
    Decorator applying exponential backoff with full jitter.
    delay = random(0, min(max_delay, base_delay * 2^attempt))
    Raises the last exception after max_attempts is exhausted.
    """
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            last_exc = None
            for attempt in range(retry_config.max_attempts):
                try:
                    return fn(*args, **kwargs)
                except Exception as exc:
                    if not _is_retryable(exc):
                        raise
                    last_exc = exc
                    cap = min(
                        retry_config.max_delay_seconds,
                        retry_config.base_delay_seconds * (2 ** attempt),
                    )
                    sleep_time = random.uniform(0, cap)
                    time.sleep(sleep_time)
            raise last_exc
        return wrapper
    return decorator

def _is_retryable(exc: Exception) -> bool:
    code = getattr(getattr(exc, "response", {}).get("Error", {}), "get", lambda k: None)("Code")
    return code in RETRYABLE_ERROR_CODES
```

---

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system — essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: Input Validation Rejects Invalid Inputs

*For any* string pair `(account_name, environment)`, the provisioning request validator SHALL accept the pair if and only if `account_name` matches `^[a-zA-Z0-9\-_]{3,64}$` AND `environment` is one of `dev`, `hml`, `prod`. Any pair that fails either condition must be rejected with a 422 response containing a structured error body.

**Validates: Requirements 1.2, 1.3, 1.4**

---

### Property 2: CLI and API Validation Are Equivalent

*For any* `(account_name, environment)` pair, the CLI command and the REST endpoint must accept or reject the pair identically — there must be no input that one accepts and the other rejects.

**Validates: Requirements 1.6**

---

### Property 3: Idempotent Account Provisioning

*For any* `account_name` that already exists in AWS Organizations, submitting a provisioning request must return the existing account details with `ProvisioningStatus = success` without invoking `CreateAccount` or re-executing any workflow step.

**Validates: Requirements 2.2**

---

### Property 4: Account Creation Uses Config-Derived Email

*For any* valid `(account_name, environment)` pair where no account exists, the `CreateAccount` call must use an email address derived from the `email_template` in `environments.yaml` for that environment, with `{account_name}` substituted — never a hardcoded value.

**Validates: Requirements 2.3**

---

### Property 5: Account Creation Polling Terminates

*For any* sequence of polling responses, the `poll_account_creation` loop must terminate when it receives either `SUCCEEDED` or `FAILED` state, and must not terminate on any other state.

**Validates: Requirements 2.4**

---

### Property 6: Required Step Failure Halts Workflow and Sets Failed Status

*For any* workflow execution where a step marked `required: true` raises an exception, the orchestrator must: (a) stop executing subsequent steps, (b) set `ProvisioningStatus` to `failed`, and (c) record the failure reason in the provisioning record. No subsequent steps may be executed after the failure.

**Validates: Requirements 2.5, 3.8, 4.7, 9.4**

---

### Property 7: Optional Step Failure Does Not Halt Workflow

*For any* workflow execution where a step marked `required: false` raises an exception, the orchestrator must log a warning and continue executing the remaining steps without setting `ProvisioningStatus` to `failed`.

**Validates: Requirements 9.3**

---

### Property 8: All Guardrails Are Applied for the Environment

*For any* environment configuration containing N guardrail entries, after a successful account creation the orchestrator must invoke each guardrail handler exactly once, in the order defined in configuration.

**Validates: Requirements 3.1, 3.2, 3.4, 3.5, 3.6, 3.7**

---

### Property 9: Missing SCP Causes Failed Status

*For any* SCP policy ID listed in `guardrails.yaml` that does not exist in the AWS Organization, the provisioner must set `ProvisioningStatus` to `failed` and must not attempt to attach the non-existent SCP.

**Validates: Requirements 3.3**

---

### Property 10: All IAM Roles Are Configured for the Environment

*For any* environment configuration containing N IAM role definitions, after successful guardrail application the orchestrator must invoke the IAM configuration handler for each role exactly once.

**Validates: Requirements 4.1, 4.2, 4.3, 4.4**

---

### Property 11: SSO-Enabled Roles Have Compatible Trust Policies

*For any* IAM role configuration with `sso_enabled: true`, the created role's trust policy must include a principal compatible with AWS IAM Identity Center (SSO federation), and must not use a plain account root principal.

**Validates: Requirements 4.5**

---

### Property 12: IAM Role Upsert Is Idempotent

*For any* IAM role that already exists in the target account, applying the role configuration must update the existing role to match the configuration rather than raising an error, and the resulting role state must equal the configuration.

**Validates: Requirements 4.6**

---

### Property 13: Provisioning Status Lifecycle Is Monotonically Ordered

*For any* provisioning workflow execution, the `ProvisioningStatus` must transition through states in the order: `pending` → `running` → (`success` | `failed`). The status must never move backward (e.g., from `running` back to `pending`), and the repository must persist each transition before the corresponding workflow step executes.

**Validates: Requirements 5.1, 5.2, 5.3, 5.4**

---

### Property 14: Unknown Account Name Returns 404

*For any* `account_name` that has no provisioning record in the repository, a `GET /accounts/{account_name}/status` request must return HTTP 404 with a structured error body.

**Validates: Requirements 5.6**

---

### Property 15: Repository Round-Trip Preserves Record Integrity

*For any* `ProvisioningRecord`, saving it to the repository and then retrieving it by `account_name` must produce a record equal to the original (all fields preserved, including nested step records, timestamps, and optional fields).

**Validates: Requirements 5.7**

---

### Property 16: Config Load Round-Trip

*For any* valid set of YAML configuration files at a given base path, loading them via `ConfigLoader` must produce an `AppConfig` object whose serialized form is equivalent to the source YAML. Reloading after an in-place file update must return the updated configuration without restarting the application.

**Validates: Requirements 6.1, 6.2, 6.3, 6.6, 10.3**

---

### Property 17: Malformed Config Raises Structured Error

*For any* configuration file that is missing required fields or contains values of the wrong type, `ConfigLoader.load()` must raise a structured error that identifies the file name and the specific field(s) that failed validation — never silently using defaults or partial configs.

**Validates: Requirements 6.4, 6.5**

---

### Property 18: Log Entries Contain All Required Fields

*For any* log call made through `StructuredLogger`, the emitted JSON entry must contain all of: `timestamp`, `level`, `correlation_id`, `account_name`, `environment`, `step`, and `message`. The entry must be valid JSON.

**Validates: Requirements 7.1, 7.3**

---

### Property 19: Correlation IDs Are Unique Across Workflow Executions

*For any* two distinct provisioning workflow executions, their `correlation_id` values must differ. All log entries within a single workflow execution must share the same `correlation_id`.

**Validates: Requirements 7.2**

---

### Property 20: Error Log Entries Contain Error Context

*For any* AWS API call that raises an exception, the resulting log entry must be at `ERROR` level and must contain the error type, error message, and the full call context (service name, operation name, account name, environment).

**Validates: Requirements 7.4**

---

### Property 21: Log Level Filtering Is Respected

*For any* configured log level L, log entries with a severity below L must not appear in the output. Entries at level L or above must always appear.

**Validates: Requirements 7.5**

---

### Property 22: Retry Behavior for Retryable Errors

*For any* AWS API call that raises a retryable error code (e.g., `ThrottlingException`, `ServiceUnavailableException`), the retry decorator must: (a) retry up to `max_attempts` times, (b) use a delay between retries that satisfies `0 ≤ delay ≤ min(max_delay, base_delay * 2^attempt)` (exponential backoff with full jitter), and (c) raise a domain exception after `max_attempts` is exhausted.

**Validates: Requirements 8.1, 8.2, 8.3**

---

### Property 23: Workflow Step Order Matches Configuration

*For any* environment configuration defining an ordered list of workflow steps, the orchestrator must execute the steps in exactly that order — no step may execute before a step that precedes it in the configuration list.

**Validates: Requirements 9.1, 9.2**

---

### Property 24: Step Records Are Complete

*For any* workflow step that is executed, the resulting `StepRecord` in the provisioning record must contain a non-null `started_at`, a non-null `ended_at` where `ended_at >= started_at`, and a non-null `success` boolean.

**Validates: Requirements 9.5**

---

### Property 25: Domain Entity Construction Invariants

*For any* set of inputs to a domain entity or value object constructor: (a) valid inputs must produce a valid, fully-initialized entity with no exceptions raised, and (b) invalid inputs (e.g., `AccountName` not matching the pattern, `EnvironmentType` not in the enum, `AccountId` not 12 digits) must raise a domain validation error. No invalid entity may be constructed silently.

**Validates: Requirements 10.5**

---

## Error Handling

### Domain Exceptions

```python
# domain/exceptions.py

class DomainError(Exception):
    """Base class for all domain errors."""

class ValidationError(DomainError):
    """Raised when a value object or entity fails invariant checks."""
    def __init__(self, field: str, value: Any, reason: str) -> None: ...

class AccountAlreadyExistsError(DomainError):
    def __init__(self, account_name: str) -> None: ...

class AccountNotFoundError(DomainError):
    def __init__(self, account_name: str) -> None: ...

class ProvisioningError(DomainError):
    """Raised when a workflow step fails unrecoverably."""
    def __init__(self, step: str, reason: str, account_name: str) -> None: ...

class ConfigurationError(DomainError):
    """Raised when config files are missing or malformed."""
    def __init__(self, file: str, detail: str) -> None: ...

class RetryExhaustedError(DomainError):
    """Raised when max retry attempts are exceeded for an AWS API call."""
    def __init__(self, operation: str, attempts: int, last_error: str) -> None: ...

class WorkflowTimeoutError(DomainError):
    """Raised when the total workflow timeout is exceeded."""
    def __init__(self, account_name: str, timeout_seconds: int) -> None: ...

class SCPNotFoundError(DomainError):
    """Raised when a referenced SCP policy does not exist in the organization."""
    def __init__(self, policy_id: str) -> None: ...
```

### Error Propagation Strategy

| Layer | Error Type | Handling |
|---|---|---|
| Value Objects | `ValidationError` | Raised at construction; propagates to API as HTTP 422 |
| AWS Adapters | `RetryExhaustedError` | Raised after max retries; propagates to orchestrator |
| Orchestrator (required step) | `ProvisioningError` | Sets status=failed, halts workflow, logs at ERROR |
| Orchestrator (optional step) | Any exception | Logs at WARNING, continues to next step |
| Use Cases | `AccountNotFoundError` | Propagates to API as HTTP 404 |
| ConfigLoader | `ConfigurationError` | Raised at startup; application does not start |
| FastAPI | All domain errors | Mapped to structured HTTP responses via exception handlers |

### FastAPI Exception Handlers

```python
# interfaces/api/exception_handlers.py
from fastapi import Request
from fastapi.responses import JSONResponse
from domain.exceptions import AccountNotFoundError, ValidationError, ProvisioningError

async def account_not_found_handler(request: Request, exc: AccountNotFoundError) -> JSONResponse:
    return JSONResponse(status_code=404, content={"error": "not_found", "detail": str(exc)})

async def validation_error_handler(request: Request, exc: ValidationError) -> JSONResponse:
    return JSONResponse(status_code=422, content={"error": "validation_error", "detail": str(exc)})
```

---

## Testing Strategy

### Dual Testing Approach

Both unit tests and property-based tests are required. They are complementary:

- **Unit tests** verify specific examples, integration points, and error conditions with known inputs.
- **Property-based tests** verify universal properties across hundreds of randomly generated inputs, catching edge cases that hand-written examples miss.

### Unit Testing

Focus areas for unit tests:

- Specific provisioning workflow examples (happy path, failure path)
- Integration between orchestrator and mock AWS clients
- Config loading with fixture YAML files
- FastAPI endpoint responses for known inputs (200, 202, 404, 422)
- CLI command parsing and validation
- Repository serialization/deserialization with known records

### Property-Based Testing with Hypothesis

The project uses [Hypothesis](https://hypothesis.readthedocs.io/) for property-based testing.

**Configuration**: Each property test must run a minimum of 100 examples (`settings(max_examples=100)`).

**Tag format**: Each property test must include a comment referencing the design property:
```
# Feature: aws-account-provisioning, Property N: <property_text>
```

**Each correctness property must be implemented by a single Hypothesis test.**

#### Example Property Test Structure

```python
# tests/properties/test_input_validation.py
from hypothesis import given, settings, strategies as st
import re

VALID_PATTERN = re.compile(r"^[a-zA-Z0-9\-_]{3,64}$")
VALID_ENVS = {"dev", "hml", "prod"}

# Feature: aws-account-provisioning, Property 1: Input validation rejects invalid inputs
@given(
    account_name=st.text(min_size=0, max_size=100),
    environment=st.text(min_size=0, max_size=20),
)
@settings(max_examples=500)
def test_validation_accepts_only_valid_inputs(account_name: str, environment: str) -> None:
    is_valid_name = bool(VALID_PATTERN.match(account_name))
    is_valid_env = environment in VALID_ENVS
    if is_valid_name and is_valid_env:
        # Must not raise
        req = ProvisioningRequest(account_name=account_name, environment=environment)
        assert req.account_name == account_name
    else:
        with pytest.raises((ValidationError, ValueError)):
            ProvisioningRequest(account_name=account_name, environment=environment)
```

```python
# tests/properties/test_domain_entities.py
from hypothesis import given, settings, strategies as st
from domain.value_objects import AccountName, AccountId, EnvironmentType
from domain.exceptions import ValidationError

# Feature: aws-account-provisioning, Property 25: Domain entity construction invariants
@given(st.from_regex(r"^[a-zA-Z0-9\-_]{3,64}$", fullmatch=True))
@settings(max_examples=200)
def test_valid_account_name_constructs_successfully(name: str) -> None:
    obj = AccountName(value=name)
    assert obj.value == name

@given(st.text().filter(lambda s: not re.match(r"^[a-zA-Z0-9\-_]{3,64}$", s)))
@settings(max_examples=200)
def test_invalid_account_name_raises_validation_error(name: str) -> None:
    with pytest.raises((ValidationError, ValueError)):
        AccountName(value=name)
```

```python
# tests/properties/test_repository.py
from hypothesis import given, settings
from tests.strategies import provisioning_record_strategy

# Feature: aws-account-provisioning, Property 15: Repository round-trip preserves record integrity
@given(provisioning_record_strategy())
@settings(max_examples=100)
def test_file_repository_round_trip(record: ProvisioningRecord, tmp_path) -> None:
    repo = FileProvisioningRepository(base_path=tmp_path)
    repo.save(record)
    retrieved = repo.find_by_account_name(record.account_name)
    assert retrieved == record
```

```python
# tests/properties/test_retry.py
from hypothesis import given, settings, strategies as st
from infrastructure.aws.retry import with_retry, RETRYABLE_ERROR_CODES
from application.config import RetryConfig

# Feature: aws-account-provisioning, Property 22: Retry behavior for retryable errors
@given(
    max_attempts=st.integers(min_value=1, max_value=5),
    base_delay=st.floats(min_value=0.001, max_value=1.0),
    max_delay=st.floats(min_value=1.0, max_value=10.0),
)
@settings(max_examples=100)
def test_retry_exhaustion_raises_domain_exception(
    max_attempts: int, base_delay: float, max_delay: float
) -> None:
    config = RetryConfig(
        max_attempts=max_attempts,
        base_delay_seconds=base_delay,
        max_delay_seconds=max_delay,
    )
    call_count = 0

    @with_retry(config)
    def always_throttle():
        nonlocal call_count
        call_count += 1
        raise ThrottlingException()

    with pytest.raises(RetryExhaustedError):
        always_throttle()

    assert call_count == max_attempts
```

```python
# tests/properties/test_orchestrator.py
from hypothesis import given, settings
from tests.strategies import workflow_config_strategy

# Feature: aws-account-provisioning, Property 23: Workflow step order matches configuration
@given(workflow_config_strategy())
@settings(max_examples=100)
def test_orchestrator_executes_steps_in_config_order(config) -> None:
    executed_steps = []
    mock_handlers = {step.name: lambda ctx, n=step.name: executed_steps.append(n) for step in config.workflow_steps}
    orchestrator = ProvisioningOrchestrator(..., step_registry=mock_handlers)
    orchestrator.run(account, record)
    expected_order = [s.name for s in config.workflow_steps]
    assert executed_steps == expected_order
```

```python
# tests/properties/test_status_lifecycle.py
from hypothesis import given, settings
from tests.strategies import provisioning_record_strategy

# Feature: aws-account-provisioning, Property 13: Provisioning status lifecycle is monotonically ordered
@given(provisioning_record_strategy())
@settings(max_examples=100)
def test_status_transitions_are_monotonically_ordered(record: ProvisioningRecord) -> None:
    assert record.status == ProvisioningStatus.PENDING
    record.mark_running()
    assert record.status == ProvisioningStatus.RUNNING
    record.mark_success(account_id=AccountId("123456789012"))
    assert record.status == ProvisioningStatus.SUCCESS
    assert record.completed_at is not None
```

### Test Directory Structure

```
tests/
├── unit/
│   ├── domain/
│   │   ├── test_entities.py
│   │   └── test_value_objects.py
│   ├── application/
│   │   ├── test_provision_use_case.py
│   │   ├── test_status_use_case.py
│   │   └── test_orchestrator.py
│   ├── infrastructure/
│   │   ├── test_config_loader.py
│   │   ├── test_file_repository.py
│   │   ├── test_dynamodb_repository.py
│   │   └── test_retry.py
│   └── interfaces/
│       ├── test_api_router.py
│       └── test_cli.py
├── properties/
│   ├── strategies.py          # Hypothesis strategies for domain types
│   ├── test_input_validation.py
│   ├── test_domain_entities.py
│   ├── test_repository.py
│   ├── test_retry.py
│   ├── test_orchestrator.py
│   ├── test_status_lifecycle.py
│   ├── test_config_loader.py
│   └── test_logging.py
└── fixtures/
    ├── config/
    │   ├── environments.yaml
    │   ├── guardrails.yaml
    │   └── access_policies.yaml
    └── records/
        └── sample_record.json
```
