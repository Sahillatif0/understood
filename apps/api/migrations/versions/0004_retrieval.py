"""Store source chunks and optional embedding cache."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "code_chunks",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "file_id",
            sa.Uuid(),
            sa.ForeignKey("source_files.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("start_line", sa.Integer(), nullable=False),
        sa.Column("end_line", sa.Integer(), nullable=False),
        sa.Column("symbol", sa.Text()),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("search_text", sa.Text(), nullable=False),
        sa.Column(
            "search_vector",
            postgresql.TSVECTOR(),
            sa.Computed("to_tsvector('simple'::regconfig, search_text)", persisted=True),
            nullable=False,
        ),
        sa.UniqueConstraint("file_id", "start_line", name="uq_code_chunks_file_line"),
    )
    op.create_index(
        "ix_code_chunks_search_vector", "code_chunks", ["search_vector"], postgresql_using="gin"
    )
    op.create_table(
        "chunk_embeddings",
        sa.Column("content_hash", sa.String(64), primary_key=True),
        sa.Column("provider_key", sa.String(64), primary_key=True),
        sa.Column("vector", postgresql.ARRAY(sa.Float()), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("chunk_embeddings")
    op.drop_table("code_chunks")
