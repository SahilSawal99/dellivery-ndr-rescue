"""locks, claims and rate limits that several servers share"""
import sqlalchemy as sa
from alembic import op

revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


def upgrade() -> None:
    claims = op.create_table('claims',
    sa.Column('name', sa.String(length=220), nullable=False),
    sa.Column('conversation_id', sa.String(length=32), nullable=False),
    sa.Column('at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('name')
    )
    op.create_table('leases',
    sa.Column('name', sa.String(length=120), nullable=False),
    sa.Column('token', sa.String(length=32), nullable=False),
    sa.Column('until', sa.Float(), nullable=False),
    sa.PrimaryKeyConstraint('name')
    )
    op.create_table('rate_limits',
    sa.Column('name', sa.String(length=64), nullable=False),
    sa.Column('calls', sa.JSON(), nullable=False),
    sa.Column('paused_until', sa.Float(), nullable=False),
    sa.Column('at', sa.Float(), nullable=False),
    sa.PrimaryKeyConstraint('name')
    )
    # Every NDR that already has a conversation is taken, or all those customers would be written to again.
    rows = op.get_bind().execute(sa.text(
        "SELECT c.id, c.ndr_id, c.source, c.created_at, k.fingerprint FROM conversations c LEFT JOIN credentials k ON k.id = c.credential_id "
        "ORDER BY c.created_at").columns(created_at=sa.DateTime(timezone=True))).all()
    taken = {}
    for row in rows:
        if owner := "pilot" if row.source == "pilot" else row.fingerprint:
            taken[f"ndr:{owner}:{row.ndr_id}"] = {"conversation_id": row.id, "at": row.created_at}
    if taken:
        op.bulk_insert(claims, [{"name": name, **claim} for name, claim in taken.items()])


def downgrade() -> None:
    op.drop_table('rate_limits')
    op.drop_table('leases')
    op.drop_table('claims')
