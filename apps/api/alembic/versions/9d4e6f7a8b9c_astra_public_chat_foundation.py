"""astra public chat foundation

Revision ID: 9d4e6f7a8b9c
Revises: 8c3d5e7f9a1b
Create Date: 2026-07-21
"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "9d4e6f7a8b9c"
down_revision: str | None = "8c3d5e7f9a1b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "astra_guest_usage",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("guest_key_hash", sa.String(64), nullable=False),
        sa.Column("ip_hash", sa.String(64), nullable=False),
        sa.Column("prompt_hash", sa.String(64), nullable=False),
        sa.Column("usage_day", sa.Date(), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("execution_id", sa.String(36), sa.ForeignKey("ai_executions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("guest_key_hash", "usage_day", name="uq_astra_guest_usage_guest_day"),
        sa.UniqueConstraint("ip_hash", "usage_day", name="uq_astra_guest_usage_ip_day"),
    )
    for column in ("guest_key_hash", "ip_hash", "usage_day", "status", "execution_id", "created_at"):
        op.create_index(op.f(f"ix_astra_guest_usage_{column}"), "astra_guest_usage", [column], unique=False)

    op.create_table(
        "astra_sso_tickets",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("target_workspace", sa.String(80), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    for column in ("user_id", "target_workspace", "expires_at", "used_at", "created_at"):
        op.create_index(op.f(f"ix_astra_sso_tickets_{column}"), "astra_sso_tickets", [column], unique=False)


def downgrade() -> None:
    for column in ("created_at", "used_at", "expires_at", "target_workspace", "user_id"):
        op.drop_index(op.f(f"ix_astra_sso_tickets_{column}"), table_name="astra_sso_tickets")
    op.drop_table("astra_sso_tickets")

    for column in ("created_at", "execution_id", "status", "usage_day", "ip_hash", "guest_key_hash"):
        op.drop_index(op.f(f"ix_astra_guest_usage_{column}"), table_name="astra_guest_usage")
    op.drop_table("astra_guest_usage")
