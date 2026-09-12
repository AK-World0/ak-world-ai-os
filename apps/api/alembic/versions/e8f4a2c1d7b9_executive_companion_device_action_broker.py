"""executive companion device command action broker

Revision ID: e8f4a2c1d7b9
Revises: dc6cd4e5eba4
Create Date: 2026-09-12 08:00:00 UTC
"""

import sqlalchemy as sa

from alembic import op

revision = "e8f4a2c1d7b9"
down_revision = "dc6cd4e5eba4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "device_commands",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "tenant_id",
            sa.String(length=36),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "device_id",
            sa.String(length=36),
            sa.ForeignKey("executive_devices.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "requested_by_user_id",
            sa.String(length=36),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("requested_by_agent_id", sa.String(length=120), nullable=True),
        sa.Column("action_type", sa.String(length=140), nullable=False),
        sa.Column("capability", sa.String(length=140), nullable=False),
        sa.Column("risk_level", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("idempotency_key", sa.String(length=180), nullable=False),
        sa.Column("request_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("correlation_id", sa.String(length=120), nullable=True),
        sa.Column("approval_required", sa.Boolean(), nullable=False),
        sa.Column(
            "approval_request_id",
            sa.String(length=36),
            sa.ForeignKey("approval_requests.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("timeout_seconds", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("dispatch_attempts", sa.Integer(), nullable=False),
        sa.Column("dispatched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_dispatched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("execution_session_id", sa.String(length=36), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("command_payload", sa.JSON(), nullable=False),
        sa.Column("command_result", sa.JSON(), nullable=False),
        sa.Column("verification", sa.JSON(), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tenant_id", "idempotency_key", name="uq_device_command_tenant_idempotency"),
    )

    for column in (
        "tenant_id",
        "device_id",
        "requested_by_user_id",
        "requested_by_agent_id",
        "action_type",
        "capability",
        "risk_level",
        "status",
        "idempotency_key",
        "request_fingerprint",
        "correlation_id",
        "approval_request_id",
        "expires_at",
        "dispatched_at",
        "last_dispatched_at",
        "acknowledged_at",
        "execution_session_id",
        "completed_at",
        "created_at",
    ):
        op.create_index(f"ix_device_commands_{column}", "device_commands", [column])


def downgrade() -> None:
    op.drop_table("device_commands")
