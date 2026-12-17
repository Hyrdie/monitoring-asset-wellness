"""confirmed age category chosen by the user

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-16
"""
import sqlalchemy as sa
from alembic import op

revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('age_confirmations', sa.Column('confirmed_category', sa.String(length=16), server_default='', nullable=False))
    # Earlier confirmations said "still matches": the confirmed category is the recorded one.
    op.execute("UPDATE age_confirmations SET confirmed_category = category WHERE decision = 'sesuai'")


def downgrade():
    op.drop_column('age_confirmations', 'confirmed_category')
