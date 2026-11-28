"""add auth_provider to users

Revision ID: a1b2c3d4e5f6
Revises: 54c65cd24a86
Create Date: 2026-11-28 14:52:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a1b2c3d4e5f6"
down_revision: str | Sequence[str] | None = "54c65cd24a86"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add auth_provider column preserving all existing local user rows."""
    op.add_column(
        "users",
        sa.Column("auth_provider", sa.String(length=20), server_default="local", nullable=False),
    )


def downgrade() -> None:
    """Drop auth_provider column."""
    op.drop_column("users", "auth_provider")
