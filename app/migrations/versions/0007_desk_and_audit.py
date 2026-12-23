"""who has a case and since when, the audit log, and brands that were removed"""
import sqlalchemy as sa
from alembic import op

revision = '0007'
down_revision = '0006'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('audit_log',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('who', sa.String(length=30), nullable=False),
    sa.Column('action', sa.String(length=40), nullable=False),
    sa.Column('target', sa.String(length=100), nullable=False),
    sa.Column('detail', sa.String(length=300), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_audit_log_at'), 'audit_log', ['at'])
    op.add_column('conversations', sa.Column('assigned_to', sa.String(length=30), server_default='', nullable=False))
    op.add_column('conversations', sa.Column('desk_reason', sa.String(length=20), server_default='', nullable=False))
    op.add_column('conversations', sa.Column('desk_since', sa.DateTime(timezone=True), nullable=True))
    op.add_column('conversations', sa.Column('desk_answered_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('brand_settings', sa.Column('active', sa.Boolean(), server_default=sa.true(), nullable=False))
    op.execute("UPDATE conversations SET desk_since = updated_at, desk_reason = 'other' WHERE status = 'needs_desk'")


def downgrade() -> None:
    op.drop_column('brand_settings', 'active')
    for name in ('desk_answered_at', 'desk_since', 'desk_reason', 'assigned_to'):
        op.drop_column('conversations', name)
    op.drop_index(op.f('ix_audit_log_at'), table_name='audit_log')
    op.drop_table('audit_log')
