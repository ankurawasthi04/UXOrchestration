"""Bind projects to the immutable uploaded SRS extraction."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

revision = "0010_project_source_extraction"
down_revision = "0009_llm_model_routes"
branch_labels = None
depends_on = None


def upgrade():
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("projects")}
    if "source_extraction_id" not in columns:
        op.add_column("projects", sa.Column("source_extraction_id", UUID(as_uuid=True), nullable=True))


def downgrade():
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("projects")}
    if "source_extraction_id" in columns:
        op.drop_column("projects", "source_extraction_id")
