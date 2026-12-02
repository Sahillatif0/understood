"""Normalize the concept foreign-key width for earlier local databases."""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in ("assessment_concepts", "concept_mastery"):
        op.alter_column(table, "concept_id", type_=sa.String(64))


def downgrade() -> None:
    # Migration 0006 already specifies the canonical width for fresh databases.
    pass
