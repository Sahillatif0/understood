from uuid import uuid4

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.experience import routes
from app.repositories.models import SourceFile


def test_areas_only_include_source_in_selected_revision(monkeypatch):
    engine = create_engine("sqlite://")
    SourceFile.__table__.create(engine)
    version, other = uuid4(), uuid4()
    repository = uuid4()
    checked = []
    monkeypatch.setattr(routes, "get_version", lambda db, repo, rev: checked.append((repo, rev)))
    with Session(engine) as db:
        for rev, path in [
            (version, "frontend/citizen/app.tsx"),
            (version, "frontend/staff/review.tsx"),
            (version, "frontend/tests/fake.tsx"),
            (version, "frontend/readme.md"),
            (other, "private/other.tsx"),
        ]:
            db.add(SourceFile(version_id=rev, path=path, language="tsx", content_hash="x", text=""))
        db.flush()
        result = routes.intelligence_areas(repository, version, db)
    areas = {item["path"]: item["files"] for item in result["areas"]}
    assert checked == [(repository, version)]
    assert areas == {"frontend": 2, "frontend/citizen": 1, "frontend/staff": 1}
    assert not result["truncated"]
