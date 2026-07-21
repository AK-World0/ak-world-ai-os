"""remaining core runtime foundation

Revision ID: 8c3d5e7f9a1b
Revises: 7a2f1c9e4b6d
"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "8c3d5e7f9a1b"
down_revision: str | None = "7a2f1c9e4b6d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "core_communication_requests",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("conversation_id", sa.String(36), sa.ForeignKey("cx_conversations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("reply_draft_id", sa.String(36), sa.ForeignKey("cx_reply_drafts.id", ondelete="SET NULL")),
        sa.Column("requested_by_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("approval_request_id", sa.String(36), sa.ForeignKey("approval_requests.id", ondelete="SET NULL")),
        sa.Column("request_key", sa.String(180), nullable=False),
        sa.Column("channel", sa.String(60), nullable=False, server_default="email"),
        sa.Column("recipient", sa.String(320), nullable=False, server_default=""),
        sa.Column("subject", sa.String(300), nullable=False, server_default=""),
        sa.Column("body_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(40), nullable=False, server_default="waiting_approval"),
        sa.Column("delivery_mode", sa.String(40), nullable=False, server_default="approval_only"),
        sa.Column("outbound_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("request_metadata", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tenant_id", "request_key", name="uq_core_communication_request_tenant_key"),
    )
    op.create_index("ix_core_communication_requests_tenant_id", "core_communication_requests", ["tenant_id"])
    op.create_index("ix_core_communication_requests_status", "core_communication_requests", ["status"])

    op.create_table(
        "finance_records",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_by_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("linked_account_id", sa.String(36), sa.ForeignKey("revenue_accounts.id", ondelete="SET NULL")),
        sa.Column("record_key", sa.String(180), nullable=False),
        sa.Column("record_type", sa.String(40), nullable=False),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("currency", sa.String(12), nullable=False, server_default="USD"),
        sa.Column("amount_microunits", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(40), nullable=False, server_default="draft"),
        sa.Column("data_classification", sa.String(32), nullable=False, server_default="internal"),
        sa.Column("occurred_at", sa.DateTime(timezone=True)),
        sa.Column("due_at", sa.DateTime(timezone=True)),
        sa.Column("record_metadata", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tenant_id", "record_key", name="uq_finance_record_tenant_key"),
    )
    op.create_index("ix_finance_records_tenant_id", "finance_records", ["tenant_id"])
    op.create_index("ix_finance_records_record_type", "finance_records", ["record_type"])
    op.create_index("ix_finance_records_status", "finance_records", ["status"])

    op.create_table(
        "finance_payment_requests",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("finance_record_id", sa.String(36), sa.ForeignKey("finance_records.id", ondelete="CASCADE"), nullable=False),
        sa.Column("requested_by_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("approval_request_id", sa.String(36), sa.ForeignKey("approval_requests.id", ondelete="SET NULL")),
        sa.Column("request_key", sa.String(180), nullable=False),
        sa.Column("provider", sa.String(80), nullable=False, server_default="manual"),
        sa.Column("payment_action", sa.String(40), nullable=False, server_default="collect"),
        sa.Column("amount_microunits", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("currency", sa.String(12), nullable=False, server_default="USD"),
        sa.Column("status", sa.String(40), nullable=False, server_default="waiting_approval"),
        sa.Column("execution_mode", sa.String(40), nullable=False, server_default="approval_only"),
        sa.Column("execution_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("request_metadata", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tenant_id", "request_key", name="uq_finance_payment_request_tenant_key"),
    )
    op.create_index("ix_finance_payment_requests_tenant_id", "finance_payment_requests", ["tenant_id"])
    op.create_index("ix_finance_payment_requests_status", "finance_payment_requests", ["status"])

    op.create_table(
        "company_operating_cycles",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_by_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("cycle_key", sa.String(180), nullable=False),
        sa.Column("horizon", sa.String(40), nullable=False, server_default="weekly"),
        sa.Column("objective", sa.Text(), nullable=False),
        sa.Column("status", sa.String(40), nullable=False, server_default="draft"),
        sa.Column("data_classification", sa.String(32), nullable=False, server_default="internal"),
        sa.Column("evidence_snapshot", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")),
        sa.Column("operating_plan", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")),
        sa.Column("ai_execution_id", sa.String(36), sa.ForeignKey("ai_executions.id", ondelete="SET NULL")),
        sa.Column("cycle_metadata", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tenant_id", "cycle_key", name="uq_company_operating_cycle_tenant_key"),
    )
    op.create_index("ix_company_operating_cycles_tenant_id", "company_operating_cycles", ["tenant_id"])
    op.create_index("ix_company_operating_cycles_status", "company_operating_cycles", ["status"])

    op.create_table(
        "company_action_requests",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("operating_cycle_id", sa.String(36), sa.ForeignKey("company_operating_cycles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("requested_by_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("approval_request_id", sa.String(36), sa.ForeignKey("approval_requests.id", ondelete="SET NULL")),
        sa.Column("request_key", sa.String(180), nullable=False),
        sa.Column("action_type", sa.String(100), nullable=False),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("risk_level", sa.String(16), nullable=False, server_default="P2"),
        sa.Column("status", sa.String(40), nullable=False, server_default="waiting_approval"),
        sa.Column("execution_mode", sa.String(40), nullable=False, server_default="approval_only"),
        sa.Column("execution_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("request_metadata", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tenant_id", "request_key", name="uq_company_action_request_tenant_key"),
    )
    op.create_index("ix_company_action_requests_tenant_id", "company_action_requests", ["tenant_id"])
    op.create_index("ix_company_action_requests_status", "company_action_requests", ["status"])

    op.create_table(
        "core_runtime_artifacts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("finance_record_id", sa.String(36), sa.ForeignKey("finance_records.id", ondelete="CASCADE")),
        sa.Column("operating_cycle_id", sa.String(36), sa.ForeignKey("company_operating_cycles.id", ondelete="CASCADE")),
        sa.Column("ai_execution_id", sa.String(36), sa.ForeignKey("ai_executions.id", ondelete="SET NULL")),
        sa.Column("artifact_key", sa.String(220), nullable=False),
        sa.Column("artifact_type", sa.String(100), nullable=False),
        sa.Column("name", sa.String(300), nullable=False),
        sa.Column("storage_path", sa.String(900), nullable=False),
        sa.Column("content_type", sa.String(160), nullable=False, server_default="application/json"),
        sa.Column("byte_size", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("checksum", sa.String(128), nullable=False),
        sa.Column("status", sa.String(40), nullable=False, server_default="ready"),
        sa.Column("artifact_metadata", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tenant_id", "artifact_key", name="uq_core_runtime_artifact_tenant_key"),
    )
    op.create_index("ix_core_runtime_artifacts_tenant_id", "core_runtime_artifacts", ["tenant_id"])
    op.create_index("ix_core_runtime_artifacts_artifact_type", "core_runtime_artifacts", ["artifact_type"])


def downgrade() -> None:
    op.drop_table("core_runtime_artifacts")
    op.drop_table("company_action_requests")
    op.drop_table("company_operating_cycles")
    op.drop_table("finance_payment_requests")
    op.drop_table("finance_records")
    op.drop_table("core_communication_requests")
