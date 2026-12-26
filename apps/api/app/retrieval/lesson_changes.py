"""Compare cited spans within two authorized repository snapshots."""

from uuid import UUID

from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select

from app.repositories.models import SourceFile


class Span(BaseModel):
    path: str = Field(min_length=1, max_length=1024)
    start_line: int = Field(ge=1)
    end_line: int = Field(ge=1)

    @model_validator(mode="after")
    def valid_range(self):
        if self.end_line < self.start_line:
            raise ValueError("Invalid source range")
        return self


class LessonComparison(BaseModel):
    original: UUID
    spans: list[Span] = Field(min_length=1, max_length=40)


def compare_lesson(db, current: UUID, request: LessonComparison) -> list[dict]:
    paths = {span.path for span in request.spans}
    files = {
        (version, path): text.splitlines()
        for version, path, text in db.execute(
            select(SourceFile.version_id, SourceFile.path, SourceFile.text).where(
                SourceFile.version_id.in_([request.original, current]), SourceFile.path.in_(paths)
            )
        )
    }
    changes = []
    for span in request.spans:
        before = files.get((request.original, span.path), [])
        after = files.get((current, span.path))
        start, end = span.start_line - 1, span.end_line
        if end > len(before):
            changes.append({**span.model_dump(), "status": "unavailable"})
            continue
        old = before[start:end]
        if after is not None:
            if after[start:end] == old:
                continue
            # An unrelated insertion may move a uniquely identifiable span.
            needle = "\n" + "\n".join(old) + "\n"

            if _unique(before, needle) and _unique(after, needle):
                continue
        changes.append(
            {
                **span.model_dump(),
                "status": "missing" if after is None else "changed",
                "before": "\n".join(old)[:2000],
                "current": "\n".join(after[start:end])[:2000] if after else "",
            }
        )
    return changes


def _unique(lines: list[str], needle: str) -> bool:
    body = "\n" + "\n".join(lines) + "\n"
    first = body.find(needle)
    return first >= 0 and first == body.rfind(needle)
