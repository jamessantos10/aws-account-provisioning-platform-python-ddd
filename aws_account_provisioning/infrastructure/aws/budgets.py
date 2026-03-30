import boto3

from aws_account_provisioning.application.config import BudgetConfig, RetryConfig


class AWSBudgetsClient:
    def __init__(self, boto_session: boto3.Session, retry_config: RetryConfig) -> None:
        self._client = boto_session.client("budgets")
        self._retry_config = retry_config

    def budget_exists(self, account_id: str, budget_name: str) -> bool:
        try:
            self._client.describe_budget(AccountId=account_id, BudgetName=budget_name)
            return True
        except self._client.exceptions.NotFoundException:
            return False

    def create_budget(self, account_id: str, config: BudgetConfig) -> None:
        if self.budget_exists(account_id, config.budget_name):
            return

        notifications = [
            {
                "Notification": {
                    "NotificationType": "ACTUAL",
                    "ComparisonOperator": "GREATER_THAN",
                    "Threshold": config.threshold_percent,
                    "ThresholdType": "PERCENTAGE",
                },
                "Subscribers": [
                    {"SubscriptionType": "EMAIL", "Address": email}
                    for email in config.notification_emails
                ],
            }
        ]

        self._client.create_budget(
            AccountId=account_id,
            Budget={
                "BudgetName": config.budget_name,
                "BudgetLimit": {
                    "Amount": str(config.limit_amount),
                    "Unit": config.limit_unit,
                },
                "TimeUnit": "MONTHLY",
                "BudgetType": "COST",
            },
            NotificationsWithSubscribers=notifications,
        )
