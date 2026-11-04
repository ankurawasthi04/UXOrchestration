from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://ux:ux@localhost:5432/ux"
    redis_url: str = "redis://localhost:6379/0"
    workspace_root: str = "./workspaces"
    preview_root: str = "/var/lib/ux/previews"
    max_correction_attempts: int = 2
    generation_job_timeout: int = 10800
    run_max_requests: int = 200
    run_max_tokens: int = 3000000
    run_max_seconds: int = 10800
    run_lease_seconds: int = 900
    project_active_run_limit: int = 2
    provider_max_concurrency: int = Field(default=3,ge=1,le=20)
    provider_min_interval_seconds: float = Field(default=0.5,ge=0,le=60)
    provider_wait_seconds: float = Field(default=300,gt=0,le=3600)
    deployment_mode: Literal['local','production'] = 'local'
    oidc_tenant_claim: str = 'tenant_id'
    oidc_client_id: str = ''
    oidc_client_secret: str = ''
    oidc_redirect_uri: str = ''
    public_app_url: str = 'http://localhost:8080'
    public_preview_url: str = 'http://localhost:8081'
    session_secret: str = ''
    session_lifetime_seconds: int = 3600
    session_cookie_domain: str = ''
    api_cors_origins: str = "http://localhost:5173,http://localhost:8080"
    auth_mode: Literal["local", "oidc"] = "local"
    oidc_issuer: str = ""
    oidc_audience: str = ""
    oidc_jwks_url: str = ""
    app_encryption_key: str = ""
    s3_endpoint_url: str = ""
    s3_bucket: str = "ux-assets"
    s3_access_key: str = "minio"
    s3_secret_key: str = "change-me-locally"


settings = Settings()
