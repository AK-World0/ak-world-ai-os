"""commercial SaaS plans entitlements and subscriptions

Revision ID: 6e7f8091a2b3
Revises: 5d6e7f8091a2
Create Date: 2026-07-19
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "6e7f8091a2b3"
down_revision: Union[str, None] = "5d6e7f8091a2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "subscription_plans",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("code", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("monthly_price_cents", sa.Integer(), nullable=True),
        sa.Column("annual_price_cents", sa.Integer(), nullable=True),
        sa.Column("user_limit", sa.Integer(), nullable=True),
        sa.Column("agent_limit", sa.Integer(), nullable=True),
        sa.Column("integration_limit", sa.Integer(), nullable=True),
        sa.Column("ai_credits_monthly", sa.Integer(), nullable=True),
        sa.Column("storage_mb", sa.Integer(), nullable=True),
        sa.Column("is_public", sa.Boolean(), nullable=False),
        sa.Column("paypal_product_id", sa.String(length=120), nullable=True),
        sa.Column("paypal_monthly_plan_id", sa.String(length=120), nullable=True),
        sa.Column("paypal_annual_plan_id", sa.String(length=120), nullable=True),
        sa.Column("plan_metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_subscription_plans_code"), "subscription_plans", ["code"], unique=True)
    op.create_index(op.f("ix_subscription_plans_status"), "subscription_plans", ["status"], unique=False)
    op.create_index(op.f("ix_subscription_plans_is_public"), "subscription_plans", ["is_public"], unique=False)

    op.create_table(
        "plan_entitlements",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("plan_id", sa.String(length=36), nullable=False),
        sa.Column("module_key", sa.String(length=100), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("entitlement_metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["plan_id"], ["subscription_plans.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("plan_id", "module_key", name="uq_plan_entitlement_module"),
    )
    op.create_index(op.f("ix_plan_entitlements_plan_id"), "plan_entitlements", ["plan_id"], unique=False)
    op.create_index(op.f("ix_plan_entitlements_module_key"), "plan_entitlements", ["module_key"], unique=False)
    op.create_index(op.f("ix_plan_entitlements_enabled"), "plan_entitlements", ["enabled"], unique=False)

    op.create_table(
        "tenant_subscriptions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("plan_id", sa.String(length=36), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("billing_cycle", sa.String(length=32), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("provider_customer_id", sa.String(length=160), nullable=True),
        sa.Column("provider_subscription_id", sa.String(length=160), nullable=True),
        sa.Column("current_period_start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("current_period_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancel_at_period_end", sa.Boolean(), nullable=False),
        sa.Column("subscription_metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["plan_id"], ["subscription_plans.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", name="uq_tenant_subscription_tenant"),
    )
    op.create_index(op.f("ix_tenant_subscriptions_tenant_id"), "tenant_subscriptions", ["tenant_id"], unique=False)
    op.create_index(op.f("ix_tenant_subscriptions_plan_id"), "tenant_subscriptions", ["plan_id"], unique=False)
    op.create_index(op.f("ix_tenant_subscriptions_status"), "tenant_subscriptions", ["status"], unique=False)
    op.create_index(op.f("ix_tenant_subscriptions_provider"), "tenant_subscriptions", ["provider"], unique=False)
    op.create_index(op.f("ix_tenant_subscriptions_provider_customer_id"), "tenant_subscriptions", ["provider_customer_id"], unique=False)
    op.create_index(op.f("ix_tenant_subscriptions_provider_subscription_id"), "tenant_subscriptions", ["provider_subscription_id"], unique=True)


def downgrade() -> None:
    op.drop_index(op.f("ix_tenant_subscriptions_provider_subscription_id"), table_name="tenant_subscriptions")
    op.drop_index(op.f("ix_tenant_subscriptions_provider_customer_id"), table_name="tenant_subscriptions")
    op.drop_index(op.f("ix_tenant_subscriptions_provider"), table_name="tenant_subscriptions")
    op.drop_index(op.f("ix_tenant_subscriptions_status"), table_name="tenant_subscriptions")
    op.drop_index(op.f("ix_tenant_subscriptions_plan_id"), table_name="tenant_subscriptions")
    op.drop_index(op.f("ix_tenant_subscriptions_tenant_id"), table_name="tenant_subscriptions")
    op.drop_table("tenant_subscriptions")

    op.drop_index(op.f("ix_plan_entitlements_enabled"), table_name="plan_entitlements")
    op.drop_index(op.f("ix_plan_entitlements_module_key"), table_name="plan_entitlements")
    op.drop_index(op.f("ix_plan_entitlements_plan_id"), table_name="plan_entitlements")
    op.drop_table("plan_entitlements")

    op.drop_index(op.f("ix_subscription_plans_is_public"), table_name="subscription_plans")
    op.drop_index(op.f("ix_subscription_plans_status"), table_name="subscription_plans")
    op.drop_index(op.f("ix_subscription_plans_code"), table_name="subscription_plans")
    op.drop_table("subscription_plans")
