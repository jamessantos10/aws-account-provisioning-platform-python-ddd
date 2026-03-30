class DomainError(Exception):
    """Base domain exception."""


class AccountNotFoundError(DomainError):
    def __init__(self, account_name: str) -> None:
        super().__init__(f"Account '{account_name}' not found")
        self.account_name = account_name


class AccountAlreadyExistsError(DomainError):
    def __init__(self, account_name: str) -> None:
        super().__init__(f"Account '{account_name}' already exists")
        self.account_name = account_name


class WorkflowError(DomainError):
    def __init__(self, step: str, reason: str) -> None:
        super().__init__(f"Workflow step '{step}' failed: {reason}")
        self.step = step
        self.reason = reason


class GuardrailError(DomainError):
    def __init__(self, guardrail: str, reason: str) -> None:
        super().__init__(f"Guardrail '{guardrail}' failed: {reason}")
        self.guardrail = guardrail
        self.reason = reason


class ConfigurationError(DomainError):
    def __init__(self, file: str, reason: str) -> None:
        super().__init__(f"Configuration error in '{file}': {reason}")
        self.file = file
        self.reason = reason
