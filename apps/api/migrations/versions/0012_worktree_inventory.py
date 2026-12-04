"""Persist deterministic local snapshot differences and indexing metrics."""

import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("repository_versions", sa.Column("change_inventory", sa.JSON(), nullable=True))
    op.add_column("repository_versions", sa.Column("indexing_metrics", sa.JSON(), nullable=True))


def downgrade() -> None:
    connection = op.get_bind()
    if connection.execute(
        sa.text(
            "SELECT 1 FROM repository_versions WHERE change_inventory IS NOT NULL "
            "OR indexing_metrics IS NOT NULL LIMIT 1"
        )
    ).first():
        raise RuntimeError("Cannot remove local indexing records while they exist.")
    op.drop_column("repository_versions", "indexing_metrics")
    op.drop_column("repository_versions", "change_inventory")
