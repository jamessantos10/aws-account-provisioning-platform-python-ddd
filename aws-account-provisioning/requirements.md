# Requirements Document

## Introduction

This document defines the requirements for a production-ready Python application that automates AWS account provisioning. The system receives a provisioning request containing an account name and target environment, then orchestrates a multi-step workflow to create the AWS account, apply security guardrails, configure access controls, and persist the provisioning status throughout the lifecycle.

The application follows Domain-Driven Design (DDD), Data-Driven Architecture, and Clean Architecture principles. All business rules, security policies, IAM role definitions, and workflow steps are externalized into YAML/JSON configuration files, enabling changes without code modifications.

---

## Glossary

- **Provisioner**: The top-level application system responsible for orchestrating the full account provisioning workflow.
- **Account**: An AWS account entity identified by a unique name and associated environment.
- **Environment**: A deployment tier — one of `dev`, `hml`, or `prod` — that determines which policies, guardrails, and access rules apply.
- **Workflow**: The ordered sequence of provisioning steps executed for a given account request.
- **ProvisioningRequest**: The input DTO containing `account_name` and `environment`.
- **ProvisioningStatus**: The lifecycle state of a provisioning job — one of `pending`, `running`, `success`, or `failed`.
- **Guardrail**: A security control applied to an account, including SCPs, CloudTrail, AWS Config, Budgets, mandatory tags, and security baselines.
- **SCP**: AWS Service Control Policy — an Organizations-level policy that restricts what actions can be performed in an account.
- **IAM_Role**: An AWS Identity and Access Management role granting specific permissions within an account.
- **Repository**: A domain abstraction over a persistence mechanism, providing CRUD operations for domain entities.
- **UseCase**: An application-layer component that encapsulates a single business operation.
- **Orchestrator**: An application-layer component that coordinates multiple use cases to fulfill a workflow.
- **ConfigLoader**: The infrastructure component responsible for loading and validating YAML/JSON configuration files.
- **AWSOrganizationsClient**: The infrastructure adapter wrapping boto3 calls to AWS Organizations.
- **AWSIAMClient**: The infrastructure adapter wrapping boto3 calls to AWS IAM.
- **AWSSecurityClient**: The infrastructure adapter wrapping boto3 calls to security services (CloudTrail, Config, SCPs).
- **AWSBudgetsClient**: The infrastructure adapter wrapping boto3 calls to AWS Budgets.
- **StructuredLogger**: The logging component that emits JSON-formatted log entries with contextual metadata.

---

## Requirements

### Requirement 1: Accept and Validate Provisioning Requests

**User Story:** As a platform engineer, I want to submit a provisioning request via API or CLI, so that I can trigger automated AWS account creation for a given environment.

#### Acceptance Criteria

1. THE Provisioner SHALL expose a REST endpoint `POST /accounts` that accepts a JSON body containing `account_name` and `environment`.
2. WHEN a provisioning request is received, THE Provisioner SHALL validate that `account_name` is a non-empty string matching the pattern `^[a-zA-Z0-9-_]{3,64}$`.
3. WHEN a provisioning request is received, THE Provisioner SHALL validate that `environment` is one of the values `dev`, `hml`, or `prod`.
4. IF a provisioning request contains an invalid `account_name` or unsupported `environment` value, THEN THE Provisioner SHALL return HTTP 422 with a structured error body describing each validation failure.
5. THE Provisioner SHALL expose a CLI command `provision-account --account-name <name> --environment <env>` that accepts the same inputs as the REST endpoint.
6. WHEN a CLI command is executed, THE Provisioner SHALL validate inputs using the same validation rules as the REST endpoint.

---

### Requirement 2: Idempotent Account Creation via AWS Organizations

**User Story:** As a platform engineer, I want account creation to be idempotent, so that re-submitting the same request does not create duplicate accounts or fail unexpectedly.

#### Acceptance Criteria

1. WHEN a provisioning request is received, THE AWSOrganizationsClient SHALL query AWS Organizations to determine whether an account with the given `account_name` already exists.
2. IF an account with the given `account_name` already exists in AWS Organizations, THEN THE Provisioner SHALL return the existing account details and set the ProvisioningStatus to `success` without re-executing the workflow.
3. WHEN no existing account is found, THE AWSOrganizationsClient SHALL invoke `CreateAccount` in AWS Organizations using the provided `account_name` and environment-specific email derived from the ConfigLoader.
4. WHEN the `CreateAccount` call is submitted, THE AWSOrganizationsClient SHALL poll the account creation status until the state is `SUCCEEDED` or `FAILED`, with a configurable polling interval and maximum retry count defined in configuration.
5. IF the `CreateAccount` call returns state `FAILED`, THEN THE Provisioner SHALL set ProvisioningStatus to `failed`, log the failure reason, and halt the workflow.
6. THE AWSOrganizationsClient SHALL use exponential backoff with jitter for all retryable API errors, with parameters defined in configuration.

---

### Requirement 3: Apply Security Guardrails

**User Story:** As a security engineer, I want security guardrails automatically applied to every new account, so that accounts are compliant from the moment they are created.

#### Acceptance Criteria

1. WHEN an account reaches `SUCCEEDED` creation state, THE Orchestrator SHALL apply all guardrails defined for the account's environment in `guardrails.yaml`.
2. THE AWSSecurityClient SHALL attach the SCPs listed for the account's environment in `guardrails.yaml` to the newly created account via AWS Organizations.
3. WHEN SCPs are applied, THE AWSSecurityClient SHALL verify that each SCP exists in the organization before attaching it, and IF an SCP does not exist, THEN THE Provisioner SHALL log an error and set ProvisioningStatus to `failed`.
4. THE AWSSecurityClient SHALL enable CloudTrail in the new account with settings (trail name, S3 bucket, log validation) sourced from `guardrails.yaml`.
5. THE AWSSecurityClient SHALL enable AWS Config in the new account with the recorder and delivery channel settings sourced from `guardrails.yaml`.
6. THE AWSBudgetsClient SHALL create a budget alert in the new account with threshold amounts and notification email addresses sourced from `guardrails.yaml` for the given environment.
7. THE AWSSecurityClient SHALL apply all mandatory resource tags defined in `guardrails.yaml` to the account root and to all provisioned resources.
8. IF any guardrail step fails, THEN THE Provisioner SHALL log the failure with full context, set ProvisioningStatus to `failed`, and halt further guardrail application.

---

### Requirement 4: Configure Account Access

**User Story:** As a platform engineer, I want IAM roles and access groups configured automatically, so that teams can access the new account immediately with the correct permissions.

#### Acceptance Criteria

1. WHEN guardrails have been successfully applied, THE Orchestrator SHALL configure all IAM roles defined for the account's environment in `access_policies.yaml`.
2. THE AWSIAMClient SHALL create each IAM role defined in `access_policies.yaml` for the given environment, including the role name, trust policy, and attached managed policies.
3. THE AWSIAMClient SHALL create environment-based access groups as defined in `access_policies.yaml`, associating each group with the appropriate IAM roles.
4. THE AWSIAMClient SHALL create an admin role and a read-only role for every provisioned account, with permissions sourced from `access_policies.yaml`.
5. WHERE SSO integration is enabled in configuration, THE AWSIAMClient SHALL create IAM roles with trust policies compatible with AWS IAM Identity Center (SSO) for future federation.
6. IF an IAM role or group already exists in the target account, THEN THE AWSIAMClient SHALL update the existing resource to match the configuration rather than failing.
7. IF any IAM configuration step fails, THEN THE Provisioner SHALL log the failure with full context, set ProvisioningStatus to `failed`, and halt further access configuration.

---

### Requirement 5: Persist and Track Provisioning Status

**User Story:** As a platform engineer, I want to query the status of any provisioning job, so that I can monitor progress and diagnose failures.

#### Acceptance Criteria

1. WHEN a provisioning request is accepted, THE Repository SHALL persist a provisioning record with ProvisioningStatus set to `pending` before any workflow step begins.
2. WHEN the workflow begins execution, THE Repository SHALL update the provisioning record ProvisioningStatus to `running`.
3. WHEN all workflow steps complete successfully, THE Repository SHALL update the provisioning record ProvisioningStatus to `success` and record a completion timestamp.
4. IF any workflow step fails, THE Repository SHALL update the provisioning record ProvisioningStatus to `failed` and record the failure reason and timestamp.
5. THE Provisioner SHALL expose a REST endpoint `GET /accounts/{account_name}/status` that returns the current ProvisioningStatus and metadata for the given account.
6. WHEN a status query is received for an unknown `account_name`, THE Provisioner SHALL return HTTP 404 with a structured error body.
7. THE Repository SHALL support at minimum a file-based persistence backend and a DynamoDB persistence backend, selectable via configuration.

---

### Requirement 6: Data-Driven Configuration

**User Story:** As a platform engineer, I want all business rules and policies defined in external configuration files, so that I can change environment rules, guardrails, and IAM policies without modifying application code.

#### Acceptance Criteria

1. THE ConfigLoader SHALL load environment rules from `config/environments.yaml` at application startup.
2. THE ConfigLoader SHALL load guardrail definitions from `config/guardrails.yaml` at application startup.
3. THE ConfigLoader SHALL load access policy definitions from `config/access_policies.yaml` at application startup.
4. WHEN a configuration file is missing or malformed, THE ConfigLoader SHALL raise a structured error at startup that identifies the file and the specific validation failure.
5. THE ConfigLoader SHALL validate all loaded configuration against defined Pydantic schemas before the application accepts any requests.
6. WHEN configuration is updated on disk, THE ConfigLoader SHALL support a reload mechanism without requiring application restart, triggered via a dedicated API endpoint or CLI command.
7. THE Provisioner SHALL derive all environment-specific behavior — including SCP lists, budget thresholds, IAM role definitions, mandatory tags, and workflow step ordering — exclusively from loaded configuration, with no hardcoded values in application code.

---

### Requirement 7: Structured Logging and Observability

**User Story:** As a platform engineer, I want structured, contextual logs for every provisioning action, so that I can audit activity and diagnose issues in production.

#### Acceptance Criteria

1. THE StructuredLogger SHALL emit all log entries in JSON format containing at minimum: `timestamp`, `level`, `correlation_id`, `account_name`, `environment`, `step`, and `message` fields.
2. WHEN a provisioning workflow begins, THE Provisioner SHALL generate a unique `correlation_id` and attach it to all log entries for that workflow execution.
3. WHEN an AWS API call is made, THE StructuredLogger SHALL log the service name, operation name, and outcome at `INFO` level.
4. IF an AWS API call fails, THE StructuredLogger SHALL log the error type, message, and full context at `ERROR` level.
5. THE StructuredLogger SHALL support configurable log levels (`DEBUG`, `INFO`, `WARNING`, `ERROR`) set via environment variable or configuration file.
6. THE StructuredLogger SHALL never include AWS credentials, secret values, or PII in log output.

---

### Requirement 8: Retry and Resilience

**User Story:** As a platform engineer, I want the provisioning workflow to handle transient AWS API failures gracefully, so that temporary outages do not cause permanent provisioning failures.

#### Acceptance Criteria

1. THE Provisioner SHALL apply retry logic to all AWS API calls that return retryable error codes (e.g., `ThrottlingException`, `ServiceUnavailableException`).
2. THE Provisioner SHALL use exponential backoff with jitter for retries, with `max_attempts`, `base_delay_seconds`, and `max_delay_seconds` sourced from configuration.
3. WHEN the maximum retry count is exceeded for an AWS API call, THE Provisioner SHALL log the final error and propagate a domain exception to the calling use case.
4. THE Provisioner SHALL enforce a configurable total workflow timeout, after which any in-progress step SHALL be aborted and ProvisioningStatus set to `failed`.
5. IF a workflow step is idempotent, THE Provisioner SHALL allow that step to be retried independently without re-executing prior steps.

---

### Requirement 9: Workflow Step Orchestration

**User Story:** As a platform engineer, I want the provisioning workflow steps to be defined in configuration, so that I can add, remove, or reorder steps without modifying application code.

#### Acceptance Criteria

1. THE Orchestrator SHALL load the ordered list of workflow steps from `config/environments.yaml` for the given environment.
2. WHEN executing the workflow, THE Orchestrator SHALL execute each step in the order defined in configuration.
3. IF a step is marked as `optional` in configuration and the step fails, THEN THE Orchestrator SHALL log a warning and continue to the next step without setting ProvisioningStatus to `failed`.
4. IF a step is marked as `required` in configuration and the step fails, THEN THE Orchestrator SHALL halt the workflow and set ProvisioningStatus to `failed`.
5. THE Orchestrator SHALL record the start time, end time, and outcome of each step in the provisioning record.

---

### Requirement 10: Unit Testability

**User Story:** As a developer, I want all application components to be unit-testable in isolation, so that I can verify correctness without requiring live AWS credentials or infrastructure.

#### Acceptance Criteria

1. THE Provisioner SHALL define all AWS client interactions behind abstract Repository and Service interfaces, enabling mock substitution in tests.
2. THE Provisioner SHALL define all use cases as pure functions of their inputs and injected dependencies, with no global state.
3. THE ConfigLoader SHALL accept a configurable base path for configuration files, enabling tests to supply fixture configurations.
4. THE StructuredLogger SHALL be injectable into all components that require logging, enabling log capture in tests.
5. FOR ALL domain entities and value objects, constructing an entity with valid inputs SHALL produce a valid entity, and constructing with invalid inputs SHALL raise a domain validation error (round-trip property).
