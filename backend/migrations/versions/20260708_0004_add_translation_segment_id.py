"""Add translations.segment_id (ADR-0013).

Revision ID: 20260708_0004
Revises: 20260706_0003
Create Date: 2026-07-08
"""

import sqlalchemy as sa
from alembic import op

revision: str = "20260708_0004"
down_revision: str | None = "20260706_0003"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    """Add the NOT NULL segment_id column, its FK, and its unique constraint.

    No existing ``Translation`` rows exist in any real database yet
    (Phase 11 is the first phase to write to this table), so the column
    is added ``NOT NULL`` directly with no backfill step (ADR-0013).
    Batch mode is required here (rather than a plain ``op.add_column``)
    because SQLite cannot add a ``NOT NULL`` column without a server
    default via a bare ``ALTER TABLE``, and cannot add a foreign key to
    an existing table at all outside of a full table rebuild.
    """
    with op.batch_alter_table("translations") as batch_op:
        batch_op.add_column(sa.Column("segment_id", sa.Uuid(), nullable=False))
        batch_op.create_foreign_key(
            "fk_translations_segment_id_transcript_segments",
            "transcript_segments",
            ["segment_id"],
            ["id"],
            ondelete="RESTRICT",
            onupdate="CASCADE",
        )
        batch_op.create_unique_constraint(
            "uq_translations_segment_id", ["segment_id"]
        )


def downgrade() -> None:
    """Remove the unique constraint, the FK, and the segment_id column."""
    with op.batch_alter_table("translations") as batch_op:
        batch_op.drop_constraint("uq_translations_segment_id", type_="unique")
        batch_op.drop_constraint(
            "fk_translations_segment_id_transcript_segments", type_="foreignkey"
        )
        batch_op.drop_column("segment_id")
