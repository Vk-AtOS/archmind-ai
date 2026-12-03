"""assistant messages: the chat sidebar conversation (ARCH-201)

Revision ID: b8d0f2a6c579
Revises: a7c9e1f5b468
Create Date: 2026-12-03 18:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b8d0f2a6c579'
down_revision: Union[str, Sequence[str], None] = 'a7c9e1f5b468'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('assistant_messages',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('org_id', sa.Uuid(), nullable=False),
    sa.Column('option_id', sa.Uuid(), nullable=False),
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('role', sa.String(length=16), nullable=False),
    sa.Column('content', sa.JSON(), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.ForeignKeyConstraint(['option_id'], ['design_options.id'], ),
    sa.ForeignKeyConstraint(['org_id'], ['organizations.id'], ),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_assistant_messages_option_id'), 'assistant_messages', ['option_id'], unique=False)
    op.create_index(op.f('ix_assistant_messages_org_id'), 'assistant_messages', ['org_id'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_assistant_messages_org_id'), table_name='assistant_messages')
    op.drop_index(op.f('ix_assistant_messages_option_id'), table_name='assistant_messages')
    op.drop_table('assistant_messages')
