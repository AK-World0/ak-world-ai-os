"""workforce departments and handoffs

Revision ID: 8b6c7d9e0f12
Revises: 4f3a7b8c9d10
Create Date: 2026-07-12 04:40:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "8b6c7d9e0f12"
down_revision: Union[str, None] = "4f3a7b8c9d10"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "departments",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("department_key", sa.String(length=120), nullable=False),
        sa.Column("name", sa.String(length=180), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("goal", sa.Text(), nullable=False),
        sa.Column("focus", sa.Text(), nullable=False),
        sa.Column("manager_type", sa.String(length=32), nullable=False),
        sa.Column("manager_id", sa.String(length=120), nullable=True),
        sa.Column("performance", sa.Integer(), nullable=False),
        sa.Column("monthly_budget_cents", sa.Integer(), nullable=False),
        sa.Column("max_autonomy_level", sa.Integer(), nullable=False),
        sa.Column("department_metadata", sa.JSON(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "department_key", name="uq_department_tenant_key"),
    )
    for column in ["tenant_id", "status", "manager_id", "is_active", "created_at"]:
        op.create_index(op.f(f"ix_departments_{column}"), "departments", [column], unique=False)

    with op.batch_alter_table("ai_employees") as batch_op:
        batch_op.add_column(sa.Column("department_id", sa.String(length=36), nullable=True))
        batch_op.create_foreign_key(
            "fk_ai_employees_department_id_departments",
            "departments",
            ["department_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index(op.f("ix_ai_employees_department_id"), ["department_id"], unique=False)

    op.create_table(
        "human_employees",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("department_id", sa.String(length=36), nullable=True),
        sa.Column("membership_id", sa.String(length=36), nullable=True),
        sa.Column("employee_key", sa.String(length=120), nullable=False),
        sa.Column("display_name", sa.String(length=160), nullable=False),
        sa.Column("role_title", sa.String(length=180), nullable=False),
        sa.Column("contact_email", sa.String(length=320), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("workload_percent", sa.Integer(), nullable=False),
        sa.Column("current_work", sa.Text(), nullable=False),
        sa.Column("skills", sa.JSON(), nullable=False),
        sa.Column("permission_codes", sa.JSON(), nullable=False),
        sa.Column("employee_metadata", sa.JSON(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["department_id"], ["departments.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["membership_id"], ["memberships.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "employee_key", name="uq_human_employee_tenant_key"),
    )
    for column in [
        "tenant_id",
        "department_id",
        "membership_id",
        "contact_email",
        "status",
        "is_active",
        "created_at",
    ]:
        op.create_index(op.f(f"ix_human_employees_{column}"), "human_employees", [column], unique=False)

    op.create_table(
        "organization_relations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("parent_type", sa.String(length=32), nullable=False),
        sa.Column("parent_id", sa.String(length=120), nullable=False),
        sa.Column("child_type", sa.String(length=32), nullable=False),
        sa.Column("child_id", sa.String(length=120), nullable=False),
        sa.Column("relation_type", sa.String(length=32), nullable=False),
        sa.Column("relation_metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "tenant_id",
            "parent_type",
            "parent_id",
            "child_type",
            "child_id",
            "relation_type",
            name="uq_org_relation_identity",
        ),
    )
    for column in [
        "tenant_id",
        "parent_type",
        "parent_id",
        "child_type",
        "child_id",
        "relation_type",
        "created_at",
    ]:
        op.create_index(op.f(f"ix_organization_relations_{column}"), "organization_relations", [column], unique=False)

    op.create_table(
        "work_handoffs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("department_id", sa.String(length=36), nullable=True),
        sa.Column("task_id", sa.String(length=36), nullable=True),
        sa.Column("from_type", sa.String(length=32), nullable=False),
        sa.Column("from_id", sa.String(length=120), nullable=False),
        sa.Column("to_type", sa.String(length=32), nullable=False),
        sa.Column("to_id", sa.String(length=120), nullable=False),
        sa.Column("priority", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=240), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("required_action", sa.Text(), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("handoff_metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["department_id"], ["departments.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["task_id"], ["work_tasks.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    for column in [
        "tenant_id",
        "department_id",
        "task_id",
        "from_type",
        "from_id",
        "to_type",
        "to_id",
        "priority",
        "status",
        "due_at",
        "created_at",
    ]:
        op.create_index(op.f(f"ix_work_handoffs_{column}"), "work_handoffs", [column], unique=False)


def downgrade() -> None:
    for column in [
        "created_at",
        "due_at",
        "status",
        "priority",
        "to_id",
        "to_type",
        "from_id",
        "from_type",
        "task_id",
        "department_id",
        "tenant_id",
    ]:
        op.drop_index(op.f(f"ix_work_handoffs_{column}"), table_name="work_handoffs")
    op.drop_table("work_handoffs")

    for column in [
        "created_at",
        "relation_type",
        "child_id",
        "child_type",
        "parent_id",
        "parent_type",
        "tenant_id",
    ]:
        op.drop_index(op.f(f"ix_organization_relations_{column}"), table_name="organization_relations")
    op.drop_table("organization_relations")

    for column in [
        "created_at",
        "is_active",
        "status",
        "contact_email",
        "membership_id",
        "department_id",
        "tenant_id",
    ]:
        op.drop_index(op.f(f"ix_human_employees_{column}"), table_name="human_employees")
    op.drop_table("human_employees")

    with op.batch_alter_table("ai_employees") as batch_op:
        batch_op.drop_index(op.f("ix_ai_employees_department_id"))
        batch_op.drop_constraint("fk_ai_employees_department_id_departments", type_="foreignkey")
        batch_op.drop_column("department_id")

    for column in ["created_at", "is_active", "manager_id", "status", "tenant_id"]:
        op.drop_index(op.f(f"ix_departments_{column}"), table_name="departments")
    op.drop_table("departments")
