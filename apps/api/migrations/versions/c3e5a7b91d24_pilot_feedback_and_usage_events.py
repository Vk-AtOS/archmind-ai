"""pilot feedback and usage events

Revision ID: c3e5a7b91d24
Revises: b1d7a4c09e35
Create Date: 2026-12-02 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c3e5a7b91d24'
down_revision: Union[str, Sequence[str], None] = 'b1d7a4c09e35'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('pilot_feedback',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('org_id', sa.Uuid(), nullable=False),
    sa.Column('project_id', sa.Uuid(), nullable=False),
    sa.Column('option_id', sa.Uuid(), nullable=True),
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('area', sa.String(length=16), nullable=False),
    sa.Column('would_use', sa.String(length=16), nullable=False),
    sa.Column('estimate_close', sa.String(length=16), nullable=False),
    sa.Column('comment', sa.String(length=2000), nullable=False),
    sa.Column('app_version', sa.String(length=20), nullable=False),
    sa.Column('at', sa.DateTime(), nullable=False),
    sa.ForeignKeyConstraint(['option_id'], ['design_options.id'], ),
    sa.ForeignKeyConstraint(['org_id'], ['organizations.id'], ),
    sa.ForeignKeyConstraint(['project_id'], ['projects.id'], ),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_pilot_feedback_org_id'), 'pilot_feedback', ['org_id'], unique=False)
    op.create_index(op.f('ix_pilot_feedback_project_id'), 'pilot_feedback', ['project_id'], unique=False)
    op.create_table('usage_events',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('org_id', sa.Uuid(), nullable=False),
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('project_id', sa.Uuid(), nullable=False),
    sa.Column('kind', sa.String(length=24), nullable=False),
    sa.Column('at', sa.DateTime(), nullable=False),
    sa.ForeignKeyConstraint(['org_id'], ['organizations.id'], ),
    sa.ForeignKeyConstraint(['project_id'], ['projects.id'], ),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_usage_events_org_kind', 'usage_events', ['org_id', 'kind'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('ix_usage_events_org_kind', table_name='usage_events')
    op.drop_table('usage_events')
    op.drop_index(op.f('ix_pilot_feedback_project_id'), table_name='pilot_feedback')
    op.drop_index(op.f('ix_pilot_feedback_org_id'), table_name='pilot_feedback')
    op.drop_table('pilot_feedback')
