# Implementation Plan: AWS Account Provisioning

## Overview

Build a production-ready Python application that automates AWS account provisioning using Clean Architecture and DDD. Implementation proceeds layer by layer — domain → application → infrastructure → interfaces — with each layer building on the previous.

## Tasks

- [-] 1. Project scaffolding and configuration
  - Create `pyproject.toml` with dependencies: `fastapi`, `uvicorn`, `boto3`, `pydantic>=2`, `pyyaml`, `structlog`, `typer`, `pytest`, `hypothesis`
  - Create package directories with `__init__.py`: `aws_account_provisioning/domain/`, `aws_account_provisioning/application/`, `aws_account_provisioning/infrastructure/aws/`, `aws_account_provisioning/infrastructure/config/`, `aws_account_provisioning/infrastructure/logging/`, `aws_account_provisioning/infrastructure/persistence/`, `aws_account_provisioning/interfaces/api/`, `aws_account_provisioning/interfaces/cli/`
  - Create test directories: `tests/unit/domain/`, `tests/unit/application/`, `tests/unit/infrastructure/`, `tests/unit/interfaces/`, `tests/properties/`, `tests/fixtures/config/`, `tests/fixtures/records/`
  - Create `pytest.ini` or `pyproject.toml` test config with `testpaths = tests`
  - _Requirements: 10.1, 10.2_

- [~] 2. Domain layer — value objects and exceptions
  - [ ] 2.1 Implement `domain/value_objects.py` with `AccountName`, `AccountId`, `EnvironmentType`, `ProvisioningStatus`
    - `AccountName`: frozen dataclass, validates `^[a-zA-Z0-9\-_]{3,64}$`, raises `ValueError` on mismatch
    - `AccountId`: frozen dataclass, validates 12-digit string
    - `EnvironmentType`: `str, Enum` with `DEV`, `HML`, `PROD`
    - `ProvisioningStatus`: `str, Enum` with `PENDING`, `RUNNING`, `SUCCESS`, `FAILED`
    - _Requirements: 1.2, 1.3, 10.5_

  - [ ]* 2.2 Write property test for value object construction invariants
    - **Property 25: Domain entity construction invariants**
    - **Validates: Requirements 10.5**
    - File: `tests/properties/test_domain_entities.py`
    - Use `st.from_regex` for valid names and `st.text().filter(...)` for invalid names

  - [ ] 2.3 Implement `domain/exceptions.py` with all domain exception classes
    - `DomainError`, `ValidationError`, `AccountAlreadyExistsError`, `AccountNotFoundError`, `ProvisioningError`, `ConfigurationError`, `RetryExhaustedError`, `WorkflowTimeoutError`, `SCPNotFoundError`
    - _Requirements: 3.3, 5.6, 6.4, 8.3_

  - [ ] 2.4 Implement `domain/entities.py` with `Account`, `ProvisioningRecord`, `StepRecord`, `Guardrail`, `IAMRole`
    - `Account`: frozen dataclass, validates non-empty email in `__post_init__`
    - `ProvisioningRecord`: mutable dataclass with `mark_running()`, `mark_success()`, `mark_failed()` methods
    - `StepRecord`: dataclass with step timing and outcome fields
    - `Guardrail` and `IAMRole`: frozen dataclasses
    - _Requirements: 5.1, 5.2, 5.3, 5.4, 9.5_

  - [ ]* 2.5 Write unit tests for domain entities
    - Test `Account` rejects empty email
    - Test `ProvisioningRecord` state transitions via `mark_running`, `mark_success`, `mark_failed`
    - Test `StepRecord` field assignment
    - File: `tests/unit/domain/test_entities.py`
    - _Requirements: 5.1, 5.2, 5.3, 5.4_

  - [ ] 2.6 Implement `domain/repositories.py` with abstract `ProvisioningRepository`
    - Abstract methods: `save`, `update`, `find_by_account_name`, `list_all`
    - _Requirements: 5.7, 10.1_

  - [ ] 2.7 Implement `domain/services.py` with abstract `AWSAccountService`
    - Abstract methods: `account_exists`, `create_account`, `apply_guardrails`, `configure_iam`, `create_budget`
    - _Requirements: 10.1_

- [~] 3. Application layer — config schemas and use cases
  - [ ] 3.1 Implement `application/config.py` with all Pydantic v2 config schemas
    - `WorkflowStep`, `EnvironmentConfig`, `EnvironmentsConfig`
    - `SCPConfig`, `CloudTrailConfig`, `AWSConfigConfig`, `BudgetConfig`, `GuardrailsEnvironmentConfig`, `GuardrailsConfig`
    - `IAMRoleConfig`, `AccessGroupConfig`, `AccessPoliciesEnvironmentConfig`, `AccessPoliciesConfig`
    - `RetryConfig`, `AppConfig` (with `persistence_backend`, `file_backend_path`, `dynamodb_table_name`, `log_level`, `workflow_timeout_seconds`)
    - _Requirements: 6.5, 9.1_

  - [ ] 3.2 Implement `application/logger.py` with `StructuredLogger` interface/protocol
    - Methods: `bind(**context)`, `info`, `warning`, `error`, `debug`
    - _Requirements: 7.1, 7.6, 10.4_

  - [ ] 3.3 Implement `application/use_cases.py` with `ProvisioningRequest`, `ProvisioningResult`, `ProvisionAccountUseCase`, `GetProvisioningStatusUseCase`, `ReloadConfigUseCase`
    - `ProvisionAccountUseCase.execute`: validate request → create `Account` → save pending record → run orchestrator → return result
    - `GetProvisioningStatusUseCase.execute`: find record or raise `AccountNotFoundError`
    - `ReloadConfigUseCase.execute`: delegate to `ConfigLoader.reload()`
    - _Requirements: 1.1, 1.2, 1.3, 1.4, 5.1, 5.5, 5.6_

  - [ ]* 3.4 Write unit tests for use cases
    - Test `ProvisionAccountUseCase` happy path with mock orchestrator and repository
    - Test `ProvisionAccountUseCase` with invalid account name raises 422-mappable error
    - Test `GetProvisioningStatusUseCase` raises `AccountNotFoundError` for unknown name
    - File: `tests/unit/application/test_provision_use_case.py`, `test_status_use_case.py`
    - _Requirements: 1.4, 5.6_

  - [ ] 3.5 Implement `application/orchestrator.py` with `ProvisioningOrchestrator` and `StepResult`
    - `run()`: iterate config workflow steps in order, resolve handler, execute, record `StepResult`
    - Required step failure: set `ProvisioningStatus.FAILED`, halt, record reason
    - Optional step failure: log warning, continue
    - `_resolve_step_handler()`: map handler string to method
    - Step handlers: `_step_create_account`, `_step_apply_scps`, `_step_enable_cloudtrail`, `_step_enable_config`, `_step_create_budget`, `_step_apply_tags`, `_step_configure_iam`
    - _Requirements: 2.1, 2.2, 2.3, 2.4, 2.5, 3.1–3.8, 4.1–4.7, 9.1–9.5_

  - [ ]* 3.6 Write unit tests for orchestrator
    - Test step execution order matches config
    - Test required step failure halts workflow and sets `FAILED`
    - Test optional step failure logs warning and continues
    - Test `StepRecord` timestamps are populated
    - File: `tests/unit/application/test_orchestrator.py`
    - _Requirements: 9.2, 9.3, 9.4, 9.5_

- [ ] 4. Checkpoint — domain and application layer complete
  - Ensure all tests pass, ask the user if questions arise.

- [~] 5. Infrastructure layer — retry decorator and structured logger
  - [ ] 5.1 Implement `infrastructure/aws/retry.py` with `with_retry` decorator and `_is_retryable`
    - Exponential backoff with full jitter: `delay = random(0, min(max_delay, base_delay * 2^attempt))`
    - Raise `RetryExhaustedError` after `max_attempts` exhausted
    - Only retry on error codes in `RETRYABLE_ERROR_CODES`
    - _Requirements: 8.1, 8.2, 8.3_

  - [ ]* 5.2 Write property test for retry behavior
    - **Property 22: Retry behavior for retryable errors**
    - **Validates: Requirements 8.1, 8.2, 8.3**
    - File: `tests/properties/test_retry.py`
    - Use `st.integers` for `max_attempts`, `st.floats` for delays; assert call count equals `max_attempts`

  - [ ]* 5.3 Write unit tests for retry decorator
    - Test non-retryable exception is re-raised immediately
    - Test retryable exception retries up to `max_attempts`
    - File: `tests/unit/infrastructure/test_retry.py`
    - _Requirements: 8.1, 8.3_

  - [ ] 5.4 Implement `infrastructure/logging/logger.py` with `StructuredLogger` using `structlog`
    - Configure JSON renderer; bind `correlation_id`, `account_name`, `environment`, `step`
    - `bind(**context)` returns new logger with merged context
    - Never log credentials or PII
    - _Requirements: 7.1, 7.2, 7.3, 7.4, 7.5, 7.6_

  - [ ]* 5.5 Write property test for log entry fields
    - **Property 18: Log entries contain all required fields**
    - **Validates: Requirements 7.1, 7.3**
    - File: `tests/properties/test_logging.py`
    - Capture log output and assert all required JSON fields present

  - [ ]* 5.6 Write property test for correlation ID uniqueness
    - **Property 19: Correlation IDs are unique across workflow executions**
    - **Validates: Requirements 7.2**
    - File: `tests/properties/test_logging.py`

- [~] 6. Infrastructure layer — AWS adapters
  - [ ] 6.1 Implement `infrastructure/aws/organizations.py` with `AWSOrganizationsClient`
    - `account_exists`: list accounts, return `account_id` or `None`
    - `create_account`: call `CreateAccount`, return `request_id`
    - `poll_account_creation`: poll until `SUCCEEDED` or `FAILED`, raise on `FAILED`
    - `attach_scp`: call `AttachPolicy`
    - `list_policies`: list SCPs in org
    - Apply `@with_retry` to all boto3 calls
    - _Requirements: 2.1, 2.3, 2.4, 2.6, 3.2_

  - [ ]* 6.2 Write unit tests for `AWSOrganizationsClient`
    - Mock boto3 session; test `account_exists` returns id when found, `None` when not
    - Test `poll_account_creation` terminates on `SUCCEEDED` and `FAILED`
    - File: `tests/unit/infrastructure/test_organizations.py`
    - _Requirements: 2.1, 2.4_

  - [ ] 6.3 Implement `infrastructure/aws/iam.py` with `AWSIAMClient`
    - `role_exists`, `create_role`, `update_role`, `attach_managed_policy`, `create_group`, `add_role_to_group`
    - Upsert pattern: check existence, create or update accordingly
    - Apply `@with_retry` to all boto3 calls
    - _Requirements: 4.2, 4.3, 4.5, 4.6_

  - [ ]* 6.4 Write unit tests for `AWSIAMClient`
    - Test upsert: role exists → update called; role absent → create called
    - File: `tests/unit/infrastructure/test_iam.py`
    - _Requirements: 4.6_

  - [ ] 6.5 Implement `infrastructure/aws/security.py` with `AWSSecurityClient`
    - `enable_cloudtrail`, `enable_aws_config`, `verify_scp_exists`, `apply_resource_tags`
    - `verify_scp_exists` raises `SCPNotFoundError` if policy absent
    - Apply `@with_retry` to all boto3 calls
    - _Requirements: 3.2, 3.3, 3.4, 3.5, 3.7_

  - [ ] 6.6 Implement `infrastructure/aws/budgets.py` with `AWSBudgetsClient`
    - `create_budget`, `budget_exists`
    - Apply `@with_retry` to all boto3 calls
    - _Requirements: 3.6_

- [~] 7. Infrastructure layer — config loader and persistence backends
  - [ ] 7.1 Implement `infrastructure/config/loader.py` with `ConfigLoader`
    - `load()`: read `environments.yaml`, `guardrails.yaml`, `access_policies.yaml` from `base_path`, parse with PyYAML, validate with Pydantic, return `AppConfig`
    - `reload()`: re-read files and return updated `AppConfig`
    - Raise `ConfigurationError` with file name and field detail on any validation failure
    - _Requirements: 6.1, 6.2, 6.3, 6.4, 6.5, 6.6, 10.3_

  - [ ]* 7.2 Write property test for config round-trip
    - **Property 16: Config load round-trip**
    - **Validates: Requirements 6.1, 6.2, 6.3, 6.6, 10.3**
    - File: `tests/properties/test_config_loader.py`
    - Write valid YAML to `tmp_path`, load, assert `AppConfig` fields match source

  - [ ]* 7.3 Write property test for malformed config error
    - **Property 17: Malformed config raises structured error**
    - **Validates: Requirements 6.4, 6.5**
    - File: `tests/properties/test_config_loader.py`
    - Generate configs with missing/wrong-type fields; assert `ConfigurationError` raised with file name

  - [ ]* 7.4 Write unit tests for `ConfigLoader`
    - Test load with fixture YAML files succeeds
    - Test missing file raises `ConfigurationError`
    - Test reload picks up updated file content
    - File: `tests/unit/infrastructure/test_config_loader.py`
    - _Requirements: 6.4, 6.6_

  - [ ] 7.5 Implement `infrastructure/persistence/file_repository.py` with `FileProvisioningRepository`
    - `save`: serialize record to JSON, write to `{base_path}/{account_name}.json`
    - `update`: overwrite existing file
    - `find_by_account_name`: read and deserialize file, return `None` if absent
    - `list_all`: read all JSON files in `base_path`
    - `_serialize` / `_deserialize`: handle all fields including nested `StepRecord` list and datetimes
    - _Requirements: 5.7_

  - [ ]* 7.6 Write property test for file repository round-trip
    - **Property 15: Repository round-trip preserves record integrity**
    - **Validates: Requirements 5.7**
    - File: `tests/properties/test_repository.py`
    - Use `provisioning_record_strategy()` from `tests/properties/strategies.py`; assert retrieved record equals saved record

  - [ ]* 7.7 Write unit tests for `FileProvisioningRepository`
    - Test save creates file; update overwrites; find returns `None` for missing; list_all returns all records
    - File: `tests/unit/infrastructure/test_file_repository.py`
    - _Requirements: 5.7_

  - [ ] 7.8 Implement `infrastructure/persistence/dynamodb_repository.py` with `DynamoDBProvisioningRepository`
    - Table schema: `PK=account_name`, `SK="RECORD"`
    - `save`, `update`, `find_by_account_name`, `list_all` using boto3 DynamoDB resource
    - _Requirements: 5.7_

  - [ ]* 7.9 Write unit tests for `DynamoDBProvisioningRepository`
    - Mock boto3 DynamoDB resource; test save/find/list round-trip
    - File: `tests/unit/infrastructure/test_dynamodb_repository.py`
    - _Requirements: 5.7_

- [ ] 8. Checkpoint — infrastructure layer complete
  - Ensure all tests pass, ask the user if questions arise.

- [~] 9. YAML configuration files
  - [ ] 9.1 Create `config/environments.yaml` with `dev`, `hml`, `prod` sections
    - Each section: `email_template`, `sso_enabled`, `workflow_steps` list with `name`, `handler`, `required`
    - Include all seven step handlers: `create_account`, `apply_scps`, `enable_cloudtrail`, `enable_config`, `create_budget`, `apply_tags`, `configure_iam`
    - `prod` should mark all steps `required: true`
    - _Requirements: 6.1, 9.1_

  - [ ] 9.2 Create `config/guardrails.yaml` with `dev`, `hml`, `prod` sections
    - Each section: `scps` list, `cloudtrail`, `aws_config`, `budget`, `mandatory_tags`
    - Use placeholder values (e.g., `p-xxxxxxxx` for policy IDs, `org-cloudtrail-logs` for buckets)
    - _Requirements: 6.2, 3.1_

  - [ ] 9.3 Create `config/access_policies.yaml` with `dev`, `hml`, `prod` sections
    - Each section: `roles` list (`AdminRole`, `ReadOnlyRole`) with `trust_policy`, `managed_policy_arns`, `sso_enabled`; `groups` list
    - _Requirements: 6.3, 4.1, 4.4_

- [~] 10. Interface layer — FastAPI app and router
  - [ ] 10.1 Implement `interfaces/api/exception_handlers.py`
    - Handlers for `AccountNotFoundError` → 404, `ValidationError` → 422, `ProvisioningError` → 500
    - Each returns `JSONResponse` with `{"error": "<type>", "detail": "<message>"}`
    - _Requirements: 1.4, 5.6_

  - [ ] 10.2 Implement `interfaces/api/router.py` with FastAPI `APIRouter`
    - `POST /accounts` → 202, calls `ProvisionAccountUseCase`
    - `GET /accounts/{account_name}/status` → 200, calls `GetProvisioningStatusUseCase`
    - `POST /config/reload` → 200, calls `ReloadConfigUseCase`
    - Dependency injection functions: `get_provision_use_case`, `get_status_use_case`, `get_reload_use_case`
    - _Requirements: 1.1, 5.5, 6.6_

  - [ ] 10.3 Implement `interfaces/api/app.py` — FastAPI application factory
    - Create `FastAPI` app, include router, register exception handlers, load config on startup
    - _Requirements: 6.1, 6.4_

  - [ ]* 10.4 Write unit tests for API router
    - Use `TestClient`; test `POST /accounts` returns 202 with valid body
    - Test `POST /accounts` returns 422 with invalid `account_name`
    - Test `GET /accounts/{name}/status` returns 404 for unknown name
    - Test `POST /config/reload` returns 200
    - File: `tests/unit/interfaces/test_api_router.py`
    - _Requirements: 1.1, 1.4, 5.5, 5.6_

- [~] 11. Interface layer — CLI
  - [ ] 11.1 Implement `interfaces/cli/commands.py` with Typer app
    - `provision-account --account-name <name> --environment <env>`: validate inputs, call `ProvisionAccountUseCase`, print result
    - Apply same validation rules as REST endpoint (reuse `ProvisioningRequest` construction)
    - _Requirements: 1.5, 1.6_

  - [ ]* 11.2 Write unit tests for CLI
    - Use `typer.testing.CliRunner`; test valid inputs produce success output
    - Test invalid `account_name` produces error output
    - File: `tests/unit/interfaces/test_cli.py`
    - _Requirements: 1.5, 1.6_

- [~] 12. Property-based tests — input validation and status lifecycle
  - [ ] 12.1 Create `tests/properties/strategies.py` with Hypothesis strategies
    - `account_name_strategy()`: `st.from_regex(r"^[a-zA-Z0-9\-_]{3,64}$", fullmatch=True)`
    - `invalid_account_name_strategy()`: `st.text().filter(...)`
    - `environment_strategy()`: `st.sampled_from(["dev", "hml", "prod"])`
    - `provisioning_record_strategy()`: composite strategy building a full `ProvisioningRecord`
    - `workflow_config_strategy()`: composite strategy building `EnvironmentConfig` with random step lists
    - _Requirements: 10.5_

  - [ ] 12.2 Write property test for input validation
    - **Property 1: Input validation rejects invalid inputs**
    - **Validates: Requirements 1.2, 1.3, 1.4**
    - File: `tests/properties/test_input_validation.py`
    - `@given(st.text(...), st.text(...))` — assert valid pairs construct without error, invalid pairs raise

  - [ ] 12.3 Write property test for CLI/API validation equivalence
    - **Property 2: CLI and API validation are equivalent**
    - **Validates: Requirements 1.6**
    - File: `tests/properties/test_input_validation.py`
    - For any `(account_name, environment)`, assert CLI and `ProvisioningRequest` accept/reject identically

  - [ ] 12.4 Write property test for provisioning status lifecycle
    - **Property 13: Provisioning status lifecycle is monotonically ordered**
    - **Validates: Requirements 5.1, 5.2, 5.3, 5.4**
    - File: `tests/properties/test_status_lifecycle.py`
    - Use `provisioning_record_strategy()`; assert `pending → running → success/failed` ordering

  - [ ] 12.5 Write property test for orchestrator step order
    - **Property 23: Workflow step order matches configuration**
    - **Validates: Requirements 9.1, 9.2**
    - File: `tests/properties/test_orchestrator.py`
    - Use `workflow_config_strategy()`; assert executed step names match config order exactly

  - [ ] 12.6 Write property test for required step failure halts workflow
    - **Property 6: Required step failure halts workflow and sets failed status**
    - **Validates: Requirements 2.5, 3.8, 4.7, 9.4**
    - File: `tests/properties/test_orchestrator.py`

  - [ ] 12.7 Write property test for optional step failure continues workflow
    - **Property 7: Optional step failure does not halt workflow**
    - **Validates: Requirements 9.3**
    - File: `tests/properties/test_orchestrator.py`

  - [ ] 12.8 Write property test for idempotent account provisioning
    - **Property 3: Idempotent account provisioning**
    - **Validates: Requirements 2.2**
    - File: `tests/properties/test_orchestrator.py`
    - Mock `account_exists` to return an existing ID; assert `CreateAccount` never called

  - [ ] 12.9 Write property test for step records completeness
    - **Property 24: Step records are complete**
    - **Validates: Requirements 9.5**
    - File: `tests/properties/test_orchestrator.py`
    - Assert every executed `StepRecord` has non-null `started_at`, `ended_at >= started_at`, non-null `success`

  - [ ] 12.10 Write property test for IAM role upsert idempotency
    - **Property 12: IAM role upsert is idempotent**
    - **Validates: Requirements 4.6**
    - File: `tests/properties/test_orchestrator.py`

  - [ ] 12.11 Write property test for email derived from config template
    - **Property 4: Account creation uses config-derived email**
    - **Validates: Requirements 2.3**
    - File: `tests/properties/test_orchestrator.py`
    - For any valid `(account_name, environment)`, assert email passed to `CreateAccount` matches `email_template.format(account_name=account_name)`

  - [ ] 12.12 Write property test for unknown account returns 404
    - **Property 14: Unknown account name returns 404**
    - **Validates: Requirements 5.6**
    - File: `tests/properties/test_status_lifecycle.py`
    - Use `st.text()` for unknown names; assert `GetProvisioningStatusUseCase` raises `AccountNotFoundError`

  - [ ] 12.13 Write property test for log level filtering
    - **Property 21: Log level filtering is respected**
    - **Validates: Requirements 7.5**
    - File: `tests/properties/test_logging.py`

  - [ ] 12.14 Write property test for error log entries contain context
    - **Property 20: Error log entries contain error context**
    - **Validates: Requirements 7.4**
    - File: `tests/properties/test_logging.py`

- [~] 13. Test fixtures
  - [ ] 13.1 Create `tests/fixtures/config/environments.yaml`, `guardrails.yaml`, `access_policies.yaml`
    - Minimal valid YAML matching Pydantic schemas, used by `ConfigLoader` unit and property tests
    - _Requirements: 10.3_

  - [ ] 13.2 Create `tests/fixtures/records/sample_record.json`
    - A serialized `ProvisioningRecord` in the file repository format, used by deserialization tests
    - _Requirements: 5.7_

- [~] 14. Wire everything together — dependency injection and entry point
  - [ ] 14.1 Implement `infrastructure/container.py` (or `interfaces/api/dependencies.py`) — dependency injection wiring
    - Instantiate `ConfigLoader`, `StructuredLogger`, repository (file or DynamoDB based on config), AWS clients, orchestrator, and use cases
    - Expose factory functions used by FastAPI `Depends()`
    - _Requirements: 6.1, 10.2_

  - [ ] 14.2 Implement `interfaces/cli/main.py` — CLI entry point
    - Import Typer app and call `app()` when run as `__main__`
    - Wire dependencies same as API (reuse container)
    - _Requirements: 1.5_

  - [ ] 14.3 Add `[project.scripts]` entry in `pyproject.toml` for `provision-account` CLI command
    - _Requirements: 1.5_

- [ ] 15. Final checkpoint — full integration
  - Ensure all tests pass, ask the user if questions arise.

## Notes

- Tasks marked with `*` are optional and can be skipped for a faster MVP
- Each task references specific requirements for traceability
- Property tests use `@settings(max_examples=100)` minimum; input validation tests use 500
- Each property test must include the comment: `# Feature: aws-account-provisioning, Property N: <text>`
- All AWS adapter methods must be decorated with `@with_retry` using the `RetryConfig` from `AppConfig`
- The `FileProvisioningRepository` is the default backend; `DynamoDBProvisioningRepository` is selected via `persistence_backend: "dynamodb"` in config
