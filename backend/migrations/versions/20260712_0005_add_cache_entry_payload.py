"""Add cache_entries.payload (ADR-0014, ADR-0020 WP-2).

Revision ID: 20260712_0005
Revises: 20260708_0004
Create Date: 2026-07-12
"""

import sqlalchemy as sa
from alembic import op

revision: str = "20260712_0005"
down_revision: str | None = "20260708_0004"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    """Add the nullable payload column to cache_entries.

    ADR-0014 flagged this gap explicitly: ``cache_entries`` (Phase 4) has
    always had ``cache_key``/``cache_type``/``provider``/``checksum``/
    ``expires_at`` but no column to actually hold a cached result, so
    nothing could be cached through it. Purely additive — nullable, no
    default, no backfill — since any existing rows simply have no
    payload yet (ADR-0020). A plain ``op.add_column`` is sufficient here
    (unlike the ``NOT NULL`` case in ``20260708_0004``): SQLite can add a
    nullable column via a bare ``ALTER TABLE`` with no batch-mode table
    rebuild required.
    """
    op.add_column(
        "cache_entries",
        sa.Column("payload", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    """Remove the payload column."""
    op.drop_column("cache_entries", "payload")
