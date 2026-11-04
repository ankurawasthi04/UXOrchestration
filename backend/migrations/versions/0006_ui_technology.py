"""Snapshot UI technology on projects and runs; preserve legacy HTML output."""
from alembic import op
import sqlalchemy as sa

revision = "0006_ui_technology"
down_revision = "0005_asset_categories"
branch_labels = None
depends_on = None

def upgrade():
    for table in ("projects", "runs"):
        if "ui_technology" not in {c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)}:
            op.add_column(table, sa.Column("ui_technology", sa.String(10), nullable=False, server_default="HTML"))

def downgrade():
    for table in ("runs", "projects"):
        op.drop_column(table, "ui_technology")
