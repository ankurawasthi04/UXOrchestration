"""Add an existing-source extension profile to projects."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0012_project_codebase_extension"
down_revision = "0011_project_portal_extension"
branch_labels = None
depends_on = None


def upgrade():
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("projects")}
    if "codebase_enabled" not in columns:
        op.add_column("projects", sa.Column("codebase_enabled", sa.Boolean(), server_default=sa.false(), nullable=False))
    if "project_framework" not in columns:
        op.add_column("projects", sa.Column("project_framework", sa.String(120), server_default="AUTO", nullable=False))
    if "codebase_profile" not in columns:
        op.add_column("projects", sa.Column("codebase_profile", JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False))


def downgrade():
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("projects")}
    for name in ("codebase_profile", "project_framework", "codebase_enabled"):
        if name in columns:
            op.drop_column("projects", name)
