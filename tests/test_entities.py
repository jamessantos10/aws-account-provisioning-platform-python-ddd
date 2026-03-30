from datetime import datetime, timezone

import pytest

from aws_account_provisioning.domain.entities import Account, ProvisioningRecord
from aws_account_provisioning.domain.value_objects import (
    AccountId,
    AccountName,
    EnvironmentType,
    ProvisioningStatus,
)


def make_record(**kwargs) -> ProvisioningRecord:
    now = datetime.now(timezone.utc)
    defaults = dict(
        account_name=AccountName("test-account"),
        environment=EnvironmentType.DEV,
        correlation_id="corr-123",
        status=ProvisioningStatus.PENDING,
        created_at=now,
        updated_at=now,
    )
    defaults.update(kwargs)
    return ProvisioningRecord(**defaults)


class TestAccount:
    def test_valid(self):
        acc = Account(
            name=AccountName("my-account"),
            environment=EnvironmentType.DEV,
            email="test@example.com",
        )
        assert acc.name.value == "my-account"

    def test_empty_email_raises(self):
        with pytest.raises(ValueError):
            Account(
                name=AccountName("my-account"),
                environment=EnvironmentType.DEV,
                email="",
            )


class TestProvisioningRecord:
    def test_mark_running(self):
        record = make_record()
        record.mark_running()
        assert record.status == ProvisioningStatus.RUNNING

    def test_mark_success(self):
        record = make_record()
        record.mark_success(AccountId("123456789012"))
        assert record.status == ProvisioningStatus.SUCCESS
        assert record.account_id == AccountId("123456789012")
        assert record.completed_at is not None

    def test_mark_failed(self):
        record = make_record()
        record.mark_failed("Something went wrong")
        assert record.status == ProvisioningStatus.FAILED
        assert record.failure_reason == "Something went wrong"
        assert record.completed_at is not None
