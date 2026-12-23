"""WhatsApp: what waits to be sent, what came in; and when the courier stood at the door"""
import sqlalchemy as sa
from alembic import op

revision = '0009'
down_revision = '0008'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('incoming',
    sa.Column('id', sa.String(length=220), nullable=False),
    sa.Column('phone_hash', sa.String(length=64), nullable=False),
    sa.Column('user_hash', sa.String(length=64), nullable=False),
    sa.Column('reply_to', sa.String(length=200), nullable=False),
    sa.Column('kind', sa.String(length=20), nullable=False),
    sa.Column('text', sa.Text(), nullable=False),
    sa.Column('status', sa.String(length=12), nullable=False),
    sa.Column('attempts', sa.Integer(), nullable=False),
    sa.Column('at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_incoming_phone_hash'), 'incoming', ['phone_hash'], unique=False)
    op.create_index(op.f('ix_incoming_status'), 'incoming', ['status'], unique=False)
    with op.batch_alter_table('conversations') as batch:
        batch.add_column(sa.Column('channel', sa.String(length=10), server_default='web', nullable=False))
        batch.add_column(sa.Column('user_hash', sa.String(length=64), server_default='', nullable=False))
        batch.add_column(sa.Column('window_closed_at', sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column('failed_at', sa.DateTime(timezone=True), nullable=True))
        batch.create_index(batch.f('ix_conversations_user_hash'), ['user_hash'], unique=False)
    with op.batch_alter_table('messages') as batch:
        batch.add_column(sa.Column('delivery', sa.String(length=10), server_default='', nullable=False))
        batch.add_column(sa.Column('wamid', sa.String(length=200), nullable=True))
        batch.add_column(sa.Column('template', sa.JSON(none_as_null=True), nullable=True))
        batch.add_column(sa.Column('sent_at', sa.DateTime(timezone=True), nullable=True))
        batch.create_index(batch.f('ix_messages_delivery'), ['delivery'], unique=False)
        batch.create_index(batch.f('ix_messages_wamid'), ['wamid'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('messages') as batch:
        batch.drop_index(batch.f('ix_messages_wamid'))
        batch.drop_index(batch.f('ix_messages_delivery'))
        for column in ('sent_at', 'template', 'wamid', 'delivery'):
            batch.drop_column(column)
    with op.batch_alter_table('conversations') as batch:
        batch.drop_index(batch.f('ix_conversations_user_hash'))
        for column in ('failed_at', 'window_closed_at', 'user_hash', 'channel'):
            batch.drop_column(column)
    op.drop_table('incoming')
