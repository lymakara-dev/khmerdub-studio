"""Add the project recency column (ADR-0007).

Revision ID: 20260706_0003
Revises: 20260706_0002
Create Date: 2026-07-06
"""

import sqlalchemy as sa
from alembic import op

revision: str = "20260706_0003"
down_revision: str | None = "20260706_0002"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    """Add the nullable indexed last_opened_at column to projects."""
    op.add_column(
        "projects",
        sa.Column("last_opened_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_projects_last_opened_at", "projects", ["last_opened_at"])


def downgrade() -> None:
    """Remove the last_opened_at column and its index."""
    op.drop_index("ix_projects_last_opened_at", table_name="projects")
    op.drop_column("projects", "last_opened_at")
