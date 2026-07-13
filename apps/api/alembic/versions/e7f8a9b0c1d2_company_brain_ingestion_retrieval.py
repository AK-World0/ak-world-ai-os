"""Company Brain secure ingestion, chunks, retrieval and citations

Revision ID: e7f8a9b0c1d2
Revises: d6e7f8a9b0c1
"""
from alembic import op
import sqlalchemy as sa

revision = "e7f8a9b0c1d2"
down_revision = "d6e7f8a9b0c1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "knowledge_documents",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_id", sa.String(length=36), sa.ForeignKey("knowledge_sources.id", ondelete="CASCADE"), nullable=False),
        sa.Column("uploaded_by_user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("original_filename", sa.String(length=260), nullable=False),
        sa.Column("stored_filename", sa.String(length=260), nullable=False),
        sa.Column("media_type", sa.String(length=160), nullable=False),
        sa.Column("extension", sa.String(length=20), nullable=False),
        sa.Column("byte_size", sa.Integer(), nullable=False),
        sa.Column("checksum", sa.String(length=64), nullable=False),
        sa.Column("storage_path", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("extraction_method", sa.String(length=80), nullable=True),
        sa.Column("extracted_characters", sa.Integer(), nullable=False),
        sa.Column("chunk_count", sa.Integer(), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("document_metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tenant_id", "checksum", name="uq_knowledge_documents_tenant_checksum"),
    )
    for column in ["tenant_id", "source_id", "uploaded_by_user_id", "extension", "checksum", "status", "created_at", "processed_at"]:
        op.create_index(f"ix_knowledge_documents_{column}", "knowledge_documents", [column])

    op.create_table(
        "knowledge_chunks",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_id", sa.String(length=36), sa.ForeignKey("knowledge_sources.id", ondelete="CASCADE"), nullable=False),
        sa.Column("document_id", sa.String(length=36), sa.ForeignKey("knowledge_documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("token_estimate", sa.Integer(), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=True),
        sa.Column("section_title", sa.String(length=280), nullable=True),
        sa.Column("chunk_metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("document_id", "ordinal", name="uq_knowledge_chunks_document_ordinal"),
    )
    for column in ["tenant_id", "source_id", "document_id", "content_hash", "page_number", "created_at"]:
        op.create_index(f"ix_knowledge_chunks_{column}", "knowledge_chunks", [column])

    op.create_table(
        "knowledge_retrievals",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("requested_by_user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("query_hash", sa.String(length=64), nullable=False),
        sa.Column("query_preview", sa.String(length=260), nullable=False),
        sa.Column("purpose", sa.String(length=180), nullable=False),
        sa.Column("result_count", sa.Integer(), nullable=False),
        sa.Column("retrieval_method", sa.String(length=80), nullable=False),
        sa.Column("retrieval_metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    for column in ["tenant_id", "requested_by_user_id", "query_hash", "created_at"]:
        op.create_index(f"ix_knowledge_retrievals_{column}", "knowledge_retrievals", [column])

    op.create_table(
        "knowledge_citations",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("retrieval_id", sa.String(length=36), sa.ForeignKey("knowledge_retrievals.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_id", sa.String(length=36), sa.ForeignKey("knowledge_sources.id", ondelete="CASCADE"), nullable=False),
        sa.Column("document_id", sa.String(length=36), sa.ForeignKey("knowledge_documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("chunk_id", sa.String(length=36), sa.ForeignKey("knowledge_chunks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.Column("score_millis", sa.Integer(), nullable=False),
        sa.Column("excerpt", sa.Text(), nullable=False),
        sa.Column("citation_metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("retrieval_id", "rank", name="uq_knowledge_citations_retrieval_rank"),
    )
    for column in ["tenant_id", "retrieval_id", "source_id", "document_id", "chunk_id", "created_at"]:
        op.create_index(f"ix_knowledge_citations_{column}", "knowledge_citations", [column])


def downgrade() -> None:
    op.drop_table("knowledge_citations")
    op.drop_table("knowledge_retrievals")
    op.drop_table("knowledge_chunks")
    op.drop_table("knowledge_documents")
