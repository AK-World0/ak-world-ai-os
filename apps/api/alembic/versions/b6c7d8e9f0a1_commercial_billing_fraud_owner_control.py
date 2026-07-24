"""Commercial billing, fraud security, platform secrets and settlement ledger.

Revision ID: b6c7d8e9f0a1
Revises: a5b6c7d8e9f0
Create Date: 2026-07-24
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b6c7d8e9f0a1"
down_revision: str | None = "a5b6c7d8e9f0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "tenant_subscriptions",
        sa.Column("entitlement_verified_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "tenant_subscriptions",
        sa.Column("risk_status", sa.String(length=40), nullable=False, server_default="normal"),
    )
    op.create_index(
        "ix_tenant_subscriptions_risk_status",
        "tenant_subscriptions",
        ["risk_status"],
        unique=False,
    )

    op.create_table(
        "external_identities",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("provider", sa.String(length=40), nullable=False),
        sa.Column("subject", sa.String(length=320), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("email_verified", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("hosted_domain", sa.String(length=320), nullable=True),
        sa.Column("identity_metadata", sa.JSON(), nullable=False),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("provider", "subject", name="uq_external_identity_provider_subject"),
        sa.UniqueConstraint("user_id", "provider", name="uq_external_identity_user_provider"),
    )
    for column in ("user_id", "provider", "subject", "email", "email_verified", "hosted_domain"):
        op.create_index(f"ix_external_identities_{column}", "external_identities", [column], unique=False)

    op.create_table(
        "platform_secrets",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("secret_scope", sa.String(length=100), nullable=False),
        sa.Column("secret_key", sa.String(length=120), nullable=False),
        sa.Column("secret_kind", sa.String(length=60), nullable=False),
        sa.Column("encrypted_payload", sa.Text(), nullable=False),
        sa.Column("secret_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("key_version", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("rotation_count", sa.Integer(), nullable=False),
        sa.Column("last_test_status", sa.String(length=32), nullable=False),
        sa.Column("last_tested_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=False),
        sa.Column("secret_metadata", sa.JSON(), nullable=False),
        sa.Column("rotated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("secret_scope", "secret_key", name="uq_platform_secret_scope_key"),
    )
    for column in (
        "secret_scope",
        "secret_key",
        "secret_fingerprint",
        "status",
        "last_test_status",
        "created_by_user_id",
    ):
        op.create_index(f"ix_platform_secrets_{column}", "platform_secrets", [column], unique=False)

    op.create_table(
        "platform_settings",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("setting_key", sa.String(length=160), nullable=False),
        sa.Column("setting_value", sa.JSON(), nullable=False),
        sa.Column("updated_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["updated_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_platform_settings_setting_key",
        "platform_settings",
        ["setting_key"],
        unique=True,
    )
    op.create_index(
        "ix_platform_settings_updated_by_user_id",
        "platform_settings",
        ["updated_by_user_id"],
        unique=False,
    )

    op.create_table(
        "payment_transactions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=True),
        sa.Column("subscription_id", sa.String(length=36), nullable=True),
        sa.Column("subscription_event_id", sa.String(length=36), nullable=True),
        sa.Column("provider", sa.String(length=40), nullable=False),
        sa.Column("provider_transaction_id", sa.String(length=200), nullable=False),
        sa.Column("provider_subscription_id", sa.String(length=200), nullable=True),
        sa.Column("transaction_type", sa.String(length=80), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("gross_amount_cents", sa.Integer(), nullable=False),
        sa.Column("fee_amount_cents", sa.Integer(), nullable=False),
        sa.Column("refund_amount_cents", sa.Integer(), nullable=False),
        sa.Column("chargeback_amount_cents", sa.Integer(), nullable=False),
        sa.Column("net_amount_cents", sa.Integer(), nullable=False),
        sa.Column("payer_id_hash", sa.String(length=64), nullable=True),
        sa.Column("risk_status", sa.String(length=40), nullable=False),
        sa.Column("settlement_status", sa.String(length=40), nullable=False),
        sa.Column("transaction_metadata", sa.JSON(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["subscription_id"], ["tenant_subscriptions.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["subscription_event_id"], ["subscription_events.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "provider", "provider_transaction_id", name="uq_payment_provider_transaction"
        ),
    )
    for column in (
        "tenant_id",
        "subscription_id",
        "subscription_event_id",
        "provider",
        "provider_transaction_id",
        "provider_subscription_id",
        "transaction_type",
        "status",
        "currency",
        "payer_id_hash",
        "risk_status",
        "settlement_status",
        "occurred_at",
        "created_at",
    ):
        op.create_index(f"ix_payment_transactions_{column}", "payment_transactions", [column], unique=False)

    op.create_table(
        "settlement_transfers",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("provider", sa.String(length=40), nullable=False),
        sa.Column("merchant_label", sa.String(length=180), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("amount_cents", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("transfer_reference", sa.String(length=220), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("transferred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    for column in ("provider", "currency", "status", "transferred_at", "created_by_user_id", "created_at"):
        op.create_index(f"ix_settlement_transfers_{column}", "settlement_transfers", [column], unique=False)
    op.create_index(
        "ix_settlement_transfers_transfer_reference",
        "settlement_transfers",
        ["transfer_reference"],
        unique=True,
    )

    op.create_table(
        "fraud_risk_events",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=True),
        sa.Column("user_id", sa.String(length=36), nullable=True),
        sa.Column("payment_transaction_id", sa.String(length=36), nullable=True),
        sa.Column("event_type", sa.String(length=100), nullable=False),
        sa.Column("risk_level", sa.String(length=32), nullable=False),
        sa.Column("risk_score", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("reasons", sa.JSON(), nullable=False),
        sa.Column("email_domain", sa.String(length=320), nullable=True),
        sa.Column("ip_hash", sa.String(length=64), nullable=True),
        sa.Column("device_hash", sa.String(length=64), nullable=True),
        sa.Column("provider_payer_id_hash", sa.String(length=64), nullable=True),
        sa.Column("event_metadata", sa.JSON(), nullable=False),
        sa.Column("reviewed_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_note", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["payment_transaction_id"], ["payment_transactions.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["reviewed_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    for column in (
        "tenant_id",
        "user_id",
        "payment_transaction_id",
        "event_type",
        "risk_level",
        "risk_score",
        "status",
        "email_domain",
        "ip_hash",
        "device_hash",
        "provider_payer_id_hash",
        "reviewed_by_user_id",
        "reviewed_at",
        "created_at",
    ):
        op.create_index(f"ix_fraud_risk_events_{column}", "fraud_risk_events", [column], unique=False)


def downgrade() -> None:
    op.drop_table("fraud_risk_events")
    op.drop_table("settlement_transfers")
    op.drop_table("payment_transactions")
    op.drop_table("platform_settings")
    op.drop_table("platform_secrets")
    op.drop_table("external_identities")
    op.drop_index("ix_tenant_subscriptions_risk_status", table_name="tenant_subscriptions")
    op.drop_column("tenant_subscriptions", "risk_status")
    op.drop_column("tenant_subscriptions", "entitlement_verified_at")
