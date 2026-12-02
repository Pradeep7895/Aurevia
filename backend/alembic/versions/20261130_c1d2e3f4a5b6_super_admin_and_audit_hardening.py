"""exclusive super admin flag, refresh auth_at, and immutable audit metadata

Revision ID: c1d2e3f4a5b6
Revises: a1b2c3d4e5f6
Create Date: 2026-11-30 20:06:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c1d2e3f4a5b6"
down_revision: str | Sequence[str] | None = "a1b2c3d4e5f6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add Super Admin uniqueness constraint, auth_at tracking, and append-only audit guard."""
    op.add_column(
        "users",
        sa.Column("is_super_admin", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.create_index(
        "uq_users_single_super_admin",
        "users",
        ["is_super_admin"],
        unique=True,
        postgresql_where=sa.text("is_super_admin IS TRUE"),
    )

    op.add_column(
        "refresh_tokens",
        sa.Column("auth_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.add_column(
        "audit_logs",
        sa.Column("outcome", sa.String(length=20), server_default="success", nullable=False),
    )
    op.add_column(
        "audit_logs",
        sa.Column("request_id", sa.String(length=64), nullable=True),
    )
    op.create_index(op.f("ix_audit_logs_request_id"), "audit_logs", ["request_id"], unique=False)

    op.execute(
        """
        CREATE OR REPLACE FUNCTION prevent_audit_log_mutation()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            RAISE EXCEPTION 'audit_logs is append-only; UPDATE and DELETE are forbidden';
        END;
        $$;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_audit_logs_immutable
        BEFORE UPDATE OR DELETE ON audit_logs
        FOR EACH ROW
        EXECUTE FUNCTION prevent_audit_log_mutation();
        """
    )


def downgrade() -> None:
    """Revert Super Admin and audit hardening schema changes."""
    op.execute("DROP TRIGGER IF EXISTS trg_audit_logs_immutable ON audit_logs")
    op.execute("DROP FUNCTION IF EXISTS prevent_audit_log_mutation()")

    op.drop_index(op.f("ix_audit_logs_request_id"), table_name="audit_logs")
    op.drop_column("audit_logs", "request_id")
    op.drop_column("audit_logs", "outcome")

    op.drop_column("refresh_tokens", "auth_at")

    op.drop_index(
        "uq_users_single_super_admin",
        table_name="users",
        postgresql_where=sa.text("is_super_admin IS TRUE"),
    )
    op.drop_column("users", "is_super_admin")
