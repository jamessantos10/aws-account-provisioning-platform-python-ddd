import pytest

from aws_account_provisioning.domain.value_objects import (
    AccountId,
    AccountName,
    EnvironmentType,
    ProvisioningStatus,
)


class TestAccountName:
    def test_valid_names(self):
        for name in ("abc", "my-account", "account_123", "A" * 64):
            assert AccountName(name).value == name

    def test_too_short(self):
        with pytest.raises(ValueError):
            AccountName("ab")

    def test_too_long(self):
        with pytest.raises(ValueError):
            AccountName("a" * 65)

    def test_invalid_chars(self):
        with pytest.raises(ValueError):
            AccountName("my account!")

    def test_str(self):
        assert str(AccountName("my-account")) == "my-account"


class TestAccountId:
    def test_valid(self):
        assert AccountId("123456789012").value == "123456789012"

    def test_too_short(self):
        with pytest.raises(ValueError):
            AccountId("12345")

    def test_non_digits(self):
        with pytest.raises(ValueError):
            AccountId("12345678901a")


class TestEnvironmentType:
    def test_valid_values(self):
        assert EnvironmentType("dev") == EnvironmentType.DEV
        assert EnvironmentType("hml") == EnvironmentType.HML
        assert EnvironmentType("prod") == EnvironmentType.PROD

    def test_invalid(self):
        with pytest.raises(ValueError):
            EnvironmentType("staging")


class TestProvisioningStatus:
    def test_all_values(self):
        for v in ("pending", "running", "success", "failed"):
            assert ProvisioningStatus(v).value == v
