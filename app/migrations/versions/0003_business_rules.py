"""business rules per brand"""
import sqlalchemy as sa
from alembic import op

revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('brand_settings', sa.Column('answers', sa.JSON(), server_default='[]', nullable=False))
    op.add_column('brand_settings', sa.Column('notes', sa.Text(), server_default='', nullable=False))


def downgrade() -> None:
    op.drop_column('brand_settings', 'notes')
    op.drop_column('brand_settings', 'answers')
