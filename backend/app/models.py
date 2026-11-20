import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from pgvector.sqlalchemy import Vector

from app.database import Base


def utcnow():
    return datetime.now(timezone.utc)


class UIMode(str, enum.Enum):
    STANDARD = "STANDARD"
    DBIM = "DBIM"


class RunStatus(str, enum.Enum):
    QUEUED = "QUEUED"
    ANALYZING_REQUIREMENTS = "ANALYZING_REQUIREMENTS"
    RETRIEVING_KNOWLEDGE = "RETRIEVING_KNOWLEDGE"
    PLANNING = "PLANNING"
    GENERATING = "GENERATING"
    BUILDING = "BUILDING"
    RENDERING = "RENDERING"
    REVIEWING = "REVIEWING"
    CORRECTING = "CORRECTING"
    WAITING_FOR_APPROVAL = "WAITING_FOR_APPROVAL"
    PACKAGING = "PACKAGING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    FAILED_REVIEW = "FAILED_REVIEW"


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class Project(TimestampMixin, Base):
    __tablename__ = "projects"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    identity: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    requirements: Mapped[str] = mapped_column(Text, default="", nullable=False)
    source_extraction_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    ui_mode: Mapped[UIMode] = mapped_column(Enum(UIMode, name="ui_mode"), nullable=False)
    ui_technology: Mapped[str] = mapped_column(String(10), default="HTML", nullable=False)
    codebase_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    project_framework: Mapped[str] = mapped_column(String(120), default="AUTO", nullable=False)
    codebase_profile: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    dbim_rule_set_version: Mapped[str | None] = mapped_column(String(120))
    knowledge_base_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("knowledge_bases.id"))
    portal_url: Mapped[str | None] = mapped_column(String(1200))
    portal_username: Mapped[str | None] = mapped_column(String(500))
    portal_password_encrypted: Mapped[str | None] = mapped_column(Text)
    portal_profile: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    portal_inspected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[str] = mapped_column(String(180), default="local-user", nullable=False)
    tenant_id: Mapped[str] = mapped_column(String(180), default='local-user',nullable=False,index=True)
    runs: Mapped[list["Run"]] = relationship(back_populates="project")

    @property
    def portal_password_configured(self) -> bool:
        return bool(self.portal_password_encrypted)

    @property
    def portal_profile_status(self) -> str:
        return str((self.portal_profile or {}).get("status", "NOT_INSPECTED"))

    @property
    def codebase_profile_status(self) -> str:
        return str((self.codebase_profile or {}).get("status", "NOT_UPLOADED"))

    @property
    def codebase_file_count(self) -> int:
        return int((self.codebase_profile or {}).get("file_count", 0))

    @property
    def codebase_template_count(self) -> int:
        return int((self.codebase_profile or {}).get("page_template_count", 0))

    @property
    def codebase_page_example_count(self) -> int:
        return int((self.codebase_profile or {}).get("page_example_count", 0))

    @property
    def codebase_form_example_count(self) -> int:
        return int((self.codebase_profile or {}).get("form_example_count", 0))

    @property
    def detected_framework(self) -> str | None:
        return (self.codebase_profile or {}).get("framework_name")


class Run(TimestampMixin, Base):
    __tablename__ = "runs"
    __table_args__ = (Index("ix_runs_project_created", "project_id", "created_at"),)
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    ui_technology: Mapped[str] = mapped_column(String(10), default="HTML", nullable=False)
    ui_mode: Mapped[UIMode] = mapped_column(Enum(UIMode, name="ui_mode", create_type=False), nullable=False)
    status: Mapped[RunStatus] = mapped_column(Enum(RunStatus, name="run_status"), default=RunStatus.QUEUED, nullable=False)
    state: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    errors: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    correction_attempt: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_correction_attempts: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    run_id: Mapped[str] = mapped_column(String(36), unique=True, nullable=False)
    project: Mapped[Project] = relationship(back_populates="runs")
    events: Mapped[list["RunEvent"]] = relationship(back_populates="run", cascade="all, delete-orphan")


class RunControl(Base):
    __tablename__='run_controls'
    run_id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),ForeignKey('runs.id',ondelete='CASCADE'),primary_key=True)
    lease_token: Mapped[str]=mapped_column(String(64),default='',nullable=False)
    lease_expires_at: Mapped[datetime | None]=mapped_column(DateTime(timezone=True),nullable=True)
    cancel_requested: Mapped[bool]=mapped_column(Boolean,default=False,nullable=False)
    ledger: Mapped[dict]=mapped_column(JSONB,default=dict,nullable=False)


class RunEvent(Base):
    __tablename__ = "run_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("runs.id", ondelete="CASCADE"), nullable=False)
    step_id: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(60), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    details: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    run: Mapped[Run] = relationship(back_populates="events")


class RuleSet(TimestampMixin, Base):
    __tablename__ = "rule_sets"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(180), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    versions: Mapped[list["RuleVersion"]] = relationship(back_populates="rule_set", cascade="all, delete-orphan")


class RuleVersion(Base):
    __tablename__ = "rule_versions"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    rule_set_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("rule_sets.id", ondelete="CASCADE"), nullable=False)
    version: Mapped[str] = mapped_column(String(120), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    rules: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    rule_set: Mapped[RuleSet] = relationship(back_populates="versions")
    __table_args__ = (Index("ix_rule_version_lookup", "rule_set_id", "version", "enabled", unique=True),)


class KnowledgeBase(TimestampMixin, Base):
    __tablename__ = "knowledge_bases"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(180), unique=True, nullable=False)
    scope: Mapped[str] = mapped_column(String(60), default="DBIM", nullable=False)
    documents: Mapped[list["KnowledgeDocument"]] = relationship(back_populates="knowledge_base")


class KnowledgeDocument(TimestampMixin, Base):
    __tablename__ = "knowledge_documents"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    knowledge_base_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=False)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    document_type: Mapped[str] = mapped_column(String(80), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[dict] = mapped_column("metadata", JSONB, default=dict, nullable=False)
    knowledge_base: Mapped[KnowledgeBase] = relationship(back_populates="documents")


class KnowledgeChunk(Base):
    __tablename__ = "knowledge_chunks"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("knowledge_documents.id", ondelete="CASCADE"), nullable=False)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[dict] = mapped_column("metadata", JSONB, default=dict, nullable=False)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(1536))


class Asset(Base):
    __tablename__ = "assets"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    object_key: Mapped[str] = mapped_column(String(500), nullable=False)
    content_type: Mapped[str] = mapped_column(String(160), nullable=False)
    category: Mapped[str] = mapped_column(String(40), default="other", nullable=False)
    checksum: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AuditEvent(Base):
    __tablename__ = "audit_events"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    actor_id: Mapped[str] = mapped_column(String(180), nullable=False)
    action: Mapped[str] = mapped_column(String(120), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(120), nullable=False)
    resource_id: Mapped[str] = mapped_column(String(120), nullable=False)
    details: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class LLMConfiguration(TimestampMixin, Base):
    __tablename__ = "llm_configurations"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(80), unique=True, default="default", nullable=False)
    provider: Mapped[str] = mapped_column(String(80), default="openai-compatible", nullable=False)
    api_base_url: Mapped[str] = mapped_column(String(500), default="https://api.openai.com/v1", nullable=False)
    model: Mapped[str] = mapped_column(String(180), default="", nullable=False)
    model_routes: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    api_version: Mapped[str] = mapped_column(String(40), default="2024-10-21", nullable=False)
    api_key_encrypted: Mapped[str | None] = mapped_column(Text)


class Agent(TimestampMixin, Base):
    __tablename__ = "agents"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    key: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("agents.id", ondelete="RESTRICT"))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_master: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    parent: Mapped["Agent | None"] = relationship(remote_side="Agent.id", back_populates="children")
    children: Mapped[list["Agent"]] = relationship(back_populates="parent", cascade="save-update, merge")
    prompt_versions: Mapped[list["AgentPromptVersion"]] = relationship(back_populates="agent", cascade="all, delete-orphan", order_by="AgentPromptVersion.created_at")


class AgentPromptVersion(Base):
    __tablename__ = "agent_prompt_versions"
    __table_args__ = (Index("ix_agent_prompt_version", "agent_id", "version", unique=True),)
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    agent_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    format: Mapped[str] = mapped_column(String(20), default="text", nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_by: Mapped[str] = mapped_column(String(180), default="local-user", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    agent: Mapped[Agent] = relationship(back_populates="prompt_versions")


class Approval(Base):
    __tablename__ = "approvals"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    run_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("runs.id", ondelete="CASCADE"), nullable=False)
    review_status: Mapped[str] = mapped_column(String(60), nullable=False)
    approved_by: Mapped[str] = mapped_column(String(180), nullable=False)
    comments: Mapped[str] = mapped_column(Text, default="", nullable=False)
    exceptions: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    approved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class GeneratedFile(Base):
    __tablename__ = "generated_files"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    run_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("runs.id", ondelete="CASCADE"), nullable=False)
    path: Mapped[str] = mapped_column(String(500), nullable=False)
    checksum: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
