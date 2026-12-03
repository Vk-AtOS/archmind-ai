"""option revisions: parent link, the edit that made it, who made it (ARCH-200)

Revision ID: a7c9e1f5b468
Revises: f6b8d0e4a357
Create Date: 2026-12-03 15:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a7c9e1f5b468'
down_revision: Union[str, Sequence[str], None] = 'f6b8d0e4a357'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('design_options', sa.Column('parent_option_id', sa.Uuid(), nullable=True))
    op.add_column('design_options', sa.Column('edit', sa.JSON(), nullable=True))
    op.add_column('design_options', sa.Column('created_by', sa.Uuid(), nullable=True))
    op.create_index(op.f('ix_design_options_parent_option_id'), 'design_options', ['parent_option_id'], unique=False)
    op.create_foreign_key('fk_design_options_parent_option_id', 'design_options', 'design_options', ['parent_option_id'], ['id'])
    op.create_foreign_key('fk_design_options_created_by', 'design_options', 'users', ['created_by'], ['id'])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint('fk_design_options_created_by', 'design_options', type_='foreignkey')
    op.drop_constraint('fk_design_options_parent_option_id', 'design_options', type_='foreignkey')
    op.drop_index(op.f('ix_design_options_parent_option_id'), table_name='design_options')
    op.drop_column('design_options', 'created_by')
    op.drop_column('design_options', 'edit')
    op.drop_column('design_options', 'parent_option_id')
