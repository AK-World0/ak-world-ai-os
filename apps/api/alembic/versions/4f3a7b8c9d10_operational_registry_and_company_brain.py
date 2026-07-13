"""operational registry and company brain

Revision ID: 4f3a7b8c9d10
Revises: 0662fc054dc8
Create Date: 2026-07-12 03:10:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "4f3a7b8c9d10"
down_revision: Union[str, None] = "0662fc054dc8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "ai_employees",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("agent_key", sa.String(length=120), nullable=False),
        sa.Column("display_name", sa.String(length=160), nullable=False),
        sa.Column("role_title", sa.String(length=180), nullable=False),
        sa.Column("department", sa.String(length=120), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("current_work", sa.Text(), nullable=False),
        sa.Column("skills", sa.JSON(), nullable=False),
        sa.Column("tasks_completed", sa.Integer(), nullable=False),
        sa.Column("success_rate", sa.Integer(), nullable=False),
        sa.Column("monthly_cost_cents", sa.Integer(), nullable=False),
        sa.Column("autonomy_level", sa.Integer(), nullable=False),
        sa.Column("permission_codes", sa.JSON(), nullable=False),
        sa.Column("brain_access", sa.JSON(), nullable=False),
        sa.Column("kpis", sa.JSON(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "agent_key", name="uq_ai_employee_tenant_key"),
    )
    op.create_index(op.f("ix_ai_employees_tenant_id"), "ai_employees", ["tenant_id"], unique=False)
    op.create_index(op.f("ix_ai_employees_department"), "ai_employees", ["department"], unique=False)
    op.create_index(op.f("ix_ai_employees_status"), "ai_employees", ["status"], unique=False)
    op.create_index(op.f("ix_ai_employees_is_active"), "ai_employees", ["is_active"], unique=False)
    op.create_index(op.f("ix_ai_employees_created_at"), "ai_employees", ["created_at"], unique=False)

    op.create_table(
        "projects",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("project_key", sa.String(length=120), nullable=False),
        sa.Column("name", sa.String(length=220), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("priority", sa.String(length=16), nullable=False),
        sa.Column("progress", sa.Integer(), nullable=False),
        sa.Column("owner_type", sa.String(length=32), nullable=False),
        sa.Column("owner_id", sa.String(length=120), nullable=True),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("project_metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "project_key", name="uq_project_tenant_key"),
    )
    op.create_index(op.f("ix_projects_tenant_id"), "projects", ["tenant_id"], unique=False)
    op.create_index(op.f("ix_projects_status"), "projects", ["status"], unique=False)
    op.create_index(op.f("ix_projects_priority"), "projects", ["priority"], unique=False)
    op.create_index(op.f("ix_projects_owner_id"), "projects", ["owner_id"], unique=False)
    op.create_index(op.f("ix_projects_due_at"), "projects", ["due_at"], unique=False)
    op.create_index(op.f("ix_projects_created_at"), "projects", ["created_at"], unique=False)

    op.create_table(
        "knowledge_sources",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=220), nullable=False),
        sa.Column("source_type", sa.String(length=80), nullable=False),
        sa.Column("domain", sa.String(length=120), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("ingestion_status", sa.String(length=32), nullable=False),
        sa.Column("access_scope", sa.String(length=160), nullable=False),
        sa.Column("sensitivity", sa.String(length=32), nullable=False),
        sa.Column("source_uri", sa.Text(), nullable=True),
        sa.Column("external_id", sa.String(length=180), nullable=True),
        sa.Column("checksum", sa.String(length=128), nullable=True),
        sa.Column("source_metadata", sa.JSON(), nullable=False),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_knowledge_sources_tenant_id"), "knowledge_sources", ["tenant_id"], unique=False)
    op.create_index(op.f("ix_knowledge_sources_source_type"), "knowledge_sources", ["source_type"], unique=False)
    op.create_index(op.f("ix_knowledge_sources_domain"), "knowledge_sources", ["domain"], unique=False)
    op.create_index(op.f("ix_knowledge_sources_status"), "knowledge_sources", ["status"], unique=False)
    op.create_index(op.f("ix_knowledge_sources_ingestion_status"), "knowledge_sources", ["ingestion_status"], unique=False)
    op.create_index(op.f("ix_knowledge_sources_sensitivity"), "knowledge_sources", ["sensitivity"], unique=False)
    op.create_index(op.f("ix_knowledge_sources_external_id"), "knowledge_sources", ["external_id"], unique=False)
    op.create_index(op.f("ix_knowledge_sources_last_synced_at"), "knowledge_sources", ["last_synced_at"], unique=False)
    op.create_index(op.f("ix_knowledge_sources_created_at"), "knowledge_sources", ["created_at"], unique=False)

    op.create_table(
        "work_tasks",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=True),
        sa.Column("title", sa.String(length=240), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("priority", sa.String(length=16), nullable=False),
        sa.Column("progress", sa.Integer(), nullable=False),
        sa.Column("assignee_type", sa.String(length=32), nullable=False),
        sa.Column("assignee_id", sa.String(length=120), nullable=True),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("labels", sa.JSON(), nullable=False),
        sa.Column("dependencies", sa.JSON(), nullable=False),
        sa.Column("task_metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_work_tasks_tenant_id"), "work_tasks", ["tenant_id"], unique=False)
    op.create_index(op.f("ix_work_tasks_project_id"), "work_tasks", ["project_id"], unique=False)
    op.create_index(op.f("ix_work_tasks_status"), "work_tasks", ["status"], unique=False)
    op.create_index(op.f("ix_work_tasks_priority"), "work_tasks", ["priority"], unique=False)
    op.create_index(op.f("ix_work_tasks_assignee_id"), "work_tasks", ["assignee_id"], unique=False)
    op.create_index(op.f("ix_work_tasks_due_at"), "work_tasks", ["due_at"], unique=False)
    op.create_index(op.f("ix_work_tasks_created_at"), "work_tasks", ["created_at"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_work_tasks_created_at"), table_name="work_tasks")
    op.drop_index(op.f("ix_work_tasks_due_at"), table_name="work_tasks")
    op.drop_index(op.f("ix_work_tasks_assignee_id"), table_name="work_tasks")
    op.drop_index(op.f("ix_work_tasks_priority"), table_name="work_tasks")
    op.drop_index(op.f("ix_work_tasks_status"), table_name="work_tasks")
    op.drop_index(op.f("ix_work_tasks_project_id"), table_name="work_tasks")
    op.drop_index(op.f("ix_work_tasks_tenant_id"), table_name="work_tasks")
    op.drop_table("work_tasks")

    op.drop_index(op.f("ix_knowledge_sources_created_at"), table_name="knowledge_sources")
    op.drop_index(op.f("ix_knowledge_sources_last_synced_at"), table_name="knowledge_sources")
    op.drop_index(op.f("ix_knowledge_sources_external_id"), table_name="knowledge_sources")
    op.drop_index(op.f("ix_knowledge_sources_sensitivity"), table_name="knowledge_sources")
    op.drop_index(op.f("ix_knowledge_sources_ingestion_status"), table_name="knowledge_sources")
    op.drop_index(op.f("ix_knowledge_sources_status"), table_name="knowledge_sources")
    op.drop_index(op.f("ix_knowledge_sources_domain"), table_name="knowledge_sources")
    op.drop_index(op.f("ix_knowledge_sources_source_type"), table_name="knowledge_sources")
    op.drop_index(op.f("ix_knowledge_sources_tenant_id"), table_name="knowledge_sources")
    op.drop_table("knowledge_sources")

    op.drop_index(op.f("ix_projects_created_at"), table_name="projects")
    op.drop_index(op.f("ix_projects_due_at"), table_name="projects")
    op.drop_index(op.f("ix_projects_owner_id"), table_name="projects")
    op.drop_index(op.f("ix_projects_priority"), table_name="projects")
    op.drop_index(op.f("ix_projects_status"), table_name="projects")
    op.drop_index(op.f("ix_projects_tenant_id"), table_name="projects")
    op.drop_table("projects")

    op.drop_index(op.f("ix_ai_employees_created_at"), table_name="ai_employees")
    op.drop_index(op.f("ix_ai_employees_is_active"), table_name="ai_employees")
    op.drop_index(op.f("ix_ai_employees_status"), table_name="ai_employees")
    op.drop_index(op.f("ix_ai_employees_department"), table_name="ai_employees")
    op.drop_index(op.f("ix_ai_employees_tenant_id"), table_name="ai_employees")
    op.drop_table("ai_employees")
