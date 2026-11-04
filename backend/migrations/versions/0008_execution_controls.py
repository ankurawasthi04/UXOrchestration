"""Durable run leases/budgets and project tenant boundaries."""
from alembic import op
import sqlalchemy as sa
from app.models import RunControl

revision='0008_execution_controls'
down_revision='0007_project_identity'
branch_labels=None
depends_on=None


def upgrade():
    bind=op.get_bind()
    if 'tenant_id' not in {c['name'] for c in sa.inspect(bind).get_columns('projects')}:
        op.add_column('projects',sa.Column('tenant_id',sa.String(180),server_default='local-user',nullable=False))
    if 'ix_projects_tenant_id' not in {i['name'] for i in sa.inspect(bind).get_indexes('projects')}:
        op.create_index('ix_projects_tenant_id','projects',['tenant_id'])
    RunControl.__table__.create(bind,checkfirst=True)


def downgrade():
    op.drop_table('run_controls')
    op.drop_index('ix_projects_tenant_id',table_name='projects')
    op.drop_column('projects','tenant_id')
