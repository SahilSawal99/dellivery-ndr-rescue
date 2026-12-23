"""The desk's notes, priorities and results; who told us each status and when; writes that were given up; the AI's real cost"""
import sqlalchemy as sa
from alembic import op

revision = '0011'
down_revision = '0010'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('notes',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('conversation_id', sa.String(length=32), nullable=False),
    sa.Column('who', sa.String(length=30), nullable=False),
    sa.Column('text', sa.Text(), nullable=False),
    sa.Column('at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['conversation_id'], ['conversations.id']),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_notes_conversation_id'), 'notes', ['conversation_id'], unique=False)
    op.add_column('conversations', sa.Column('priority', sa.String(length=10), server_default='normal', nullable=False))
    op.add_column('conversations', sa.Column('resolution', sa.String(length=20), server_default='', nullable=False))
    op.add_column('conversations', sa.Column('tms_status', sa.String(length=40), server_default='', nullable=False))
    op.add_column('conversations', sa.Column('ai_cost_usd', sa.Float(), server_default='0', nullable=False))
    op.add_column('events', sa.Column('source', sa.String(length=10), server_default='', nullable=False))
    op.add_column('events', sa.Column('said_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('tms_writes', sa.Column('tried_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column('tms_writes', 'tried_at')
    op.drop_column('events', 'said_at')
    op.drop_column('events', 'source')
    op.drop_column('conversations', 'ai_cost_usd')
    op.drop_column('conversations', 'tms_status')
    op.drop_column('conversations', 'resolution')
    op.drop_column('conversations', 'priority')
    op.drop_table('notes')
