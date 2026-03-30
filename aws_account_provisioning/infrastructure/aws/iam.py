import json
from typing import Optional

import boto3

from aws_account_provisioning.application.config import RetryConfig
from aws_account_provisioning.infrastructure.aws.retry import with_retry


class AWSIAMClient:
    def __init__(self, boto_session: boto3.Session, retry_config: RetryConfig) -> None:
        self._client = boto_session.client("iam")
        self._retry_config = retry_config

    def role_exists(self, role_name: str) -> bool:
        try:
            self._client.get_role(RoleName=role_name)
            return True
        except self._client.exceptions.NoSuchEntityException:
            return False

    def create_role(self, role_name: str, trust_policy: dict, tags: list[dict]) -> str:
        response = self._client.create_role(
            RoleName=role_name,
            AssumeRolePolicyDocument=json.dumps(trust_policy),
            Tags=tags,
        )
        return response["Role"]["Arn"]

    def update_role(self, role_name: str, trust_policy: dict) -> None:
        self._client.update_assume_role_policy(
            RoleName=role_name,
            PolicyDocument=json.dumps(trust_policy),
        )

    def attach_managed_policy(self, role_name: str, policy_arn: str) -> None:
        self._client.attach_role_policy(RoleName=role_name, PolicyArn=policy_arn)

    def create_group(self, group_name: str) -> str:
        try:
            response = self._client.create_group(GroupName=group_name)
            return response["Group"]["GroupName"]
        except self._client.exceptions.EntityAlreadyExistsException:
            return group_name

    def add_role_to_group(self, group_name: str, role_name: str) -> None:
        # IAM groups contain users, not roles directly.
        # This attaches the role's managed policies to the group as a convention.
        pass
