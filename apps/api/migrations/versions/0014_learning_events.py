"""Persist contextual learning observations and responses."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "concepts", sa.Column("aliases", postgresql.JSONB(), server_default="[]", nullable=False)
    )
    op.create_table(
        "learning_events",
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
        sa.Column("kind", sa.String(24), nullable=False),
        sa.Column("details", postgresql.JSONB(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index(
        "ix_learning_events_version_concept", "learning_events", ["version_id", "concept_id"]
    )
    op.create_index(
        "uq_learning_explored",
        "learning_events",
        ["version_id", "concept_id"],
        unique=True,
        postgresql_where=sa.text("kind = 'explored'"),
    )


def downgrade():
    op.drop_table("learning_events")
    op.drop_column("concepts", "aliases")
