"""Persist encrypted portal credentials and inspection profiles per project."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0011_project_portal_extension"
down_revision = "0010_project_source_extraction"
branch_labels = None
depends_on = None


def upgrade():
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("projects")}
    if "portal_url" not in columns:
        op.add_column("projects", sa.Column("portal_url", sa.String(1200), nullable=True))
    if "portal_username" not in columns:
        op.add_column("projects", sa.Column("portal_username", sa.String(500), nullable=True))
    if "portal_password_encrypted" not in columns:
        op.add_column("projects", sa.Column("portal_password_encrypted", sa.Text(), nullable=True))
    if "portal_profile" not in columns:
        op.add_column("projects", sa.Column("portal_profile", JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False))
    if "portal_inspected_at" not in columns:
        op.add_column("projects", sa.Column("portal_inspected_at", sa.DateTime(timezone=True), nullable=True))


def downgrade():
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("projects")}
    for name in ("portal_inspected_at", "portal_profile", "portal_password_encrypted", "portal_username", "portal_url"):
        if name in columns:
            op.drop_column("projects", name)
