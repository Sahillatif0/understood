"""Add normalized learning concepts and version-scoped evidence."""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "concepts",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("category", sa.String(64), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
    )
    op.create_table(
        "concept_prerequisites",
        sa.Column(
            "concept_id",
            sa.String(64),
            sa.ForeignKey("concepts.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "prerequisite_id",
            sa.String(64),
            sa.ForeignKey("concepts.id", ondelete="CASCADE"),
            primary_key=True,
        ),
    )
    op.create_table(
        "concept_evidence",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "version_id",
            sa.Uuid(),
            sa.ForeignKey("repository_versions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "concept_id",
            sa.String(64),
            sa.ForeignKey("concepts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("path", sa.Text(), nullable=False),
        sa.Column("start_line", sa.Integer(), nullable=False),
        sa.Column("end_line", sa.Integer(), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("detection_method", sa.String(32), nullable=False),
        sa.Column("confidence", sa.String(16), nullable=False),
        sa.Column("symbol_id", sa.String(64), nullable=True),
        sa.UniqueConstraint(
            "version_id",
            "concept_id",
            "path",
            "start_line",
            "end_line",
            name="uq_concept_evidence_location",
        ),
        sa.ForeignKeyConstraint(
            ["version_id", "symbol_id"],
            ["graph_nodes.version_id", "graph_nodes.id"],
            name="fk_concept_evidence_symbol",
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        "ix_concept_evidence_version_concept", "concept_evidence", ["version_id", "concept_id"]
    )


def downgrade() -> None:
    op.drop_table("concept_evidence")
    op.drop_table("concept_prerequisites")
    op.drop_table("concepts")
