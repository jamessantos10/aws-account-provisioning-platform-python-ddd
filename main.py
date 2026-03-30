"""Entry point: uvicorn main:app --reload"""
from aws_account_provisioning.interfaces.api.app import app  # noqa: F401
