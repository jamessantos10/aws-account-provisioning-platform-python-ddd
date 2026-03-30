import json
from datetime import datetime
from pathlib import Path
from typing import Optional

from aws_account_provisioning.domain.entities import ProvisioningRecord, StepRecord
from aws_account_provisioning.domain.repositories import ProvisioningRepository
from aws_account_provisioning.domain.value_objects import (
    AccountId,
    AccountName,
    EnvironmentType,
    ProvisioningStatus,
)


class FileProvisioningRepository(ProvisioningRepository):
    """Stores provisioning records as JSON files under base_path/{account_name}.json"""

    def __init__(self, base_path: Path) -> None:
        self._base_path = base_path
        self._base_path.mkdir(parents=True, exist_ok=True)

    def save(self, record: ProvisioningRecord) -> None:
        path = self._record_path(record.account_name)
        path.write_text(json.dumps(self._serialize(record), indent=2))

    def update(self, record: ProvisioningRecord) -> None:
        self.save(record)

    def find_by_account_name(self, name: AccountName) -> Optional[ProvisioningRecord]:
        path = self._record_path(name)
        if not path.exists():
            return None
        data = json.loads(path.read_text())
        return self._deserialize(data)

    def list_all(self) -> list[ProvisioningRecord]:
        records = []
        for path in self._base_path.glob("*.json"):
            data = json.loads(path.read_text())
            records.append(self._deserialize(data))
        return records

    def _record_path(self, name: AccountName) -> Path:
        return self._base_path / f"{name.value}.json"

    def _serialize(self, record: ProvisioningRecord) -> dict:
        return {
            "account_name": record.account_name.value,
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
