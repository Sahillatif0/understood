"""Keep a reused snapshot's change summary on the indexing event."""

import sqlalchemy as sa
from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("ingestion_jobs", sa.Column("comparison", sa.JSON(), nullable=True))


def downgrade():
    op.drop_column("ingestion_jobs", "comparison")
