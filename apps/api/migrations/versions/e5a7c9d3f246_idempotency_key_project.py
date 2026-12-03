"""idempotency keys belong to a project

Revision ID: e5a7c9d3f246
Revises: d4f6b8c2e135
Create Date: 2026-12-03 12:00:00.000000

Rows made before this migration have no project_id. Their stored response says which project they
belong to: a project-create response has the project's id, a brief-create response the brief's id.
Both are looked up and the row is linked. A row that matches neither belongs to a project that was
already deleted (or is unreadable); its response can still hold that project's name, location and
brief, so it is deleted. That only costs a retry of an old request its replay.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e5a7c9d3f246'
down_revision: Union[str, Sequence[str], None] = 'd4f6b8c2e135'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('idempotency_keys', sa.Column('project_id', sa.Uuid(), nullable=True))
    op.create_index(op.f('ix_idempotency_keys_project_id'), 'idempotency_keys', ['project_id'], unique=False)
    op.create_foreign_key(
        'idempotency_keys_project_id_fkey', 'idempotency_keys', 'projects', ['project_id'], ['id']
    )
    op.execute(
        """UPDATE idempotency_keys k SET project_id = p.id FROM projects p
        WHERE p.org_id = k.org_id AND p.id::text = k.response::jsonb ->> 'id'"""
    )
    op.execute(
        """UPDATE idempotency_keys k SET project_id = b.project_id FROM briefs b
        WHERE k.project_id IS NULL AND b.org_id = k.org_id AND b.id::text = k.response::jsonb ->> 'id'"""
    )
    op.execute("DELETE FROM idempotency_keys WHERE project_id IS NULL")


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint('idempotency_keys_project_id_fkey', 'idempotency_keys', type_='foreignkey')
    op.drop_index(op.f('ix_idempotency_keys_project_id'), table_name='idempotency_keys')
    op.drop_column('idempotency_keys', 'project_id')
