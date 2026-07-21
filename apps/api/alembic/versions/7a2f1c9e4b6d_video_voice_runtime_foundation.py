"""video and voice runtime foundation

Revision ID: 7a2f1c9e4b6d
Revises: d4e5f6a7b8c9
Create Date: 2026-07-21
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "7a2f1c9e4b6d"
down_revision: str | None = "d4e5f6a7b8c9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _indexes(table: str, columns: tuple[str, ...]) -> None:
    for column in columns:
        op.create_index(op.f(f"ix_{table}_{column}"), table, [column], unique=False)


def upgrade() -> None:
    op.create_table(
        "media_projects",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("linked_project_id", sa.String(length=36), nullable=True),
        sa.Column("created_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("project_key", sa.String(length=140), nullable=False),
        sa.Column("media_kind", sa.String(length=24), nullable=False),
        sa.Column("name", sa.String(length=220), nullable=False),
        sa.Column("objective", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("format", sa.String(length=80), nullable=False),
        sa.Column("target_duration_seconds", sa.Integer(), nullable=True),
        sa.Column("data_classification", sa.String(length=24), nullable=False),
        sa.Column("project_settings", sa.JSON(), nullable=False),
        sa.Column("project_metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["linked_project_id"], ["projects.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "project_key", name="uq_media_project_tenant_key"),
    )
    _indexes(
        "media_projects",
        (
            "tenant_id",
            "linked_project_id",
            "created_by_user_id",
            "project_key",
            "media_kind",
            "status",
            "data_classification",
            "created_at",
        ),
    )

    op.create_table(
        "media_production_packages",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("media_project_id", sa.String(length=36), nullable=False),
        sa.Column("created_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("job_run_id", sa.String(length=36), nullable=True),
        sa.Column("ai_execution_id", sa.String(length=36), nullable=True),
        sa.Column("idempotency_key", sa.String(length=180), nullable=True),
        sa.Column("package_key", sa.String(length=140), nullable=False),
        sa.Column("title", sa.String(length=220), nullable=False),
        sa.Column("brief", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("generation_mode", sa.String(length=60), nullable=False),
        sa.Column("structured_package", sa.JSON(), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("package_metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["ai_execution_id"], ["ai_executions.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["job_run_id"], ["job_runs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["media_project_id"], ["media_projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("media_project_id", "package_key", name="uq_media_package_project_key"),
        sa.UniqueConstraint("tenant_id", "idempotency_key", name="uq_media_package_tenant_idempotency"),
    )
    _indexes(
        "media_production_packages",
        (
            "tenant_id",
            "media_project_id",
            "created_by_user_id",
            "job_run_id",
            "ai_execution_id",
            "idempotency_key",
            "package_key",
            "status",
            "created_at",
        ),
    )

    op.create_table(
        "media_artifacts",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("media_project_id", sa.String(length=36), nullable=False),
        sa.Column("production_package_id", sa.String(length=36), nullable=False),
        sa.Column("artifact_key", sa.String(length=120), nullable=False),
        sa.Column("asset_type", sa.String(length=60), nullable=False),
        sa.Column("name", sa.String(length=240), nullable=False),
        sa.Column("storage_path", sa.String(length=1024), nullable=False),
        sa.Column("content_type", sa.String(length=120), nullable=False),
        sa.Column("byte_size", sa.Integer(), nullable=False),
        sa.Column("checksum", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("artifact_metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["media_project_id"], ["media_projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["production_package_id"], ["media_production_packages.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("production_package_id", "artifact_key", name="uq_media_artifact_package_key"),
    )
    _indexes(
        "media_artifacts",
        (
            "tenant_id",
            "media_project_id",
            "production_package_id",
            "artifact_key",
            "asset_type",
            "checksum",
            "status",
            "created_at",
        ),
    )

    op.create_table(
        "media_render_requests",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("media_project_id", sa.String(length=36), nullable=False),
        sa.Column("production_package_id", sa.String(length=36), nullable=False),
        sa.Column("requested_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("approval_request_id", sa.String(length=36), nullable=True),
        sa.Column("request_type", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("execution_mode", sa.String(length=40), nullable=False),
        sa.Column("payload_summary", sa.Text(), nullable=False),
        sa.Column("execution_enabled", sa.Boolean(), nullable=False),
        sa.Column("request_metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["approval_request_id"], ["approval_requests.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["media_project_id"], ["media_projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["production_package_id"], ["media_production_packages.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["requested_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    _indexes(
        "media_render_requests",
        (
            "tenant_id",
            "media_project_id",
            "production_package_id",
            "requested_by_user_id",
            "approval_request_id",
            "request_type",
            "status",
            "created_at",
        ),
    )


def downgrade() -> None:
    for table, columns in (
        (
            "media_render_requests",
            (
                "tenant_id",
                "media_project_id",
                "production_package_id",
                "requested_by_user_id",
                "approval_request_id",
                "request_type",
                "status",
                "created_at",
            ),
        ),
        (
            "media_artifacts",
            (
                "tenant_id",
                "media_project_id",
                "production_package_id",
                "artifact_key",
                "asset_type",
                "checksum",
                "status",
                "created_at",
            ),
        ),
        (
            "media_production_packages",
            (
                "tenant_id",
                "media_project_id",
                "created_by_user_id",
                "job_run_id",
                "ai_execution_id",
                "idempotency_key",
                "package_key",
                "status",
                "created_at",
            ),
        ),
        (
            "media_projects",
            (
                "tenant_id",
                "linked_project_id",
                "created_by_user_id",
                "project_key",
                "media_kind",
                "status",
                "data_classification",
                "created_at",
            ),
        ),
    ):
        for column in reversed(columns):
            op.drop_index(op.f(f"ix_{table}_{column}"), table_name=table)
        op.drop_table(table)
