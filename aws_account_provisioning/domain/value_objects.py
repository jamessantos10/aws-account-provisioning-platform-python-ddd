import re
from enum import Enum
from dataclasses import dataclass

ACCOUNT_NAME_PATTERN = re.compile(r"^[a-zA-Z0-9\-_]{3,64}$")


@dataclass(frozen=True)
class AccountName:
    value: str

    def __post_init__(self) -> None:
        if not ACCOUNT_NAME_PATTERN.match(self.value):
            raise ValueError(
                f"AccountName '{self.value}' must match pattern {ACCOUNT_NAME_PATTERN.pattern}"
            )

    def __str__(self) -> str:
        return self.value


@dataclass(frozen=True)
class AccountId:
    value: str

    def __post_init__(self) -> None:
        if not re.match(r"^\d{12}$", self.value):
            raise ValueError(f"AccountId must be a 12-digit string, got '{self.value}'")

    def __str__(self) -> str:
        return self.value


class EnvironmentType(str, Enum):
    DEV = "dev"
    HML = "hml"
    PROD = "prod"


class ProvisioningStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
