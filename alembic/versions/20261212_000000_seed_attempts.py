"""Add seed_attempts table for library-to-Minerva seeding matches.

Revision ID: 20261212_000000
Revises: 20261211_000000
Create Date: 2026-12-12 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import ENUM, JSONB

# revision identifiers, used by Alembic.
revision = '20261212_000000'
down_revision = '20261211_000000'
branch_labels = None
depends_on = None


def upgrade() -> None:
    seed_attempt_state = ENUM(
        'checking', 'matched', 'mismatched', 'linked', 'separated', 'failed', 'aborted',
        name='seed_attempt_state', create_type=False,
    )
    seed_attempt_state.create(op.get_bind(), checkfirst=True)
    op.create_table(
        'seed_attempts',
        sa.Column('id', sa.UUID(), primary_key=True),
        sa.Column('game_id', sa.String(64), nullable=False, index=True),
        sa.Column('state', seed_attempt_state, nullable=False, default='checking'),
        sa.Column('torrent_hash', sa.String(64), nullable=True),
        sa.Column('candidate_path', sa.Text, nullable=True),
        sa.Column('torrent_path', sa.Text, nullable=True),
        sa.Column('library_path', sa.Text, nullable=True),
        sa.Column('expected_hashes', JSONB, nullable=False, default=dict),
        sa.Column('actual_hashes', JSONB, nullable=True),
        sa.Column('recheck_progress', sa.Float, nullable=True),
        sa.Column('error_message', sa.Text, nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index('ix_seed_attempts_game_created', 'seed_attempts', ['game_id', 'created_at'])


def downgrade() -> None:
    op.drop_table('seed_attempts')
    op.execute("DROP TYPE IF EXISTS seed_attempt_state")
