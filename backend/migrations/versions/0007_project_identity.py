from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
revision = '0007_project_identity'
down_revision = '0006_ui_technology'
branch_labels = None
depends_on = None
def upgrade():
    if 'identity' not in {c['name'] for c in sa.inspect(op.get_bind()).get_columns('projects')}:
        op.add_column('projects', sa.Column('identity', JSONB(), nullable=False, server_default='{}'))
def downgrade():
    op.drop_column('projects','identity')
