"""website and software builder runtime foundation

Revision ID: b3c4d5e6f7a8
Revises: a2b3c4d5e6f7
Create Date: 2026-07-21
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "b3c4d5e6f7a8"
down_revision: Union[str, None] = "a2b3c4d5e6f7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "builder_projects",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("linked_project_id", sa.String(length=36), nullable=True),
        sa.Column("created_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("project_key", sa.String(length=140), nullable=False),
        sa.Column("builder_kind", sa.String(length=24), nullable=False),
        sa.Column("title", sa.String(length=220), nullable=False),
        sa.Column("brief", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("framework", sa.String(length=80), nullable=False),
        sa.Column("target_platform", sa.String(length=80), nullable=False),
        sa.Column("data_classification", sa.String(length=24), nullable=False),
        sa.Column("current_revision_number", sa.Integer(), nullable=False),
        sa.Column("builder_settings", sa.JSON(), nullable=False),
        sa.Column("project_metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["linked_project_id"], ["projects.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "project_key", name="uq_builder_project_tenant_key"),
    )
    for column in (
        "tenant_id",
        "linked_project_id",
        "created_by_user_id",
        "project_key",
        "builder_kind",
        "data_classification",
        "status",
        "created_at",
    ):
        op.create_index(
            op.f(f"ix_builder_projects_{column}"),
            "builder_projects",
            [column],
            unique=False,
        )

    op.create_table(
        "builder_revisions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("builder_project_id", sa.String(length=36), nullable=False),
        sa.Column("created_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("job_run_id", sa.String(length=36), nullable=True),
        sa.Column("ai_execution_id", sa.String(length=36), nullable=True),
        sa.Column("idempotency_key", sa.String(length=180), nullable=True),
        sa.Column("revision_number", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("generation_mode", sa.String(length=40), nullable=False),
        sa.Column("request_text", sa.Text(), nullable=False),
        sa.Column("specification", sa.JSON(), nullable=False),
        sa.Column("architecture", sa.JSON(), nullable=False),
        sa.Column("file_manifest", sa.JSON(), nullable=False),
        sa.Column("artifact_count", sa.Integer(), nullable=False),
        sa.Column("total_bytes", sa.Integer(), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("revision_metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["ai_execution_id"], ["ai_executions.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["builder_project_id"], ["builder_projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["job_run_id"], ["job_runs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "builder_project_id",
            "revision_number",
            name="uq_builder_revision_project_number",
        ),
        sa.UniqueConstraint(
            "tenant_id",
            "idempotency_key",
            name="uq_builder_revision_tenant_idempotency",
        ),
    )
    for column in (
        "tenant_id",
        "builder_project_id",
        "created_by_user_id",
        "job_run_id",
        "ai_execution_id",
        "idempotency_key",
        "status",
        "created_at",
    ):
        op.create_index(
            op.f(f"ix_builder_revisions_{column}"),
            "builder_revisions",
            [column],
            unique=False,
        )

    op.create_table(
        "builder_artifacts",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("builder_project_id", sa.String(length=36), nullable=False),
        sa.Column("builder_revision_id", sa.String(length=36), nullable=False),
        sa.Column("artifact_key", sa.String(length=120), nullable=False),
        sa.Column("artifact_type", sa.String(length=60), nullable=False),
        sa.Column("name", sa.String(length=240), nullable=False),
        sa.Column("storage_path", sa.String(length=1024), nullable=False),
        sa.Column("content_type", sa.String(length=120), nullable=False),
        sa.Column("byte_size", sa.Integer(), nullable=False),
        sa.Column("checksum", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("artifact_metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["builder_project_id"], ["builder_projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["builder_revision_id"], ["builder_revisions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "builder_revision_id",
            "artifact_key",
            name="uq_builder_artifact_revision_key",
        ),
    )
    for column in (
        "tenant_id",
        "builder_project_id",
        "builder_revision_id",
        "artifact_key",
        "artifact_type",
        "checksum",
        "status",
        "created_at",
    ):
        op.create_index(
            op.f(f"ix_builder_artifacts_{column}"),
            "builder_artifacts",
            [column],
            unique=False,
        )


def downgrade() -> None:
    for table, columns in (
        (
            "builder_artifacts",
            (
                "tenant_id",
                "builder_project_id",
                "builder_revision_id",
                "artifact_key",
                "artifact_type",
                "checksum",
                "status",
                "created_at",
            ),
        ),
        (
            "builder_revisions",
            (
                "tenant_id",
                "builder_project_id",
                "created_by_user_id",
                "job_run_id",
                "ai_execution_id",
                "idempotency_key",
                "status",
                "created_at",
            ),
        ),
        (
            "builder_projects",
            (
                "tenant_id",
                "linked_project_id",
                "created_by_user_id",
                "project_key",
                "builder_kind",
                "data_classification",
                "status",
                "created_at",
            ),
        ),
    ):
        for column in reversed(columns):
            op.drop_index(op.f(f"ix_{table}_{column}"), table_name=table)
        op.drop_table(table)
