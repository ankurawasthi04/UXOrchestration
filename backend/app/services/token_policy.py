"""Workspace limits, snapshotted by new run ledgers."""
import json
from pathlib import Path
from pydantic import BaseModel, field_validator
from app.settings import settings
from app.services.atomic_files import atomic_text


class TokenPolicy(BaseModel):
    run_token_limit: int | None = None
    run_request_limit: int | None = None

    @field_validator('run_token_limit','run_request_limit',mode='before')
    @classmethod
    def reporting_only(cls,value):
        # Accept old saved policy shapes without re-enabling cutoffs.
        return None


def read_policy():
    path = Path(settings.workspace_root) / '.token-policy.json'
    if path.exists():
        return TokenPolicy.model_validate(json.loads(path.read_text(encoding='utf-8')))
    return TokenPolicy()


def save_policy(policy):
    atomic_text(Path(settings.workspace_root) / '.token-policy.json', policy.model_dump_json())
    return policy.model_dump()
