"""age category confirmations

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-15
"""
import sqlalchemy as sa
from alembic import op

revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('age_confirmations',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('kks', sa.String(length=64), nullable=False),
    sa.Column('category', sa.String(length=16), nullable=False),
    sa.Column('decision', sa.String(length=16), nullable=False),
    sa.Column('note', sa.Text(), server_default='', nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=True),
    sa.Column('username', sa.String(length=64), nullable=False),
    sa.Column('full_name', sa.String(length=120), server_default='', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_age_confirmations_kks'), 'age_confirmations', ['kks'], unique=False)
    op.create_index(op.f('ix_age_confirmations_created_at'), 'age_confirmations', ['created_at'], unique=False)
    op.execute("ALTER TABLE age_confirmations ENABLE ROW LEVEL SECURITY")


def downgrade():
    op.drop_index(op.f('ix_age_confirmations_created_at'), table_name='age_confirmations')
    op.drop_index(op.f('ix_age_confirmations_kks'), table_name='age_confirmations')
    op.drop_table('age_confirmations')
