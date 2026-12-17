"""operating age (column U), spare parts and LIST WO

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-08
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('unit_assets', sa.Column('operating_age', sa.String(length=64), server_default='', nullable=False))
    op.add_column('unit_assets', sa.Column('spare_parts', sa.String(length=64), server_default='', nullable=False))
    op.create_table('work_orders',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('snapshot_id', sa.Integer(), nullable=False),
    sa.Column('position', sa.Integer(), nullable=False),
    sa.Column('wo_number', sa.String(length=128), nullable=False),
    sa.Column('kks', sa.String(length=64), nullable=False),
    sa.Column('plant', sa.String(length=64), nullable=False),
    sa.Column('unit', sa.String(length=64), nullable=False),
    sa.Column('description', sa.Text(), nullable=False),
    sa.Column('work_type', sa.String(length=32), nullable=False),
    sa.Column('status', sa.String(length=32), nullable=False),
    sa.Column('reported_at', sa.DateTime(), nullable=True),
    sa.Column('finished_at', sa.DateTime(), nullable=True),
    sa.Column('sr_number', sa.String(length=128), nullable=False),
    sa.Column('systems', postgresql.ARRAY(sa.Text()), nullable=False),
    sa.ForeignKeyConstraint(['snapshot_id'], ['snapshots.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_work_orders_kks'), 'work_orders', ['kks'], unique=False)
    op.create_index(op.f('ix_work_orders_snapshot_id'), 'work_orders', ['snapshot_id'], unique=False)
    op.execute("ALTER TABLE work_orders ENABLE ROW LEVEL SECURITY")


def downgrade():
    op.drop_index(op.f('ix_work_orders_snapshot_id'), table_name='work_orders')
    op.drop_index(op.f('ix_work_orders_kks'), table_name='work_orders')
    op.drop_table('work_orders')
    op.drop_column('unit_assets', 'spare_parts')
    op.drop_column('unit_assets', 'operating_age')
