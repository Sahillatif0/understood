"""Record indexing metrics for each refresh job."""

import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("ingestion_jobs", sa.Column("indexing_metrics", sa.JSON(), nullable=True))


def downgrade() -> None:
    if (
        op.get_bind()
        .execute(sa.text("SELECT 1 FROM ingestion_jobs WHERE indexing_metrics IS NOT NULL LIMIT 1"))
        .first()
    ):
        raise RuntimeError("Cannot remove recorded indexing metrics while they exist.")
    op.drop_column("ingestion_jobs", "indexing_metrics")
