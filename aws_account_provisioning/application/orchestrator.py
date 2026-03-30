import signal
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Callable, Optional

from aws_account_provisioning.domain.entities import ProvisioningRecord, StepRecord
from aws_account_provisioning.domain.exceptions import WorkflowError
from aws_account_provisioning.domain.repositories import ProvisioningRepository
from aws_account_provisioning.domain.value_objects import AccountId

if TYPE_CHECKING:
    from aws_account_provisioning.application.config import AppConfig, WorkflowStep
    from aws_account_provisioning.infrastructure.aws.budgets import AWSBudgetsClient
    from aws_account_provisioning.infrastructure.aws.iam import AWSIAMClient
    from aws_account_provisioning.infrastructure.aws.organizations import AWSOrganizationsClient
    from aws_account_provisioning.infrastructure.aws.security import AWSSecurityClient
    from aws_account_provisioning.infrastructure.logging.logger import StructuredLogger


@dataclass
class StepContext:
    record: ProvisioningRecord
    config: "AppConfig"
    logger: "StructuredLogger"
    account_id: Optional[str] = None


class ProvisioningOrchestrator:
    def __init__(
        self,
        repository: ProvisioningRepository,
        aws_orgs: "AWSOrganizationsClient",
        aws_iam: "AWSIAMClient",
        aws_security: "AWSSecurityClient",
        aws_budgets: "AWSBudgetsClient",
    ) -> None:
        self._repo = repository
        self._orgs = aws_orgs
        self._iam = aws_iam
        self._security = aws_security
        self._budgets = aws_budgets

    def run(
        self,
        record: ProvisioningRecord,
        config: "AppConfig",
        logger: "StructuredLogger",
    ) -> None:
        record.mark_running()
        self._repo.update(record)

        env_key = record.environment.value
        env_config = getattr(config.environments, env_key)
        steps = env_config.workflow_steps

        ctx = StepContext(record=record, config=config, logger=logger)

        timeout = config.workflow_timeout_seconds

        def _timeout_handler(signum, frame):
            raise TimeoutError(f"Workflow exceeded {timeout}s timeout")

        signal.signal(signal.SIGALRM, _timeout_handler)
        signal.alarm(timeout)

        try:
            for step in steps:
                self._execute_step(step, ctx)
                if record.status.value == "failed":
                    return
        finally:
            signal.alarm(0)

        if record.account_id:
            record.mark_success(record.account_id)
        else:
            record.mark_failed("No account_id set after workflow completion")
        self._repo.update(record)

    def _execute_step(self, step: "WorkflowStep", ctx: StepContext) -> None:
        handler = self._resolve_step_handler(step.handler)
        step_record = StepRecord(
            step_name=step.name,
            required=step.required,
            started_at=datetime.now(timezone.utc),
        )
        ctx.record.steps.append(step_record)

        ctx.logger.info("Executing step", step=step.name)
        try:
            handler(ctx)
            step_record.success = True
            step_record.ended_at = datetime.now(timezone.utc)
            ctx.logger.info("Step completed", step=step.name)
        except Exception as exc:
            step_record.success = False
            step_record.ended_at = datetime.now(timezone.utc)
            step_record.error = str(exc)
            ctx.logger.error("Step failed", step=step.name, error=str(exc))
            if step.required:
                ctx.record.mark_failed(f"Step '{step.name}' failed: {exc}")
                self._repo.update(ctx.record)
            else:
                ctx.logger.warning("Optional step failed, continuing", step=step.name)

    def _resolve_step_handler(self, handler_name: str) -> Callable:
        handlers = {
            "create_account": self._step_create_account,
            "apply_scps": self._step_apply_scps,
            "enable_cloudtrail": self._step_enable_cloudtrail,
            "enable_config": self._step_enable_config,
            "create_budget": self._step_create_budget,
            "apply_tags": self._step_apply_tags,
            "configure_iam": self._step_configure_iam,
        }
        if handler_name not in handlers:
            raise WorkflowError(handler_name, f"Unknown handler '{handler_name}'")
        return handlers[handler_name]

    def _step_create_account(self, ctx: StepContext) -> None:
        account_name = str(ctx.record.account_name)
        env_key = ctx.record.environment.value
        env_config = getattr(ctx.config.environments, env_key)
        email = env_config.email_template.format(account_name=account_name)

        existing_id = self._orgs.account_exists(account_name)
        if existing_id:
            ctx.logger.info("Account already exists in Organizations", account_id=existing_id)
            ctx.record.account_id = AccountId(existing_id)
            ctx.account_id = existing_id
            return

        account_id = self._orgs.create_account(account_name, email)
        ctx.record.account_id = AccountId(account_id)
        ctx.account_id = account_id
        ctx.logger.info("Account created", account_id=account_id)

    def _step_apply_scps(self, ctx: StepContext) -> None:
        env_key = ctx.record.environment.value
        guardrails_env = getattr(ctx.config.guardrails, env_key)
        account_id = str(ctx.record.account_id)

        for scp in guardrails_env.scps:
            if not self._security.verify_scp_exists(scp.policy_id):
                raise WorkflowError("apply_scps", f"SCP '{scp.policy_id}' not found in organization")
            self._orgs.attach_scp(account_id, scp.policy_id)
            ctx.logger.info("SCP attached", policy_id=scp.policy_id)

    def _step_enable_cloudtrail(self, ctx: StepContext) -> None:
        env_key = ctx.record.environment.value
        guardrails_env = getattr(ctx.config.guardrails, env_key)
        account_id = str(ctx.record.account_id)
        self._security.enable_cloudtrail(account_id, guardrails_env.cloudtrail)
        ctx.logger.info("CloudTrail enabled")

    def _step_enable_config(self, ctx: StepContext) -> None:
        env_key = ctx.record.environment.value
        guardrails_env = getattr(ctx.config.guardrails, env_key)
        account_id = str(ctx.record.account_id)
        self._security.enable_aws_config(account_id, guardrails_env.aws_config)
        ctx.logger.info("AWS Config enabled")

    def _step_create_budget(self, ctx: StepContext) -> None:
        env_key = ctx.record.environment.value
        guardrails_env = getattr(ctx.config.guardrails, env_key)
        account_id = str(ctx.record.account_id)
        self._budgets.create_budget(account_id, guardrails_env.budget)
        ctx.logger.info("Budget created")

    def _step_apply_tags(self, ctx: StepContext) -> None:
        env_key = ctx.record.environment.value
        guardrails_env = getattr(ctx.config.guardrails, env_key)
        account_id = str(ctx.record.account_id)
        account_arn = f"arn:aws:organizations::*:account/*/{account_id}"
        self._security.apply_resource_tags(account_arn, guardrails_env.mandatory_tags)
        ctx.logger.info("Mandatory tags applied")

    def _step_configure_iam(self, ctx: StepContext) -> None:
        env_key = ctx.record.environment.value
        access_env = getattr(ctx.config.access_policies, env_key)
        account_id = str(ctx.record.account_id)

        for role_cfg in access_env.roles:
            if self._iam.role_exists(role_cfg.role_name):
                self._iam.update_role(role_cfg.role_name, role_cfg.trust_policy)
            else:
                self._iam.create_role(
                    role_cfg.role_name,
                    role_cfg.trust_policy,
                    [{"Key": "ManagedBy", "Value": "provisioner"}],
                )
            for policy_arn in role_cfg.managed_policy_arns:
                self._iam.attach_managed_policy(role_cfg.role_name, policy_arn)
            ctx.logger.info("IAM role configured", role=role_cfg.role_name)

        for group_cfg in access_env.groups:
            self._iam.create_group(group_cfg.group_name)
            for role_name in group_cfg.roles:
                self._iam.add_role_to_group(group_cfg.group_name, role_name)
            ctx.logger.info("Access group configured", group=group_cfg.group_name)
