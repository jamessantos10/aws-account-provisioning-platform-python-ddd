from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from aws_account_provisioning.interfaces.api.router import router


def create_app() -> FastAPI:
    app = FastAPI(
        title="AWS Account Provisioner",
        description="Automates AWS account provisioning via Organizations",
        version="1.0.0",
    )

    @app.exception_handler(ValidationError)
    async def validation_error_handler(request: Request, exc: ValidationError):
        return JSONResponse(status_code=422, content={"detail": exc.errors()})

    app.include_router(router)
    return app


app = create_app()
