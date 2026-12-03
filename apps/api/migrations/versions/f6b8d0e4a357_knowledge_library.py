"""knowledge library: sources and passages with full-text search

Revision ID: f6b8d0e4a357
Revises: e5a7c9d3f246
Create Date: 2026-12-03 15:00:00.000000

Public reference corpus shared by all organisations (no org_id). Passages carry a tsvector built by
the loader with the `english` configuration (see archmind/knowledge/ingest.py) and a GIN index.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'f6b8d0e4a357'
down_revision: Union[str, Sequence[str], None] = 'e5a7c9d3f246'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'knowledge_sources',
        sa.Column('id', sa.String(length=120), nullable=False),
        sa.Column('title', sa.String(length=300), nullable=False),
        sa.Column('jurisdiction', sa.String(length=16), nullable=False),
        sa.Column('kind', sa.String(length=16), nullable=False),
        sa.Column('publisher', sa.String(length=300), nullable=False),
        sa.Column('source_title', sa.String(length=500), nullable=False),
        sa.Column('source_url', sa.String(length=2000), nullable=False),
        sa.Column('source_date', sa.String(length=16), nullable=False),
        sa.Column('retrieved', sa.Date(), nullable=False),
        sa.Column('licence', sa.String(length=500), nullable=False),
        sa.Column('status', sa.String(length=32), nullable=False),
        sa.Column('source_opened', sa.Boolean(), nullable=False),
        sa.Column('topics', sa.JSON(), nullable=False),
        sa.Column('content_hash', sa.String(length=64), nullable=False),
        sa.Column('ingested_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_knowledge_sources_jurisdiction'), 'knowledge_sources', ['jurisdiction'])
    op.create_index(op.f('ix_knowledge_sources_kind'), 'knowledge_sources', ['kind'])
    op.create_table(
        'knowledge_passages',
        sa.Column('id', sa.String(length=140), nullable=False),
        sa.Column('source_id', sa.String(length=120), nullable=False),
        sa.Column('ordinal', sa.Integer(), nullable=False),
        sa.Column('heading', sa.String(length=200), nullable=False),
        sa.Column('body', sa.Text(), nullable=False),
        sa.Column('tsv', postgresql.TSVECTOR(), nullable=False),
        sa.ForeignKeyConstraint(['source_id'], ['knowledge_sources.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_knowledge_passages_source_id'), 'knowledge_passages', ['source_id'])
    op.create_index('ix_knowledge_passages_tsv', 'knowledge_passages', ['tsv'], postgresql_using='gin')


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('ix_knowledge_passages_tsv', table_name='knowledge_passages', postgresql_using='gin')
    op.drop_index(op.f('ix_knowledge_passages_source_id'), table_name='knowledge_passages')
    op.drop_table('knowledge_passages')
    op.drop_index(op.f('ix_knowledge_sources_kind'), table_name='knowledge_sources')
    op.drop_index(op.f('ix_knowledge_sources_jurisdiction'), table_name='knowledge_sources')
    op.drop_table('knowledge_sources')
