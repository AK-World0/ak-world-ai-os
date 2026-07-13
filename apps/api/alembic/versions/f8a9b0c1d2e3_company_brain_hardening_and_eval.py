"""Company Brain storage, malware, access policies, embeddings foundation and retrieval evaluation

Revision ID: f8a9b0c1d2e3
Revises: e7f8a9b0c1d2
"""
from alembic import op
import sqlalchemy as sa

revision = "f8a9b0c1d2e3"
down_revision = "e7f8a9b0c1d2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("knowledge_sources", sa.Column("access_policy", sa.JSON(), nullable=False, server_default=sa.text("'{}'")))

    op.add_column("knowledge_chunks", sa.Column("embedding_status", sa.String(length=32), nullable=False, server_default="disabled"))
    op.add_column("knowledge_chunks", sa.Column("embedding_provider", sa.String(length=80), nullable=True))
    op.add_column("knowledge_chunks", sa.Column("embedding_model", sa.String(length=160), nullable=True))
    op.add_column("knowledge_chunks", sa.Column("embedding_dimensions", sa.Integer(), nullable=True))
    op.add_column("knowledge_chunks", sa.Column("embedding_vector", sa.JSON(), nullable=True))
    op.add_column("knowledge_chunks", sa.Column("embedding_updated_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_knowledge_chunks_embedding_status", "knowledge_chunks", ["embedding_status"])
    op.create_index("ix_knowledge_chunks_embedding_updated_at", "knowledge_chunks", ["embedding_updated_at"])

    op.create_table(
        "knowledge_evaluation_cases",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(length=220), nullable=False),
        sa.Column("query", sa.Text(), nullable=False),
        sa.Column("expected_source_id", sa.String(length=36), sa.ForeignKey("knowledge_sources.id", ondelete="SET NULL"), nullable=True),
        sa.Column("expected_document_id", sa.String(length=36), sa.ForeignKey("knowledge_documents.id", ondelete="SET NULL"), nullable=True),
        sa.Column("expected_terms", sa.JSON(), nullable=False),
        sa.Column("role_code", sa.String(length=80), nullable=False),
        sa.Column("permission_codes", sa.JSON(), nullable=False),
        sa.Column("top_k", sa.Integer(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("case_metadata", sa.JSON(), nullable=False),
        sa.Column("created_by_user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    for column in ["tenant_id", "expected_source_id", "expected_document_id", "enabled", "created_by_user_id", "created_at"]:
        op.create_index(f"ix_knowledge_evaluation_cases_{column}", "knowledge_evaluation_cases", [column])

    op.create_table(
        "knowledge_evaluation_runs",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("triggered_by_user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("retrieval_method", sa.String(length=80), nullable=False),
        sa.Column("case_count", sa.Integer(), nullable=False),
        sa.Column("passed_count", sa.Integer(), nullable=False),
        sa.Column("recall_at_k_millis", sa.Integer(), nullable=False),
        sa.Column("mrr_millis", sa.Integer(), nullable=False),
        sa.Column("run_metadata", sa.JSON(), nullable=False),
        sa.Column("results", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    for column in ["tenant_id", "triggered_by_user_id", "created_at"]:
        op.create_index(f"ix_knowledge_evaluation_runs_{column}", "knowledge_evaluation_runs", [column])


def downgrade() -> None:
    op.drop_table("knowledge_evaluation_runs")
    op.drop_table("knowledge_evaluation_cases")
    op.drop_index("ix_knowledge_chunks_embedding_updated_at", table_name="knowledge_chunks")
    op.drop_index("ix_knowledge_chunks_embedding_status", table_name="knowledge_chunks")
    op.drop_column("knowledge_chunks", "embedding_updated_at")
    op.drop_column("knowledge_chunks", "embedding_vector")
    op.drop_column("knowledge_chunks", "embedding_dimensions")
    op.drop_column("knowledge_chunks", "embedding_model")
    op.drop_column("knowledge_chunks", "embedding_provider")
    op.drop_column("knowledge_chunks", "embedding_status")
    op.drop_column("knowledge_sources", "access_policy")
