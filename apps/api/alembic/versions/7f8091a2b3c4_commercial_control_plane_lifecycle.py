"""commercial control plane subscription lifecycle events

Revision ID: 7f8091a2b3c4
Revises: 6e7f8091a2b3
Create Date: 2026-07-19
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "7f8091a2b3c4"
down_revision: Union[str, None] = "6e7f8091a2b3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "subscription_events",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=True),
        sa.Column("subscription_id", sa.String(length=36), nullable=True),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("provider_event_id", sa.String(length=180), nullable=False),
        sa.Column("event_type", sa.String(length=120), nullable=False),
        sa.Column("processing_status", sa.String(length=40), nullable=False),
        sa.Column("payload_hash", sa.String(length=64), nullable=False),
        sa.Column("event_metadata", sa.JSON(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["subscription_id"], ["tenant_subscriptions.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("provider", "provider_event_id", name="uq_subscription_event_provider_event"),
    )
    op.create_index(op.f("ix_subscription_events_tenant_id"), "subscription_events", ["tenant_id"], unique=False)
    op.create_index(op.f("ix_subscription_events_subscription_id"), "subscription_events", ["subscription_id"], unique=False)
    op.create_index(op.f("ix_subscription_events_provider"), "subscription_events", ["provider"], unique=False)
    op.create_index(op.f("ix_subscription_events_event_type"), "subscription_events", ["event_type"], unique=False)
    op.create_index(op.f("ix_subscription_events_processing_status"), "subscription_events", ["processing_status"], unique=False)
    op.create_index(op.f("ix_subscription_events_created_at"), "subscription_events", ["created_at"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_subscription_events_created_at"), table_name="subscription_events")
    op.drop_index(op.f("ix_subscription_events_processing_status"), table_name="subscription_events")
    op.drop_index(op.f("ix_subscription_events_event_type"), table_name="subscription_events")
    op.drop_index(op.f("ix_subscription_events_provider"), table_name="subscription_events")
    op.drop_index(op.f("ix_subscription_events_subscription_id"), table_name="subscription_events")
    op.drop_index(op.f("ix_subscription_events_tenant_id"), table_name="subscription_events")
    op.drop_table("subscription_events")
