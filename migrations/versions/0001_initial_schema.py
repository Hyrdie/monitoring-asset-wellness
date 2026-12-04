"""initial schema

Revision ID: 0001
Revises:
Create Date: 2026-12-04 11:34:25.613339
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0001'
down_revision = None
branch_labels = None
depends_on = None

TABLES = ["users", "audit_logs", "uploads", "snapshots", "data_issues", "forced_outages", "maximo_assets",
          "service_requests", "unit_assets"]


def upgrade():
    op.create_table('users',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('username', sa.String(length=64), nullable=False),
    sa.Column('full_name', sa.String(length=120), nullable=False),
    sa.Column('password_hash', sa.String(length=255), nullable=False),
    sa.Column('role', sa.Enum('admin', 'uploader', 'viewer', name='user_role'), nullable=False),
    sa.Column('is_active', sa.Boolean(), server_default='true', nullable=False),
    sa.Column('token_version', sa.Integer(), server_default='0', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('last_login_at', sa.DateTime(timezone=True), nullable=True),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('username')
    )
    op.create_table('audit_logs',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=True),
    sa.Column('username', sa.String(length=64), nullable=False),
    sa.Column('action', sa.String(length=64), nullable=False),
    sa.Column('target_type', sa.String(length=64), nullable=True),
    sa.Column('target_id', sa.String(length=128), nullable=True),
    sa.Column('details', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('ip_address', postgresql.INET(), nullable=True),
    sa.Column('user_agent', sa.Text(), nullable=True),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_audit_logs_action'), 'audit_logs', ['action'], unique=False)
    op.create_index(op.f('ix_audit_logs_created_at'), 'audit_logs', ['created_at'], unique=False)
    op.create_index(op.f('ix_audit_logs_user_id'), 'audit_logs', ['user_id'], unique=False)
    op.create_table('uploads',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=True),
    sa.Column('filename', sa.String(length=255), nullable=False),
    sa.Column('content_type', sa.String(length=255), nullable=False),
    sa.Column('size_bytes', sa.Integer(), nullable=False),
    sa.Column('sha256', sa.String(length=64), nullable=False),
    sa.Column('storage_path', sa.String(length=512), nullable=True),
    sa.Column('snapshot_date', sa.Date(), nullable=False),
    sa.Column('status', sa.Enum('processing', 'succeeded', 'failed', name='upload_status'), nullable=False),
    sa.Column('error', sa.Text(), nullable=True),
    sa.Column('summary', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_uploads_created_at'), 'uploads', ['created_at'], unique=False)
    op.create_index(op.f('ix_uploads_user_id'), 'uploads', ['user_id'], unique=False)
    op.create_table('snapshots',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('snapshot_date', sa.Date(), nullable=False),
    sa.Column('upload_id', sa.Integer(), nullable=True),
    sa.Column('acr_cutoff', sa.Float(), nullable=True),
    sa.Column('acr_size', sa.Integer(), nullable=False),
    sa.Column('top_count', sa.Integer(), nullable=False),
    sa.Column('observed_months', sa.ARRAY(sa.Text()), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['upload_id'], ['uploads.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('snapshot_date')
    )
    op.create_table('data_issues',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('snapshot_id', sa.Integer(), nullable=False),
    sa.Column('position', sa.Integer(), nullable=False),
    sa.Column('kind', sa.String(length=128), nullable=False),
    sa.Column('kks', sa.String(length=64), nullable=False),
    sa.Column('plant', sa.String(length=64), nullable=False),
    sa.Column('unit', sa.String(length=64), nullable=False),
    sa.Column('note', sa.Text(), nullable=False),
    sa.Column('systems', sa.ARRAY(sa.Text()), nullable=False),
    sa.ForeignKeyConstraint(['snapshot_id'], ['snapshots.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_data_issues_snapshot_id'), 'data_issues', ['snapshot_id'], unique=False)
    op.create_table('forced_outages',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('snapshot_id', sa.Integer(), nullable=False),
    sa.Column('position', sa.Integer(), nullable=False),
    sa.Column('kks', sa.String(length=64), nullable=False),
    sa.Column('plant', sa.String(length=64), nullable=False),
    sa.Column('unit', sa.String(length=64), nullable=False),
    sa.Column('system', sa.Text(), nullable=False),
    sa.Column('description', sa.Text(), nullable=False),
    sa.Column('started_at', sa.DateTime(), nullable=True),
    sa.Column('ended_at', sa.DateTime(), nullable=True),
    sa.Column('mwh_losses', sa.Float(), nullable=True),
    sa.Column('action_plan', sa.Text(), nullable=False),
    sa.ForeignKeyConstraint(['snapshot_id'], ['snapshots.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_forced_outages_snapshot_id'), 'forced_outages', ['snapshot_id'], unique=False)
    op.create_table('maximo_assets',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('snapshot_id', sa.Integer(), nullable=False),
    sa.Column('position', sa.Integer(), nullable=False),
    sa.Column('kks', sa.String(length=64), nullable=False),
    sa.Column('plant', sa.String(length=64), nullable=False),
    sa.Column('unit', sa.String(length=64), nullable=False),
    sa.Column('description', sa.Text(), nullable=False),
    sa.Column('wellness', sa.String(length=32), nullable=False),
    sa.Column('operation', sa.String(length=64), nullable=False),
    sa.Column('last_acr', sa.Float(), nullable=True),
    sa.Column('last_mpi', sa.Float(), nullable=True),
    sa.Column('judgement_at', sa.DateTime(), nullable=True),
    sa.Column('install_at', sa.DateTime(), nullable=True),
    sa.Column('install_raw', sa.Text(), nullable=False),
    sa.Column('program', sa.Text(), nullable=False),
    sa.Column('last_wo', sa.String(length=64), nullable=False),
    sa.Column('judgement_wo', sa.String(length=64), nullable=False),
    sa.Column('judgement_wo_status', sa.String(length=64), nullable=False),
    sa.Column('parent', sa.String(length=64), nullable=False),
    sa.Column('systems', sa.ARRAY(sa.Text()), nullable=False),
    sa.ForeignKeyConstraint(['snapshot_id'], ['snapshots.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('snapshot_id', 'kks')
    )
    op.create_index(op.f('ix_maximo_assets_snapshot_id'), 'maximo_assets', ['snapshot_id'], unique=False)
    op.create_table('service_requests',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('snapshot_id', sa.Integer(), nullable=False),
    sa.Column('position', sa.Integer(), nullable=False),
    sa.Column('sr_number', sa.String(length=128), nullable=False),
    sa.Column('kks', sa.String(length=64), nullable=False),
    sa.Column('plant', sa.String(length=64), nullable=False),
    sa.Column('unit', sa.String(length=64), nullable=False),
    sa.Column('description', sa.Text(), nullable=False),
    sa.Column('status', sa.String(length=32), nullable=False),
    sa.Column('work_order', sa.String(length=64), nullable=False),
    sa.Column('work_order_status', sa.String(length=32), nullable=False),
    sa.Column('sr_type', sa.String(length=32), nullable=False),
    sa.Column('reported_at', sa.DateTime(), nullable=True),
    sa.Column('systems', sa.ARRAY(sa.Text()), nullable=False),
    sa.ForeignKeyConstraint(['snapshot_id'], ['snapshots.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_service_requests_snapshot_id'), 'service_requests', ['snapshot_id'], unique=False)
    op.create_table('unit_assets',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('snapshot_id', sa.Integer(), nullable=False),
    sa.Column('position', sa.Integer(), nullable=False),
    sa.Column('kks', sa.String(length=64), nullable=False),
    sa.Column('plant', sa.String(length=64), nullable=False),
    sa.Column('unit', sa.String(length=64), nullable=False),
    sa.Column('description', sa.Text(), nullable=False),
    sa.Column('sheet_wellness', sa.String(length=32), nullable=False),
    sa.Column('last_wellness', sa.String(length=32), nullable=False),
    sa.Column('sheet_acr', sa.Float(), nullable=True),
    sa.Column('sheet_age', sa.String(length=64), nullable=False),
    sa.Column('follow_up_points', sa.ARRAY(sa.Text()), nullable=False),
    sa.Column('has_fo_history', sa.Boolean(), nullable=False),
    sa.Column('top_acr', sa.Boolean(), nullable=False),
    sa.Column('systems', sa.ARRAY(sa.Text()), nullable=False),
    sa.ForeignKeyConstraint(['snapshot_id'], ['snapshots.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_unit_assets_kks'), 'unit_assets', ['kks'], unique=False)
    op.create_index(op.f('ix_unit_assets_snapshot_id'), 'unit_assets', ['snapshot_id'], unique=False)
    # Supabase exposes the public schema through its Data API. With RLS on and no policies, the anon and
    # authenticated roles get nothing; the app's owner connection is unaffected.
    for table in TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")


def downgrade():
    op.drop_index(op.f('ix_unit_assets_snapshot_id'), table_name='unit_assets')
    op.drop_index(op.f('ix_unit_assets_kks'), table_name='unit_assets')
    op.drop_table('unit_assets')
    op.drop_index(op.f('ix_service_requests_snapshot_id'), table_name='service_requests')
    op.drop_table('service_requests')
    op.drop_index(op.f('ix_maximo_assets_snapshot_id'), table_name='maximo_assets')
    op.drop_table('maximo_assets')
    op.drop_index(op.f('ix_forced_outages_snapshot_id'), table_name='forced_outages')
    op.drop_table('forced_outages')
    op.drop_index(op.f('ix_data_issues_snapshot_id'), table_name='data_issues')
    op.drop_table('data_issues')
    op.drop_table('snapshots')
    op.drop_index(op.f('ix_uploads_user_id'), table_name='uploads')
    op.drop_index(op.f('ix_uploads_created_at'), table_name='uploads')
    op.drop_table('uploads')
    op.drop_index(op.f('ix_audit_logs_user_id'), table_name='audit_logs')
    op.drop_index(op.f('ix_audit_logs_created_at'), table_name='audit_logs')
    op.drop_index(op.f('ix_audit_logs_action'), table_name='audit_logs')
    op.drop_table('audit_logs')
    op.drop_table('users')
    sa.Enum(name='upload_status').drop(op.get_bind())
    sa.Enum(name='user_role').drop(op.get_bind())
