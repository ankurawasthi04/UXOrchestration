"""Persist per-stage model routing for the configured provider."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0009_llm_model_routes"
down_revision = "0008_execution_controls"
branch_labels = None
depends_on = None


def upgrade():
    if "model_routes" not in {c["name"] for c in sa.inspect(op.get_bind()).get_columns("llm_configurations")}:
        op.add_column("llm_configurations", sa.Column("model_routes", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")))


def downgrade():
    op.drop_column("llm_configurations", "model_routes")
