"""Drop the unused Postgres search cache (Valkey is the only search cache).

Revision ID: 20261211_000000
Revises: 20261205_000000
Create Date: 2026-12-11 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import ENUM, JSONB

# revision identifiers, used by Alembic.
revision = '20261211_000000'
down_revision = '20261205_000000'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_table('search_cache')
    op.execute("DROP TYPE IF EXISTS search_source")


def downgrade() -> None:
    search_source = ENUM('playmatch', 'hasheous', name='search_source', create_type=False)
    search_source.create(op.get_bind(), checkfirst=True)
    op.create_table(
        'search_cache',
        sa.Column('key', sa.String(255), primary_key=True),
        sa.Column('source', search_source, nullable=False),
        sa.Column('query', sa.Text, nullable=False),
        sa.Column('results', JSONB, nullable=False, default=list),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False, index=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index('ix_search_cache_source_expires', 'search_cache', ['source', 'expires_at'])
