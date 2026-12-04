"""Repository-scoped persistence for reusable parser results."""

from uuid import UUID

from pydantic import TypeAdapter, ValidationError
from sqlalchemy import select, tuple_
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.architecture.models import FileAnalysisCache
from app.ingestion.models import Snapshot, WorkingTreeSnapshot
from app.parsing.contracts import FileAnalysis
from app.parsing.service import analyze_file

ANALYSIS_VERSION = "1"
_ADAPTER = TypeAdapter(FileAnalysis)


def cached_analyses(
    db: Session, repository_id: UUID, snapshot: Snapshot | WorkingTreeSnapshot
) -> tuple[dict[str, FileAnalysis], int]:
    """Reuse only same-repository, parser-version, path, language and content matches."""
    files = {item.path: item for item in snapshot.files}
    keys = [(item.path, item.content_hash, item.language.value) for item in files.values()]
    matches = {}
    for start in range(0, len(keys), 200):
        rows = db.scalars(
            select(FileAnalysisCache).where(
                FileAnalysisCache.repository_id == repository_id,
                FileAnalysisCache.analysis_version == ANALYSIS_VERSION,
                tuple_(
                    FileAnalysisCache.path,
                    FileAnalysisCache.content_hash,
                    FileAnalysisCache.language,
                ).in_(keys[start : start + 200]),
            )
        )
        matches.update({(item.path, item.content_hash, item.language): item for item in rows})
    result = {}
    writes = []
    reused = 0
    for path, source in files.items():
        entry = matches.get((path, source.content_hash, source.language.value))
        try:
            analysis = _ADAPTER.validate_python(entry.document) if entry else None
        except ValidationError:
            analysis = None
        if analysis and (analysis.path, analysis.content_hash) == (path, source.content_hash):
            reused += 1
        else:
            analysis = analyze_file(source)
            document = _ADAPTER.dump_python(analysis, mode="json")
            if entry:
                entry.document = document
            else:
                writes.append(
                    {
                        "repository_id": repository_id,
                        "path": path,
                        "content_hash": source.content_hash,
                        "language": source.language.value,
                        "analysis_version": ANALYSIS_VERSION,
                        "document": document,
                    }
                )
        result[path] = analysis
    if writes:
        dialect = db.get_bind().dialect.name
        if dialect not in {"postgresql", "sqlite"}:
            raise ValueError("Persistent analysis cache requires PostgreSQL or SQLite.")
        insert = pg_insert if dialect == "postgresql" else sqlite_insert
        for start in range(0, len(writes), 200):
            db.execute(
                insert(FileAnalysisCache)
                .values(writes[start : start + 200])
                .on_conflict_do_nothing()
            )
    return result, reused
