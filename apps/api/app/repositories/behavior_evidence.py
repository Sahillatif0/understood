"""Read-only comparison of evidence; never infer behavior from matching text."""

from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.architecture.models import GraphEdge, GraphNode
from app.repositories.models import SourceFile


class EvidenceRange(BaseModel):
    start_line: int
    end_line: int
    text: str


def evidence_range(lines: list[str], start: int, end: int) -> EvidenceRange | None:
    if not 1 <= start <= end <= len(lines):
        return None
    return EvidenceRange(start_line=start, end_line=end, text="\n".join(lines[start - 1 : end]))


def compare_evidence(
    baseline: EvidenceRange, target: list[str] | None
) -> tuple[str, EvidenceRange | None]:
    if target is None:
        return "missing_file", None

    # Delimit with newlines to match entire lines, not partial snippets. Require
    # uniqueness even when the first occurrence is still at the old line.
    haystack = "\n" + "\n".join(target) + "\n"
    needle = "\n" + baseline.text + "\n"
    match = haystack.find(needle)
    if match < 0:
        return "excerpt_changed", None
    if haystack.find(needle, match + 1) >= 0:
        return "ambiguous_excerpt", None
    start = haystack.count("\n", 0, match) + 1
    return "excerpt_unchanged", evidence_range(
        target, start, start + baseline.end_line - baseline.start_line
    )


def changed_dependencies(
    db: Session, baseline_id: UUID, target_id: UUID, path: str, *, limit: int = 20
) -> tuple[list[str], bool]:
    """Find direct file dependencies added, removed or edited since the baseline."""
    if baseline_id == target_id:
        return [], False
    paths = list(
        db.scalars(
            select(SourceFile.path)
            .select_from(GraphEdge)
            .join(
                GraphNode,
                and_(
                    GraphNode.version_id == GraphEdge.version_id, GraphNode.id == GraphEdge.target
                ),
            )
            .join(
                SourceFile,
                and_(
                    SourceFile.version_id == GraphNode.version_id, SourceFile.path == GraphNode.path
                ),
            )
            .where(
                GraphEdge.version_id.in_((baseline_id, target_id)),
                GraphEdge.path == path,
                GraphEdge.kind.in_(("imports", "reexports", "calls")),
                SourceFile.path != path,
            )
            .group_by(SourceFile.path)
            .having(
                or_(
                    func.count(SourceFile.version_id.distinct()) == 1,
                    func.count(SourceFile.content_hash.distinct()) > 1,
                )
            )
            .order_by(SourceFile.path)
            .limit(limit + 1)
        )
    )
    return paths[:limit], len(paths) > limit
