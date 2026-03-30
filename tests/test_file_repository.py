import tempfile
from datetime import datetime, timezone
from pathlib import Path

import pytest

from aws_account_provisioning.domain.entities import ProvisioningRecord
from aws_account_provisioning.domain.value_objects import (
    AccountId,
    AccountName,
    EnvironmentType,
    ProvisioningStatus,
)
from aws_account_provisioning.infrastructure.persistence.file_repository import (
    FileProvisioningRepository,
)


def make_record(name: str = "test-account") -> ProvisioningRecord:
    now = datetime.now(timezone.utc)
    return ProvisioningRecord(
        account_name=AccountName(name),
        environment=EnvironmentType.DEV,
        correlation_id="corr-abc",
        status=ProvisioningStatus.PENDING,
        created_at=now,
        updated_at=now,
    )


class TestFileProvisioningRepository:
    def test_save_and_find(self, tmp_path):
        repo = FileProvisioningRepository(tmp_path)
        record = make_record()
        repo.save(record)

        found = repo.find_by_account_name(AccountName("test-account"))
        assert found is not None
        assert found.correlation_id == "corr-abc"
        assert found.status == ProvisioningStatus.PENDING

    def test_update(self, tmp_path):
        repo = FileProvisioningRepository(tmp_path)
        record = make_record()
        repo.save(record)
        record.mark_running()
        repo.update(record)

        found = repo.find_by_account_name(AccountName("test-account"))
        assert found.status == ProvisioningStatus.RUNNING

    def test_find_missing_returns_none(self, tmp_path):
        repo = FileProvisioningRepository(tmp_path)
        assert repo.find_by_account_name(AccountName("nope-acc")) is None

    def test_list_all(self, tmp_path):
        repo = FileProvisioningRepository(tmp_path)
        repo.save(make_record("account-one"))
        repo.save(make_record("account-two"))
        all_records = repo.list_all()
        assert len(all_records) == 2

    def test_roundtrip_with_account_id(self, tmp_path):
        repo = FileProvisioningRepository(tmp_path)
        record = make_record()
        record.mark_success(AccountId("123456789012"))
        repo.save(record)

        found = repo.find_by_account_name(AccountName("test-account"))
        assert found.account_id == AccountId("123456789012")
        assert found.status == ProvisioningStatus.SUCCESS
