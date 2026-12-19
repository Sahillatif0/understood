from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

from app.repositories.models import IngestionJob, Repository, RepositoryVersion, Workspace
from app.repositories.routes import repositories


def test_listing_batches_job_and_publication_even_after_failure():
    engine = create_engine("sqlite://")
    for model in (Workspace, Repository, RepositoryVersion, IngestionJob):
        model.__table__.create(engine)
    with Session(engine) as db:
        workspace = uuid4()
        db.add(Workspace(id=workspace, slug="local"))
        now = datetime.now(UTC)
        expected = {}
        for i in range(8):
            repo = uuid4()
            db.add(
                Repository(
                    id=repo,
                    workspace_id=workspace,
                    name=str(i),
                    source_kind="local",
                    source_key=f"local:{i}",
                )
            )
            first, second = uuid4(), uuid4()
            for j, version in enumerate([first, second]):
                db.add(
                    RepositoryVersion(
                        id=version,
                        repository_id=repo,
                        commit_sha=str(j) * 40,
                        published_at=now + timedelta(seconds=j),
                    )
                )
            for j, version in enumerate([first, second, first, None]):
                db.add(
                    IngestionJob(
                        repository_id=repo,
                        version_id=version,
                        status="succeeded" if version else "failed",
                        created_at=now + timedelta(seconds=j),
                        updated_at=now + timedelta(seconds=j),
                    )
                )
            expected[repo] = first
        db.commit()
        statements = []
        event.listen(engine, "before_cursor_execute", lambda *args: statements.append(args[2]))
        page = repositories(db, limit=5)
        assert len(statements) == 1
        remainder = repositories(db, limit=5, after=page[-1].id)
        assert len(statements) == 2
        assert len(page) == 5 and len(remainder) == 3
        assert {r.id: r.latest_version.id for r in page + remainder} == expected
        assert all(r.latest_job.status == "failed" for r in page + remainder)
