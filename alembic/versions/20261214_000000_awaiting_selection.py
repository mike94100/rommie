"""Add AWAITING_SELECTION status and candidates column to download_requests.

Revision ID: 20261214_000000
Revises: 20261212_000000
Create Date: 2026-12-14 00:00:00.000000

Downgrade drops the candidates column only; PostgreSQL cannot remove a
value from an enum type, so 'AWAITING_SELECTION' remains in request_status
after downgrade (harmless: older code simply never writes it).
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

# revision identifiers, used by Alembic.
revision = "20261214_000000"
down_revision = "20261212_000000"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TYPE request_status ADD VALUE IF NOT EXISTS 'AWAITING_SELECTION'")
    op.add_column(
        "download_requests",
        sa.Column(
            "candidates",
            JSONB,
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )


def downgrade() -> None:
    op.execute("UPDATE download_requests SET status='PENDING' WHERE status='AWAITING_SELECTION'")
    op.drop_column("download_requests", "candidates")
    # NOTE: cannot remove 'AWAITING_SELECTION' from the request_status enum.
