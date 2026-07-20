"""developer api and intelligence core

Revision ID: 91a2b3c4d5e6
Revises: 8091a2b3c4d5
Create Date: 2026-07-20
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "91a2b3c4d5e6"
down_revision: Union[str, None] = "8091a2b3c4d5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "developer_api_keys",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("created_by_user_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("key_prefix", sa.String(length=40), nullable=False),
        sa.Column("key_hash", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("scopes", sa.JSON(), nullable=False),
        sa.Column("rate_limit_per_minute", sa.Integer(), nullable=False),
        sa.Column("monthly_request_limit", sa.Integer(), nullable=True),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("key_hash", name="uq_developer_api_key_hash"),
        sa.UniqueConstraint("key_prefix", name="uq_developer_api_key_prefix"),
    )
    op.create_index(op.f("ix_developer_api_keys_created_by_user_id"), "developer_api_keys", ["created_by_user_id"], unique=False)
    op.create_index(op.f("ix_developer_api_keys_key_hash"), "developer_api_keys", ["key_hash"], unique=False)
    op.create_index(op.f("ix_developer_api_keys_key_prefix"), "developer_api_keys", ["key_prefix"], unique=False)
    op.create_index(op.f("ix_developer_api_keys_status"), "developer_api_keys", ["status"], unique=False)
    op.create_index(op.f("ix_developer_api_keys_tenant_id"), "developer_api_keys", ["tenant_id"], unique=False)

    op.create_table(
        "developer_api_requests",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("api_key_id", sa.String(length=36), nullable=False),
        sa.Column("request_id", sa.String(length=64), nullable=False),
        sa.Column("endpoint", sa.String(length=160), nullable=False),
        sa.Column("capability", sa.String(length=80), nullable=False),
        sa.Column("quality_mode", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("http_status", sa.Integer(), nullable=False),
        sa.Column("ai_execution_id", sa.String(length=36), nullable=True),
        sa.Column("cost_microusd", sa.Integer(), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column("error_code", sa.String(length=120), nullable=True),
        sa.Column("request_metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["ai_execution_id"], ["ai_executions.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["api_key_id"], ["developer_api_keys.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_developer_api_requests_ai_execution_id"), "developer_api_requests", ["ai_execution_id"], unique=False)
    op.create_index(op.f("ix_developer_api_requests_api_key_id"), "developer_api_requests", ["api_key_id"], unique=False)
    op.create_index(op.f("ix_developer_api_requests_capability"), "developer_api_requests", ["capability"], unique=False)
    op.create_index(op.f("ix_developer_api_requests_created_at"), "developer_api_requests", ["created_at"], unique=False)
    op.create_index(op.f("ix_developer_api_requests_endpoint"), "developer_api_requests", ["endpoint"], unique=False)
    op.create_index(op.f("ix_developer_api_requests_quality_mode"), "developer_api_requests", ["quality_mode"], unique=False)
    op.create_index(op.f("ix_developer_api_requests_request_id"), "developer_api_requests", ["request_id"], unique=True)
    op.create_index(op.f("ix_developer_api_requests_status"), "developer_api_requests", ["status"], unique=False)
    op.create_index(op.f("ix_developer_api_requests_tenant_id"), "developer_api_requests", ["tenant_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_developer_api_requests_tenant_id"), table_name="developer_api_requests")
    op.drop_index(op.f("ix_developer_api_requests_status"), table_name="developer_api_requests")
    op.drop_index(op.f("ix_developer_api_requests_request_id"), table_name="developer_api_requests")
    op.drop_index(op.f("ix_developer_api_requests_quality_mode"), table_name="developer_api_requests")
    op.drop_index(op.f("ix_developer_api_requests_endpoint"), table_name="developer_api_requests")
    op.drop_index(op.f("ix_developer_api_requests_created_at"), table_name="developer_api_requests")
    op.drop_index(op.f("ix_developer_api_requests_capability"), table_name="developer_api_requests")
    op.drop_index(op.f("ix_developer_api_requests_api_key_id"), table_name="developer_api_requests")
    op.drop_index(op.f("ix_developer_api_requests_ai_execution_id"), table_name="developer_api_requests")
    op.drop_table("developer_api_requests")

    op.drop_index(op.f("ix_developer_api_keys_tenant_id"), table_name="developer_api_keys")
    op.drop_index(op.f("ix_developer_api_keys_status"), table_name="developer_api_keys")
    op.drop_index(op.f("ix_developer_api_keys_key_prefix"), table_name="developer_api_keys")
    op.drop_index(op.f("ix_developer_api_keys_key_hash"), table_name="developer_api_keys")
    op.drop_index(op.f("ix_developer_api_keys_created_by_user_id"), table_name="developer_api_keys")
    op.drop_table("developer_api_keys")
