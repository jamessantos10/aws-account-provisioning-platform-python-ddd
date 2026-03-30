"""CLI entry point: provision-account --account-name <name> --environment <env>"""
import sys
from pathlib import Path

import typer

# Ensure project root is on path when run directly
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from aws_account_provisioning.application.use_cases import ProvisioningRequest
from aws_account_provisioning.interfaces.api.dependencies import (
    get_app_config,
    get_logger,
    get_orchestrator,
    get_repository,
)
from aws_account_provisioning.application.use_cases import ProvisionAccountUseCase

app = typer.Typer(help="AWS Account Provisioner CLI")


@app.command("provision-account")
def provision_account(
    account_name: str = typer.Option(..., "--account-name", help="Name of the AWS account"),
    environment: str = typer.Option(..., "--environment", help="Target environment: dev, hml, prod"),
) -> None:
    """Provision a new AWS account."""
    import re

    if not re.match(r"^[a-zA-Z0-9\-_]{3,64}$", account_name):
        typer.echo(f"Error: account_name must match ^[a-zA-Z0-9-_]{{3,64}}$", err=True)
        raise typer.Exit(code=1)

    if environment not in ("dev", "hml", "prod"):
        typer.echo("Error: environment must be one of: dev, hml, prod", err=True)
        raise typer.Exit(code=1)

    use_case = ProvisionAccountUseCase(
        repository=get_repository(),
        orchestrator=get_orchestrator(),
        config=get_app_config(),
        logger=get_logger(),
    )

    result = use_case.execute(ProvisioningRequest(account_name=account_name, environment=environment))
    typer.echo(f"Status:         {result.status}")
    typer.echo(f"Correlation ID: {result.correlation_id}")
    if result.account_id:
        typer.echo(f"Account ID:     {result.account_id}")
    if result.message:
        typer.echo(f"Message:        {result.message}")

    if result.status == "failed":
        raise typer.Exit(code=1)


if __name__ == "__main__":
    app()
