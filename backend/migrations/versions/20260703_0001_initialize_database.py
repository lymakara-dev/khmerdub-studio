"""Initialize the application database.

Revision ID: 20260703_0001
Revises: None
Create Date: 2026-07-03
"""

revision: str = "20260703_0001"
down_revision: str | None = None
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    """Mark the schema foundation without adding future-phase tables."""


def downgrade() -> None:
    """Revert the schema foundation marker."""
