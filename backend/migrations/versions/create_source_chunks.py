"""RAG index: page-aware chunks of source PDFs with pgvector embeddings."""

from alembic import op
import sqlalchemy as sa


revision = "create_source_chunks"
down_revision = "create_source_documents"
branch_labels = None
depends_on = None

EMBEDDING_DIM = 768


def upgrade():
    postgres = op.get_context().dialect.name == "postgresql"
    if postgres:
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")
        from pgvector.sqlalchemy import Vector
        embedding_type = Vector(EMBEDDING_DIM)
    else:
        embedding_type = sa.JSON()
    op.create_table(
        "source_chunks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("source_id", sa.Integer(),
                  sa.ForeignKey("source_documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("page", sa.Integer(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("embedding", embedding_type, nullable=False),
        sa.UniqueConstraint("source_id", "page", "number", name="uq_source_chunk_position"),
    )
    op.create_index("ix_source_chunks_source_id", "source_chunks", ["source_id"])
    if postgres:
        op.execute(
            "CREATE INDEX ix_source_chunks_embedding ON source_chunks "
            "USING hnsw (embedding vector_cosine_ops)"
        )
        op.execute("ALTER TABLE source_chunks ENABLE ROW LEVEL SECURITY")


def downgrade():
    op.drop_table("source_chunks")
