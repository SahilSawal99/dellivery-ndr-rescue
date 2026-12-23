"""TMS keys are encrypted, each stored once"""
import sqlalchemy as sa
from alembic import op

from app.config import settings
from app.vault import Vault

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None

credentials = sa.table('credentials', *(sa.column(name) for name in ('id', 'fingerprint', 'master', 'data_key', 'secret')),
                       sa.column('created_at', sa.DateTime(timezone=True)))
conversations = sa.table('conversations', sa.column('tms_api_key'), sa.column('credential_id'))


def vault() -> Vault:
    return Vault(None, settings.credential_keys, settings.app_secret)


def upgrade() -> None:
    op.create_table('credentials',
    sa.Column('id', sa.String(length=32), nullable=False),
    sa.Column('fingerprint', sa.String(length=64), nullable=False),
    sa.Column('master', sa.String(length=40), nullable=False),
    sa.Column('data_key', sa.String(length=200), nullable=False),
    sa.Column('secret', sa.String(length=500), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('fingerprint')
    )
    with op.batch_alter_table('conversations') as table:
        table.add_column(sa.Column('credential_id', sa.String(length=32), nullable=True))
        table.create_foreign_key('fk_conversations_credential', 'credentials', ['credential_id'], ['id'])
        table.create_index(op.f('ix_conversations_credential_id'), ['credential_id'])
    db, safe = op.get_bind(), vault()
    for key in db.scalars(sa.select(conversations.c.tms_api_key).where(conversations.c.tms_api_key != '').distinct()).all():
        row = safe.seal(key)
        db.execute(credentials.insert().values(**row))
        db.execute(conversations.update().where(conversations.c.tms_api_key == key).values(credential_id=row['id']))
    with op.batch_alter_table('conversations') as table:
        table.drop_column('tms_api_key')


def downgrade() -> None:
    op.add_column('conversations', sa.Column('tms_api_key', sa.String(length=200), nullable=False, server_default=''))
    db, safe = op.get_bind(), vault()
    for row in db.execute(sa.select(credentials)).mappings().all():
        db.execute(conversations.update().where(conversations.c.credential_id == row['id']).values(tms_api_key=safe.unseal(row)))
    with op.batch_alter_table('conversations') as table:
        table.drop_constraint('fk_conversations_credential', type_='foreignkey')
        table.drop_index(op.f('ix_conversations_credential_id'))
        table.drop_column('credential_id')
    op.drop_table('credentials')
