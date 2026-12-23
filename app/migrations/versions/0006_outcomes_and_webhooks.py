"""what became of each parcel, tries of each write, and news from the TMS"""
import sqlalchemy as sa
from alembic import op

revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('webhook_events',
    sa.Column('id', sa.String(length=64), nullable=False),
    sa.Column('kind', sa.String(length=40), nullable=False),
    sa.Column('awb', sa.String(length=64), nullable=False),
    sa.Column('status', sa.String(length=12), nullable=False),
    sa.Column('attempts', sa.Integer(), nullable=False),
    sa.Column('problem', sa.String(length=60), nullable=False),
    sa.Column('received_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('done_at', sa.DateTime(timezone=True), nullable=True),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_webhook_events_status'), 'webhook_events', ['status'])
    op.add_column('conversations', sa.Column('outcome', sa.String(length=20), server_default='', nullable=False))
    op.add_column('conversations', sa.Column('outcome_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('conversations', sa.Column('outcome_checked_at', sa.DateTime(timezone=True), nullable=True))
    op.create_index(op.f('ix_conversations_outcome'), 'conversations', ['outcome'])
    op.add_column('tms_writes', sa.Column('attempts', sa.Integer(), server_default='0', nullable=False))
    op.add_column('tms_writes', sa.Column('problem', sa.String(length=60), server_default='', nullable=False))
    # What we know about the parcels we already have: the TMS accepted a booking, or a return, which comes last.
    for action, outcome in (('reattempt', 'booked'), ('rto', 'returned')):
        op.execute(f"UPDATE conversations SET outcome = '{outcome}', outcome_at = resolved_at WHERE id IN "
                   f"(SELECT conversation_id FROM tms_writes WHERE action = '{action}' AND status = 'ok')")


def downgrade() -> None:
    op.drop_column('tms_writes', 'problem')
    op.drop_column('tms_writes', 'attempts')
    op.drop_index(op.f('ix_conversations_outcome'), table_name='conversations')
    for name in ('outcome_checked_at', 'outcome_at', 'outcome'):
        op.drop_column('conversations', name)
    op.drop_index(op.f('ix_webhook_events_status'), table_name='webhook_events')
    op.drop_table('webhook_events')
