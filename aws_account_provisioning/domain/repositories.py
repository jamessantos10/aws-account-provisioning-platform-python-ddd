from abc import ABC, abstractmethod
from typing import Optional

from aws_account_provisioning.domain.entities import ProvisioningRecord
from aws_account_provisioning.domain.value_objects import AccountName


class ProvisioningRepository(ABC):
    @abstractmethod
    def save(self, record: ProvisioningRecord) -> None: ...

    @abstractmethod
    def update(self, record: ProvisioningRecord) -> None: ...

    @abstractmethod
    def find_by_account_name(self, name: AccountName) -> Optional[ProvisioningRecord]: ...

    @abstractmethod
    def list_all(self) -> list[ProvisioningRecord]: ...
