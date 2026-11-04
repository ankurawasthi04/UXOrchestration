"""Persist the selected role for each uploaded design asset."""
from alembic import op
import sqlalchemy as sa

revision = "0005_asset_categories"
down_revision = "0004_llm_api_version"
branch_labels = None
depends_on = None


def upgrade():
    # The initial revision creates tables from current model metadata, so a
    # fresh database already includes this column. Older databases still need it.
    columns = sa.inspect(op.get_bind()).get_columns("assets")
    if not any(column["name"] == "category" for column in columns):
        op.add_column("assets", sa.Column("category", sa.String(40), nullable=False, server_default="other"))


def downgrade():
    op.drop_column("assets", "category")
