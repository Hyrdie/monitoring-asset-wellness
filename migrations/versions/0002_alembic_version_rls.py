"""enable RLS on alembic_version

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-04
"""
from alembic import op

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade():
    # Alembic creates this table itself, so 0001 did not cover it.
    op.execute("ALTER TABLE alembic_version ENABLE ROW LEVEL SECURITY")


def downgrade():
    op.execute("ALTER TABLE alembic_version DISABLE ROW LEVEL SECURITY")
