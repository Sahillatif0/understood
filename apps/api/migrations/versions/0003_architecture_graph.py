"""Persist version-pinned architecture nodes and evidence edges."""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "graph_nodes",
        sa.Column(
            "version_id",
            sa.Uuid(),
            sa.ForeignKey("repository_versions.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("kind", sa.String(24), nullable=False),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("path", sa.Text(), nullable=True),
        sa.Column("start_line", sa.Integer(), nullable=True),
        sa.Column("end_line", sa.Integer(), nullable=True),
        sa.Column("provenance", sa.String(16), nullable=False),
        sa.Column("signature", sa.Text(), nullable=True),
        sa.Column("parent_id", sa.String(64), nullable=True),
    )
    op.create_table(
        "graph_edges",
        sa.Column("version_id", sa.Uuid(), primary_key=True),
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("source", sa.String(64), nullable=False),
        sa.Column("target", sa.String(64), nullable=False),
        sa.Column("kind", sa.String(24), nullable=False),
        sa.Column("path", sa.Text(), nullable=False),
        sa.Column("start_line", sa.Integer(), nullable=False),
        sa.Column("end_line", sa.Integer(), nullable=False),
        sa.Column("provenance", sa.String(16), nullable=False),
        sa.ForeignKeyConstraint(
            ["version_id", "source"],
            ["graph_nodes.version_id", "graph_nodes.id"],
            name="fk_graph_edge_source",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["version_id", "target"],
            ["graph_nodes.version_id", "graph_nodes.id"],
            name="fk_graph_edge_target",
            ondelete="CASCADE",
        ),
    )
    op.create_index("ix_graph_edges_version_source", "graph_edges", ["version_id", "source"])
    op.create_index("ix_graph_edges_version_target", "graph_edges", ["version_id", "target"])


def downgrade() -> None:
    op.drop_table("graph_edges")
    op.drop_table("graph_nodes")
