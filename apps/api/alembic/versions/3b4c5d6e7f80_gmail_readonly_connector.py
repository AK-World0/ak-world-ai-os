"""gmail read-only connector and attachment metadata

Revision ID: 3b4c5d6e7f80
Revises: f272ebc3160b
Create Date: 2026-07-12 06:30:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "3b4c5d6e7f80"
down_revision: Union[str, None] = "f272ebc3160b"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("integration_credentials", sa.Column("rotated_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("integration_credentials", sa.Column("rotation_count", sa.Integer(), nullable=False, server_default="0"))
    op.create_index(op.f("ix_integration_credentials_rotated_at"), "integration_credentials", ["rotated_at"], unique=False)

    op.add_column("integration_sync_runs", sa.Column("provider_request_count", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("integration_sync_runs", sa.Column("attachment_count", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("integration_sync_runs", sa.Column("rate_limit_remaining_after", sa.Integer(), nullable=True))

    op.create_table(
        "integration_attachment_metadata",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("connection_id", sa.String(length=36), nullable=False),
        sa.Column("customer_message_id", sa.String(length=36), nullable=False),
        sa.Column("provider_message_id", sa.String(length=320), nullable=False),
        sa.Column("provider_attachment_id", sa.String(length=500), nullable=False),
        sa.Column("filename", sa.String(length=500), nullable=False),
        sa.Column("mime_type", sa.String(length=200), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("content_id", sa.String(length=500), nullable=True),
        sa.Column("is_inline", sa.Boolean(), nullable=False),
        sa.Column("download_status", sa.String(length=40), nullable=False),
        sa.Column("attachment_metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["connection_id"], ["integration_connections.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["customer_message_id"], ["cx_messages.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("connection_id", "provider_message_id", "provider_attachment_id", name="uq_integration_attachment_provider"),
    )
    op.create_index(op.f("ix_integration_attachment_metadata_tenant_id"), "integration_attachment_metadata", ["tenant_id"], unique=False)
    op.create_index(op.f("ix_integration_attachment_metadata_connection_id"), "integration_attachment_metadata", ["connection_id"], unique=False)
    op.create_index(op.f("ix_integration_attachment_metadata_customer_message_id"), "integration_attachment_metadata", ["customer_message_id"], unique=False)
    op.create_index(op.f("ix_integration_attachment_metadata_provider_message_id"), "integration_attachment_metadata", ["provider_message_id"], unique=False)
    op.create_index(op.f("ix_integration_attachment_metadata_download_status"), "integration_attachment_metadata", ["download_status"], unique=False)
    op.create_index(op.f("ix_integration_attachment_metadata_created_at"), "integration_attachment_metadata", ["created_at"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_integration_attachment_metadata_created_at"), table_name="integration_attachment_metadata")
    op.drop_index(op.f("ix_integration_attachment_metadata_download_status"), table_name="integration_attachment_metadata")
    op.drop_index(op.f("ix_integration_attachment_metadata_provider_message_id"), table_name="integration_attachment_metadata")
    op.drop_index(op.f("ix_integration_attachment_metadata_customer_message_id"), table_name="integration_attachment_metadata")
    op.drop_index(op.f("ix_integration_attachment_metadata_connection_id"), table_name="integration_attachment_metadata")
    op.drop_index(op.f("ix_integration_attachment_metadata_tenant_id"), table_name="integration_attachment_metadata")
    op.drop_table("integration_attachment_metadata")
    op.drop_column("integration_sync_runs", "rate_limit_remaining_after")
    op.drop_column("integration_sync_runs", "attachment_count")
    op.drop_column("integration_sync_runs", "provider_request_count")
    op.drop_index(op.f("ix_integration_credentials_rotated_at"), table_name="integration_credentials")
    op.drop_column("integration_credentials", "rotation_count")
    op.drop_column("integration_credentials", "rotated_at")
