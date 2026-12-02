import os

import pytest
from sqlalchemy import func, select

from app.core.database import get_session_factory
from app.repositories.models import Repository, RepositoryVersion, SourceFile, Workspace


@pytest.mark.skipif(
    not os.getenv("UNDERSTOOD_TEST_DATABASE"), reason="requires migrated PostgreSQL"
)
def test_repository_deletion_cascades_to_source() -> None:
    with get_session_factory()() as session:
        workspace = Workspace(slug="integration-test")
        session.add(workspace)
        session.flush()
        repository = Repository(
            workspace_id=workspace.id,
            source_kind="github",
            source_key="example/fixture",
            name="fixture",
        )
        session.add(repository)
        session.flush()
        version = RepositoryVersion(repository_id=repository.id, commit_sha="a" * 40)
        session.add(version)
        session.flush()
        file = SourceFile(
            version_id=version.id,
            path="main.py",
            language="python",
            content_hash="b" * 64,
            text="print('hello')",
        )
        session.add(file)
        session.flush()
        assert session.scalar(select(SourceFile.text).where(SourceFile.id == file.id)) == file.text

        session.delete(repository)
        session.flush()
        assert (
            session.scalar(
                select(func.count())
                .select_from(SourceFile)
                .where(SourceFile.version_id == version.id)
            )
            == 0
        )
