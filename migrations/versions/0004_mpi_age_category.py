"""MPI (column L), age category (column G) and technical condition (columns D, E) from the unit sheets

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-15
"""
import sqlalchemy as sa
from alembic import op

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('unit_assets', sa.Column('sheet_mpi', sa.Float(), nullable=True))
    op.add_column('unit_assets', sa.Column('age_category', sa.String(length=16), server_default='', nullable=False))
    op.add_column('unit_assets', sa.Column('condition_text', sa.Text(), server_default='', nullable=False))
    op.add_column('unit_assets', sa.Column('condition_category', sa.String(length=16), server_default='', nullable=False))


def downgrade():
    op.drop_column('unit_assets', 'condition_category')
    op.drop_column('unit_assets', 'condition_text')
    op.drop_column('unit_assets', 'age_category')
    op.drop_column('unit_assets', 'sheet_mpi')
