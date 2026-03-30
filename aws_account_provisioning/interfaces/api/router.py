from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, field_validator

from aws_account_provisioning.application.use_cases import (
    GetProvisioningStatusUseCase,
    ProvisionAccountUseCase,
    ProvisioningRequest,
    ReloadConfigUseCase,
)
from aws_account_provisioning.domain.exceptions import AccountNotFoundError
from aws_account_provisioning.interfaces.api.dependencies import (
    get_provision_use_case,
    get_reload_use_case,
    get_status_use_case,
)

router = APIRouter()


class ProvisionAccountRequest(BaseModel):
    account_name: str
    environment: str

    @field_validator("account_name")
    @classmethod
    def validate_account_name(cls, v: str) -> str:
        import re
        if not re.match(r"^[a-zA-Z0-9\-_]{3,64}$", v):
            raise ValueError("account_name must match ^[a-zA-Z0-9-_]{3,64}$")
        return v

    @field_validator("environment")
    @classmethod
    def validate_environment(cls, v: str) -> str:
        if v not in ("dev", "hml", "prod"):
            raise ValueError("environment must be one of: dev, hml, prod")
        return v


class ProvisioningResultResponse(BaseModel):
    correlation_id: str
    account_name: str
    status: str
    account_id: Optional[str] = None
    message: Optional[str] = None


class ProvisioningStatusResponse(BaseModel):
    account_name: str
    environment: str
    status: str
    correlation_id: str
    account_id: Optional[str] = None
    failure_reason: Optional[str] = None


@router.post("/accounts", status_code=202, response_model=ProvisioningResultResponse)
async def provision_account(
    body: ProvisionAccountRequest,
    use_case: ProvisionAccountUseCase = Depends(get_provision_use_case),
) -> ProvisioningResultResponse:
    result = use_case.execute(ProvisioningRequest(
        account_name=body.account_name,
        environment=body.environment,
    ))
    return ProvisioningResultResponse(
        correlation_id=result.correlation_id,
        account_name=result.account_name,
        status=result.status,
        account_id=result.account_id,
        message=result.message,
    )


@router.get("/accounts/{account_name}/status", response_model=ProvisioningStatusResponse)
async def get_account_status(
    account_name: str,
    use_case: GetProvisioningStatusUseCase = Depends(get_status_use_case),
) -> ProvisioningStatusResponse:
    try:
        record = use_case.execute(account_name)
    except AccountNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return ProvisioningStatusResponse(
        account_name=str(record.account_name),
        environment=record.environment.value,
        status=record.status.value,
        correlation_id=record.correlation_id,
        account_id=str(record.account_id) if record.account_id else None,
        failure_reason=record.failure_reason,
    )


@router.post("/config/reload", status_code=200)
async def reload_config(
    use_case: ReloadConfigUseCase = Depends(get_reload_use_case),
) -> dict:
    use_case.execute()
    return {"message": "Configuration reloaded successfully"}
