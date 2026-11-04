"""Initial project, run, knowledge and audit schema."""
from alembic import op

from app.models import Base


def initial_tables():
    return [table for table in Base.metadata.sorted_tables if table.name != "llm_configurations"]

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    Base.metadata.create_all(bind=op.get_bind(), tables=initial_tables())


def downgrade():
    Base.metadata.drop_all(bind=op.get_bind(), tables=initial_tables())
