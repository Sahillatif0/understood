"""Represent worktree snapshots independently from committed revisions."""

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("repositories", sa.Column("local_path", sa.Text(), nullable=True))
    op.add_column(
        "repositories",
        sa.Column(
            "allow_remote_source", sa.Boolean(), nullable=False, server_default=sa.text("false")
        ),
    )
    op.add_column("repository_versions", sa.Column("snapshot_hash", sa.String(64), nullable=True))
    op.add_column("repository_versions", sa.Column("worktree_changes", sa.JSON(), nullable=True))
    op.drop_constraint("uq_repository_version_sha", "repository_versions", type_="unique")
    op.create_index(
        "uq_repository_git_revision",
        "repository_versions",
        ["repository_id", "commit_sha"],
        unique=True,
        postgresql_where=sa.text("snapshot_hash IS NULL"),
    )
    op.create_index(
        "uq_repository_worktree_snapshot",
        "repository_versions",
        ["repository_id", "snapshot_hash"],
        unique=True,
        postgresql_where=sa.text("snapshot_hash IS NOT NULL"),
    )


def downgrade() -> None:
    connection = op.get_bind()
    if connection.execute(
        sa.text("SELECT 1 FROM repository_versions WHERE snapshot_hash IS NOT NULL LIMIT 1")
    ).first():
        raise RuntimeError("Cannot remove working-tree snapshot metadata while snapshots exist.")
    op.drop_index("uq_repository_worktree_snapshot", table_name="repository_versions")
    op.drop_index("uq_repository_git_revision", table_name="repository_versions")
    op.create_unique_constraint(
        "uq_repository_version_sha", "repository_versions", ["repository_id", "commit_sha"]
    )
    op.drop_column("repository_versions", "worktree_changes")
    op.drop_column("repository_versions", "snapshot_hash")
    op.drop_column("repositories", "allow_remote_source")
    op.drop_column("repositories", "local_path")
