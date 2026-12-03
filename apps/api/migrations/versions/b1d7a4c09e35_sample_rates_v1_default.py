"""new projects start on sample-inr-v1 (ARCH-174); existing projects keep their rate table

Revision ID: b1d7a4c09e35
Revises: fd707b26e9ef
Create Date: 2026-12-01 16:00:00

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'b1d7a4c09e35'
down_revision: Union[str, Sequence[str], None] = 'fd707b26e9ef'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Only the default changes: no existing row is touched."""
    op.alter_column('projects', 'rate_table', server_default='sample-inr-v1')


def downgrade() -> None:
    """Code from before this change cannot load sample-inr-v1, so move those projects back first."""
    op.execute("UPDATE projects SET rate_table = 'sample-inr-v0' WHERE rate_table = 'sample-inr-v1'")
    op.alter_column('projects', 'rate_table', server_default='sample-inr-v0')
