import time
from typing import Optional

import boto3

from aws_account_provisioning.application.config import RetryConfig
from aws_account_provisioning.domain.exceptions import WorkflowError
from aws_account_provisioning.infrastructure.aws.retry import with_retry


class AWSOrganizationsClient:
    def __init__(self, boto_session: boto3.Session, retry_config: RetryConfig) -> None:
        self._client = boto_session.client("organizations")
        self._retry_config = retry_config

    def account_exists(self, account_name: str) -> Optional[str]:
        """Returns account_id if found, else None."""
        paginator = self._client.get_paginator("list_accounts")
        for page in paginator.paginate():
            for account in page["Accounts"]:
                if account["Name"] == account_name and account["Status"] == "ACTIVE":
                    return account["Id"]
        return None

    def create_account(self, account_name: str, email: str) -> str:
        """Creates account and polls until SUCCEEDED. Returns account_id."""
        response = self._client.create_account(AccountName=account_name, Email=email)
        request_id = response["CreateAccountStatus"]["Id"]
        return self.poll_account_creation(request_id)

    def poll_account_creation(self, request_id: str) -> str:
        interval = self._retry_config.base_delay_seconds
        max_attempts = self._retry_config.max_attempts * 10  # longer poll window

        for _ in range(max_attempts):
            status = self._client.describe_create_account_status(
                CreateAccountRequestId=request_id
            )["CreateAccountStatus"]
            state = status["State"]
            if state == "SUCCEEDED":
                return status["AccountId"]
            if state == "FAILED":
                raise WorkflowError(
                    "create_account",
                    status.get("FailureReason", "Unknown failure"),
                )
            time.sleep(interval)

        raise WorkflowError("create_account", "Polling timed out waiting for account creation")

    @with_retry.__func__ if hasattr(with_retry, "__func__") else with_retry  # type: ignore
    def attach_scp(self, account_id: str, policy_id: str) -> None:
        self._client.attach_policy(PolicyId=policy_id, TargetId=account_id)

    def list_policies(self, filter: str = "SERVICE_CONTROL_POLICY") -> list[dict]:
        paginator = self._client.get_paginator("list_policies")
        policies = []
        for page in paginator.paginate(Filter=filter):
            policies.extend(page["Policies"])
        return policies
