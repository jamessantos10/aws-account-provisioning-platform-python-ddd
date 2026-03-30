from typing import Literal
from pydantic import BaseModel, Field


class WorkflowStep(BaseModel):
    name: str
    handler: str
    required: bool = True


class EnvironmentConfig(BaseModel):
    email_template: str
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
