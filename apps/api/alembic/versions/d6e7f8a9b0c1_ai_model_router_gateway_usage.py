"""provider-neutral AI model router, gateway and usage metering

Revision ID: d6e7f8a9b0c1
Revises: c4d5e6f7a8b9
"""
from alembic import op
import sqlalchemy as sa

revision = "d6e7f8a9b0c1"
down_revision = "c4d5e6f7a8b9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ai_providers",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("provider_key", sa.String(length=80), nullable=False, unique=True),
        sa.Column("display_name", sa.String(length=160), nullable=False),
        sa.Column("adapter_type", sa.String(length=80), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("external_execution", sa.Boolean(), nullable=False),
        sa.Column("provider_metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    for column in ["provider_key", "adapter_type", "status"]:
        op.create_index(f"ix_ai_providers_{column}", "ai_providers", [column], unique=(column == "provider_key"))

    op.create_table(
        "ai_model_catalog",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("provider_id", sa.String(length=36), sa.ForeignKey("ai_providers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("model_key", sa.String(length=120), nullable=False),
        sa.Column("display_name", sa.String(length=160), nullable=False),
        sa.Column("capability_class", sa.String(length=80), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("context_window", sa.Integer(), nullable=False),
        sa.Column("max_output_tokens", sa.Integer(), nullable=False),
        sa.Column("input_cost_microusd_per_1k", sa.Integer(), nullable=False),
        sa.Column("output_cost_microusd_per_1k", sa.Integer(), nullable=False),
        sa.Column("supports_json", sa.Boolean(), nullable=False),
        sa.Column("supports_tools", sa.Boolean(), nullable=False),
        sa.Column("model_metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("provider_id", "model_key", name="uq_ai_model_provider_key"),
    )
    for column in ["provider_id", "model_key", "capability_class", "status"]:
        op.create_index(f"ix_ai_model_catalog_{column}", "ai_model_catalog", [column])

    op.create_table(
        "ai_route_policies",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("task_type", sa.String(length=120), nullable=False),
        sa.Column("capability_class", sa.String(length=80), nullable=False),
        sa.Column("primary_model_id", sa.String(length=36), sa.ForeignKey("ai_model_catalog.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("fallback_model_ids", sa.JSON(), nullable=False),
        sa.Column("max_input_chars", sa.Integer(), nullable=False),
        sa.Column("max_output_tokens", sa.Integer(), nullable=False),
        sa.Column("max_cost_microusd", sa.Integer(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("policy_metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tenant_id", "task_type", name="uq_ai_route_tenant_task"),
    )
    for column in ["tenant_id", "task_type", "capability_class", "primary_model_id", "enabled"]:
        op.create_index(f"ix_ai_route_policies_{column}", "ai_route_policies", [column])

    op.create_table(
        "ai_executions",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("requested_by_user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("route_policy_id", sa.String(length=36), sa.ForeignKey("ai_route_policies.id", ondelete="SET NULL"), nullable=True),
        sa.Column("provider_id", sa.String(length=36), sa.ForeignKey("ai_providers.id", ondelete="SET NULL"), nullable=True),
        sa.Column("model_id", sa.String(length=36), sa.ForeignKey("ai_model_catalog.id", ondelete="SET NULL"), nullable=True),
        sa.Column("idempotency_key", sa.String(length=180), nullable=True),
        sa.Column("task_type", sa.String(length=120), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("input_hash", sa.String(length=64), nullable=False),
        sa.Column("input_preview", sa.String(length=320), nullable=False),
        sa.Column("input_characters", sa.Integer(), nullable=False),
        sa.Column("output_text", sa.Text(), nullable=True),
        sa.Column("output_data", sa.JSON(), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("total_tokens", sa.Integer(), nullable=False),
        sa.Column("cost_microusd", sa.Integer(), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column("safety_classification", sa.String(length=80), nullable=False),
        sa.Column("external_actions_allowed", sa.Boolean(), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("execution_metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("tenant_id", "idempotency_key", name="uq_ai_execution_tenant_idempotency"),
    )
    for column in ["tenant_id", "requested_by_user_id", "route_policy_id", "provider_id", "model_id", "idempotency_key", "task_type", "status", "input_hash", "safety_classification", "created_at"]:
        op.create_index(f"ix_ai_executions_{column}", "ai_executions", [column])

    op.create_table(
        "ai_usage_ledger",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("execution_id", sa.String(length=36), sa.ForeignKey("ai_executions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider_id", sa.String(length=36), sa.ForeignKey("ai_providers.id", ondelete="SET NULL"), nullable=True),
        sa.Column("model_id", sa.String(length=36), sa.ForeignKey("ai_model_catalog.id", ondelete="SET NULL"), nullable=True),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("total_tokens", sa.Integer(), nullable=False),
        sa.Column("cost_microusd", sa.Integer(), nullable=False),
        sa.Column("cost_type", sa.String(length=32), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("execution_id", name="uq_ai_usage_execution"),
    )
    for column in ["tenant_id", "execution_id", "provider_id", "model_id", "cost_type", "occurred_at"]:
        op.create_index(f"ix_ai_usage_ledger_{column}", "ai_usage_ledger", [column])


def downgrade() -> None:
    op.drop_table("ai_usage_ledger")
    op.drop_table("ai_executions")
    op.drop_table("ai_route_policies")
    op.drop_table("ai_model_catalog")
    op.drop_table("ai_providers")
