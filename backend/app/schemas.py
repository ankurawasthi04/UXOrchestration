import uuid
from typing import Literal
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

from app.models import RunStatus, UIMode


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=180)
    identity: dict[str, str] = Field(default_factory=dict)
    description: str = ""
    requirements: str = ""
    source_extraction_id: uuid.UUID | None = None
    ui_mode: UIMode
    ui_technology: Literal["HTML", "REACT"] = "HTML"
    codebase_enabled: bool = False
    project_framework: str = Field(default="AUTO", min_length=1, max_length=120)
    dbim_rule_set_version: str | None = None
    knowledge_base_id: uuid.UUID | None = None
    portal_url: str | None = Field(default=None, max_length=1200)
    portal_username: str | None = Field(default=None, max_length=500)
    portal_password: SecretStr | None = Field(default=None, max_length=2000, repr=False)


class ProjectUpdate(BaseModel):
    identity: dict[str, str] | None = None
    name: str | None = None
    description: str | None = None
    requirements: str | None = None
    source_extraction_id: uuid.UUID | None = None
    ui_mode: UIMode | None = None
    ui_technology: Literal["HTML", "REACT"] | None = None
    codebase_enabled: bool | None = None
    project_framework: str | None = Field(default=None, min_length=1, max_length=120)
    dbim_rule_set_version: str | None = None
    knowledge_base_id: uuid.UUID | None = None
    portal_url: str | None = Field(default=None, max_length=1200)
    portal_username: str | None = Field(default=None, max_length=500)
    portal_password: SecretStr | None = Field(default=None, max_length=2000, repr=False)
    clear_portal_password: bool = False


class ProjectRead(BaseModel):
    identity: dict[str, str] = Field(default_factory=dict)
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    description: str
    requirements: str
    source_extraction_id: uuid.UUID | None = None
    ui_mode: UIMode
    ui_technology: Literal["HTML", "REACT"] = "HTML"
    codebase_enabled: bool = False
    project_framework: str = "AUTO"
    codebase_profile_status: str = "NOT_UPLOADED"
    codebase_file_count: int = 0
    codebase_template_count: int = 0
    codebase_page_example_count: int = 0
    codebase_form_example_count: int = 0
    detected_framework: str | None = None
    dbim_rule_set_version: str | None
    knowledge_base_id: uuid.UUID | None
    portal_url: str | None = None
    portal_username: str | None = None
    portal_password_configured: bool = False
    portal_inspected_at: datetime | None = None
    portal_profile_status: str = "NOT_INSPECTED"
    created_at: datetime

    @field_validator("portal_profile_status", mode="before")
    @classmethod
    def project_portal_profile_status(cls, value):
        return value or "NOT_INSPECTED"


class RunCreate(BaseModel):
    continue_from_run_id: uuid.UUID | None = None


class OwnerAnswer(BaseModel):
    kind: Literal['CLARIFICATION','APPROVED_CONTENT'] = 'CLARIFICATION'
    item_id: str = Field(min_length=1,max_length=100)
    answer: str = Field(min_length=1,max_length=12000)
    asset_ids: list[uuid.UUID] = Field(default_factory=list,max_length=30)


class OwnerAnswers(BaseModel):
    revision: str = Field(min_length=64,max_length=64)
    answers: list[OwnerAnswer] = Field(min_length=1,max_length=100)


class ResumeReview(BaseModel):
    revision: str = Field(min_length=64,max_length=64)


class RunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    project_id: uuid.UUID
    ui_mode: UIMode
    ui_technology: Literal["HTML", "REACT"] = "HTML"
    status: RunStatus
    state: dict
    correction_attempt: int
    max_correction_attempts: int
    created_at: datetime


class EventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    step_id: str
    status: str
    message: str
    details: dict
    created_at: datetime


class LLMConfigurationUpdate(BaseModel):
    provider: str = "openai-compatible"
    api_base_url: str = Field(min_length=8, max_length=500)
    model: str = Field(min_length=1, max_length=180)
    api_version: str = Field(default="2024-10-21", min_length=1, max_length=40, pattern=r"^[A-Za-z0-9._-]+$")
    model_routes: dict[str, str] | None = None
    api_key: str | None = None
    clear_api_key: bool = False

    @field_validator("provider")
    @classmethod
    def validate_provider(cls, value: str) -> str:
        from app.services.providers import PROVIDER_BY_ID

        normalized = value.strip().lower()
        if normalized == "openai-compatible":
            normalized = "custom"
        if normalized not in PROVIDER_BY_ID:
            raise ValueError("Choose a supported provider or Custom OpenAI-compatible")
        return normalized

    @field_validator("model_routes")
    @classmethod
    def validate_model_routes(cls, value: dict[str, str] | None) -> dict[str, str] | None:
        if value is None:
            return value
        allowed = {"planning", "design", "coding", "visual_review", "verification"}
        if set(value) - allowed:
            raise ValueError("Model routes contain an unsupported role")
        if any(not isinstance(model, str) or not model.strip() or len(model) > 180 for model in value.values()):
            raise ValueError("Each model route must contain a model ID up to 180 characters")
        return {role: model.strip() for role, model in value.items()}

    @field_validator("api_base_url")
    @classmethod
    def validate_endpoint(cls, value: str) -> str:
        from urllib.parse import urlparse

        parsed = urlparse(value)
        if parsed.scheme not in {"https", "http"} or not parsed.hostname or parsed.username or parsed.password or parsed.fragment:
            raise ValueError("Endpoint must be an HTTP(S) base URL without embedded credentials or fragments")
        if parsed.scheme == "http" and parsed.hostname not in {"localhost", "127.0.0.1", "::1"}:
            raise ValueError("Remote model endpoints must use HTTPS")
        return value.rstrip("/")


class AgentCreate(BaseModel):
    key: str = Field(min_length=2, max_length=100, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    name: str = Field(min_length=1, max_length=180)
    description: str = Field(default="", max_length=4000)
    parent_id: uuid.UUID
    enabled: bool = True
    prompt_content: str = Field(default="", max_length=50000)
    prompt_format: str = Field(default="markdown", pattern=r"^(text|markdown)$")


class AgentUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=180)
    description: str = Field(default="", max_length=4000)
    enabled: bool = True
    prompt_content: str | None = Field(default=None, max_length=50000)
    prompt_format: str = Field(default="markdown", pattern=r"^(text|markdown)$")
