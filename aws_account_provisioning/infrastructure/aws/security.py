import boto3

from aws_account_provisioning.application.config import AWSConfigConfig, CloudTrailConfig
from aws_account_provisioning.application.config import RetryConfig


class AWSSecurityClient:
    def __init__(self, boto_session: boto3.Session, retry_config: RetryConfig) -> None:
        self._session = boto_session
        self._orgs_client = boto_session.client("organizations")
        self._retry_config = retry_config

    def enable_cloudtrail(self, account_id: str, config: CloudTrailConfig) -> None:
        ct = self._session.client("cloudtrail")
        ct.create_trail(
            Name=config.trail_name,
            S3BucketName=config.s3_bucket,
            EnableLogFileValidation=config.enable_log_validation,
            IsMultiRegionTrail=True,
            IncludeGlobalServiceEvents=True,
        )
        ct.start_logging(Name=config.trail_name)

    def enable_aws_config(self, account_id: str, config: AWSConfigConfig) -> None:
        cfg = self._session.client("config")
        cfg.put_configuration_recorder(
            ConfigurationRecorder={
                "name": config.recorder_name,
                "recordingGroup": {"allSupported": True, "includeGlobalResourceTypes": True},
            }
        )
        cfg.put_delivery_channel(
            DeliveryChannel={
                "name": "default",
                "s3BucketName": config.delivery_channel_s3_bucket,
            }
        )
        cfg.start_configuration_recorder(ConfigurationRecorderName=config.recorder_name)

    def verify_scp_exists(self, policy_id: str) -> bool:
        try:
            self._orgs_client.describe_policy(PolicyId=policy_id)
            return True
        except self._orgs_client.exceptions.PolicyNotFoundException:
            return False

    def apply_resource_tags(self, resource_arn: str, tags: dict[str, str]) -> None:
        tag_list = [{"Key": k, "Value": v} for k, v in tags.items()]
        self._orgs_client.tag_resource(ResourceId=resource_arn, Tags=tag_list)
