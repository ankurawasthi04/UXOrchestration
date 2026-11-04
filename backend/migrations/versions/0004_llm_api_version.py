"""Persist LLM provider API version."""
from alembic import op
import sqlalchemy as sa

revision = "0004_llm_api_version"
down_revision = "0003_agent_configuration"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("llm_configurations", sa.Column("api_version", sa.String(40), nullable=False, server_default="2024-10-21"))


def downgrade():
    op.drop_column("llm_configurations", "api_version")