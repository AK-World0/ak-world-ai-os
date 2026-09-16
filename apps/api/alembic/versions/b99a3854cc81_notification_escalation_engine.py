"""notification escalation engine

Revision ID: b99a3854cc81
Revises: e8f4a2c1d7b9
"""

from alembic import op
import sqlalchemy as sa


revision = "b99a3854cc81"
down_revision = "e8f4a2c1d7b9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "notification_escalation_rules",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("rule_key", sa.String(length=160), nullable=False),
        sa.Column("name", sa.String(length=220), nullable=False),
        sa.Column("priority", sa.String(length=8), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("stage_delays_seconds", sa.JSON(), nullable=False),
        sa.Column("channels", sa.JSON(), nullable=False),
        sa.Column("quiet_hours_start", sa.String(length=5), nullable=True),
        sa.Column("quiet_hours_end", sa.String(length=5), nullable=True),
        sa.Column("timezone", sa.String(length=80), nullable=False),
        sa.Column("rule_metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "tenant_id",
            "rule_key",
            name="uq_notification_escalation_rule_tenant_key",
        ),
    )
    op.create_index(
        op.f("ix_notification_escalation_rules_tenant_id"),
        "notification_escalation_rules",
        ["tenant_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_notification_escalation_rules_rule_key"),
        "notification_escalation_rules",
        ["rule_key"],
        unique=False,
    )
    op.create_index(
        op.f("ix_notification_escalation_rules_priority"),
        "notification_escalation_rules",
        ["priority"],
        unique=False,
    )
    op.create_index(
        op.f("ix_notification_escalation_rules_enabled"),
        "notification_escalation_rules",
        ["enabled"],
        unique=False,
    )
    op.create_index(
        op.f("ix_notification_escalation_rules_created_at"),
        "notification_escalation_rules",
        ["created_at"],
        unique=False,
    )

    op.create_table(
        "notifications",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("recipient_user_id", sa.String(length=36), nullable=False),
        sa.Column("escalation_rule_id", sa.String(length=36), nullable=True),
        sa.Column("category", sa.String(length=80), nullable=False),
        sa.Column("priority", sa.String(length=8), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=220), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("source_type", sa.String(length=80), nullable=False),
        sa.Column("source_id", sa.String(length=120), nullable=True),
        sa.Column("correlation_key", sa.String(length=180), nullable=True),
        sa.Column("dedupe_key", sa.String(length=180), nullable=True),
        sa.Column("escalation_stage", sa.Integer(), nullable=False),
        sa.Column("next_escalation_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notification_metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["recipient_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["escalation_rule_id"],
            ["notification_escalation_rules.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "tenant_id",
            "dedupe_key",
            name="uq_notifications_tenant_dedupe",
        ),
    )
    for column in (
        "tenant_id",
        "recipient_user_id",
        "escalation_rule_id",
        "category",
        "priority",
        "status",
        "source_type",
        "source_id",
        "correlation_key",
        "next_escalation_at",
        "read_at",
        "acknowledged_at",
        "resolved_at",
        "created_at",
    ):
        op.create_index(
            op.f(f"ix_notifications_{column}"),
            "notifications",
            [column],
            unique=False,
        )

    op.create_table(
        "notification_deliveries",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("notification_id", sa.String(length=36), nullable=False),
        sa.Column("recipient_user_id", sa.String(length=36), nullable=False),
        sa.Column("device_id", sa.String(length=36), nullable=True),
        sa.Column("delivery_key", sa.String(length=220), nullable=False),
        sa.Column("channel", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("attempt_count", sa.Integer(), nullable=False),
        sa.Column("last_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("delivery_metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["notification_id"], ["notifications.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["recipient_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["device_id"], ["executive_devices.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "tenant_id",
            "delivery_key",
            name="uq_notification_delivery_tenant_key",
        ),
    )
    for column in (
        "tenant_id",
        "notification_id",
        "recipient_user_id",
        "device_id",
        "channel",
        "status",
        "created_at",
    ):
        op.create_index(
            op.f(f"ix_notification_deliveries_{column}"),
            "notification_deliveries",
            [column],
            unique=False,
        )


def downgrade() -> None:
    for column in (
        "created_at",
        "status",
        "channel",
        "device_id",
        "recipient_user_id",
        "notification_id",
        "tenant_id",
    ):
        op.drop_index(
            op.f(f"ix_notification_deliveries_{column}"),
            table_name="notification_deliveries",
        )
    op.drop_table("notification_deliveries")

    for column in (
        "created_at",
        "resolved_at",
        "acknowledged_at",
        "read_at",
        "next_escalation_at",
        "correlation_key",
        "source_id",
        "source_type",
        "status",
        "priority",
        "category",
        "escalation_rule_id",
        "recipient_user_id",
        "tenant_id",
    ):
        op.drop_index(
            op.f(f"ix_notifications_{column}"),
            table_name="notifications",
        )
    op.drop_table("notifications")

    for column in (
        "created_at",
        "enabled",
        "priority",
        "rule_key",
        "tenant_id",
    ):
        op.drop_index(
            op.f(f"ix_notification_escalation_rules_{column}"),
            table_name="notification_escalation_rules",
        )
    op.drop_table("notification_escalation_rules")
