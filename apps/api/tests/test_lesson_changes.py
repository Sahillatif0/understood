from uuid import uuid4

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.repositories.models import SourceFile
from app.retrieval.lesson_changes import LessonComparison, Span, compare_lesson


def test_saved_evidence_ignores_unrelated_edits_and_never_follows_renames():
    engine = create_engine("sqlite://")
    SourceFile.__table__.create(engine)
    old, new = uuid4(), uuid4()
    with Session(engine) as db:
        for version, path, text in (
            (old, "a.py", "first\nlimit = 4\nlast"),
            (new, "a.py", "first\nlimit = 5\nlast"),
            (old, "b.py", "first\nsame"),
            (new, "b.py", "added\nfirst\nsame"),
            (old, "c.py", "first\ngone"),
            (new, "renamed.py", "first\ngone"),
        ):
            db.add(
                SourceFile(
                    version_id=version,
                    path=path,
                    language="python",
                    text=text,
                    content_hash="a" * 64,
                )
            )
        db.flush()
        spans = [Span(path=p, start_line=2, end_line=2) for p in ("a.py", "b.py", "c.py")]
        changes = compare_lesson(db, new, LessonComparison(original=old, spans=spans))
        assert [item["status"] for item in changes] == ["changed", "missing"]
        assert changes[0]["before"] == "limit = 4"
        assert changes[0]["current"] == "limit = 5"
