from datetime import datetime
from typing import Optional

import boto3

from aws_account_provisioning.domain.entities import ProvisioningRecord, StepRecord
from aws_account_provisioning.domain.repositories import ProvisioningRepository
from aws_account_provisioning.domain.value_objects import (
    AccountId,
    AccountName,
    EnvironmentType,
    ProvisioningStatus,
)


class DynamoDBProvisioningRepository(ProvisioningRepository):
    """
    Stores provisioning records in DynamoDB.
    Table schema: PK=account_name (String), SK="RECORD" (String)
    """

    SK = "RECORD"

    def __init__(self, table_name: str, boto_session: boto3.Session) -> None:
        self._table = boto_session.resource("dynamodb").Table(table_name)

    def save(self, record: ProvisioningRecord) -> None:
        self._table.put_item(Item=self._serialize(record))

    def update(self, record: ProvisioningRecord) -> None:
        self.save(record)

    def find_by_account_name(self, name: AccountName) -> Optional[ProvisioningRecord]:
        response = self._table.get_item(Key={"account_name": name.value, "SK": self.SK})
        item = response.get("Item")
        return self._deserialize(item) if item else None

    def list_all(self) -> list[ProvisioningRecord]:
        response = self._table.scan()
        return [self._deserialize(item) for item in response.get("Items", [])]

    def _serialize(self, record: ProvisioningRecord) -> dict:
        return {
            "account_name": record.account_name.value,
            "SK": self.SK,
            "environment": record.environment.value,
            "correlation_id": record.correlation_id,
            "status": record.status.value,
            "created_at": record.created_at.isoformat(),
            "updated_at": record.updated_at.isoformat(),
            "account_id": record.account_id.value if record.account_id else None,
            "failure_reason": record.failure_reason,
            "completed_at": record.completed_at.isoformat() if record.completed_at else None,
            "steps": [
                {
                    "step_name": s.step_name,
                    "required": s.required,
                    "started_at": s.started_at.isoformat() if s.started_at else None,
                    "ended_at": s.ended_at.isoformat() if s.ended_at else None,
                    "success": s.success,
                    "error": s.error,
                }
                for s in record.steps
            ],
        }

    def _deserialize(self, data: dict) -> ProvisioningRecord:
        steps = [
            StepRecord(
                step_name=s["step_name"],
                required=s["required"],
                started_at=datetime.fromisoformat(s["started_at"]) if s.get("started_at") else None,
                ended_at=datetime.fromisoformat(s["ended_at"]) if s.get("ended_at") else None,
                success=s.get("success"),
                error=s.get("error"),
            )
            for s in data.get("steps", [])
        ]
        return ProvisioningRecord(
            account_name=AccountName(data["account_name"]),
            environment=EnvironmentType(data["environment"]),
            correlation_id=data["correlation_id"],
            status=ProvisioningStatus(data["status"]),
            created_at=datetime.fromisoformat(data["created_at"]),
            updated_at=datetime.fromisoformat(data["updated_at"]),
            account_id=AccountId(data["account_id"]) if data.get("account_id") else None,
            failure_reason=data.get("failure_reason"),
            completed_at=datetime.fromisoformat(data["completed_at"]) if data.get("completed_at") else None,
            steps=steps,
        )
