"""prompt template persistence

Revision ID: 5d6e7f8091a2
Revises: 4c5d6e7f8091
Create Date: 2026-07-18
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "5d6e7f8091a2"
down_revision: Union[str, None] = "4c5d6e7f8091"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "prompt_templates",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("template_key", sa.String(length=120), nullable=False),
        sa.Column("title", sa.String(length=220), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("category", sa.String(length=40), nullable=False),
        sa.Column("industry", sa.String(length=80), nullable=False),
        sa.Column("difficulty", sa.String(length=32), nullable=False),
        sa.Column("variables", sa.JSON(), nullable=False),
        sa.Column("prompt", sa.Text(), nullable=False),
        sa.Column("access_tier", sa.String(length=40), nullable=False),
        sa.Column("is_builtin", sa.Boolean(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("prompt_metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "template_key", name="uq_prompt_template_tenant_key"),
    )
    for column in ("tenant_id", "category", "industry", "difficulty", "is_builtin", "is_active", "created_by_user_id", "created_at", "updated_at"):
        op.create_index(op.f(f"ix_prompt_templates_{column}"), "prompt_templates", [column], unique=False)


def downgrade() -> None:
    for column in reversed(("tenant_id", "category", "industry", "difficulty", "is_builtin", "is_active", "created_by_user_id", "created_at", "updated_at")):
        op.drop_index(op.f(f"ix_prompt_templates_{column}"), table_name="prompt_templates")
    op.drop_table("prompt_templates")
