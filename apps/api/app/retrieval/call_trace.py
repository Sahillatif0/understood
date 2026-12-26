"""Bounded static call exploration from a cited source span."""

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, aliased

from app.architecture.models import GraphEdge, GraphNode


class CallOrigin(BaseModel):
    model_config = ConfigDict(extra="forbid")
    path: str = Field(min_length=1, max_length=1024)
    start_line: int = Field(ge=1, le=1_000_000_000)
    end_line: int = Field(ge=1, le=1_000_000_000)


class CallStep(BaseModel):
    hop: int
    caller: str
    path: str
    line: int
    callee: str
    target_path: str
    target_line: int
    inferred: bool


def trace_calls(db: Session, version_id: UUID, origin: CallOrigin) -> list[CallStep]:
    """Follow resolved targets only. Never execute project code or call a provider."""
    caller = aliased(GraphNode)
    steps = []
    visited: set[str] = set()
    frontier: set[str] = set()
    for hop in range(1, 5):
        edges = (
            select(GraphEdge, GraphNode, caller.label)
            .join_from(
                GraphEdge,
                caller,
                (caller.version_id == GraphEdge.version_id) & (caller.id == GraphEdge.source),
            )
            .join_from(
                GraphEdge,
                GraphNode,
                (GraphNode.version_id == GraphEdge.version_id) & (GraphNode.id == GraphEdge.target),
            )
            .where(
                GraphEdge.version_id == version_id,
                GraphEdge.kind == "calls",
                GraphEdge.provenance.in_(("verified", "inferred")),
                GraphEdge.path.is_not(None),
                GraphEdge.start_line > 0,
                GraphNode.kind.in_(("function", "method")),
                GraphNode.path.is_not(None),
                GraphNode.start_line > 0,
            )
        )
        if hop == 1:
            edges = edges.where(
                GraphEdge.path == origin.path,
                GraphEdge.start_line.between(origin.start_line, origin.end_line),
            )
        else:
            edges = edges.where(GraphEdge.source.in_(frontier))
        rows = db.execute(
            edges.order_by(GraphEdge.path, GraphEdge.start_line, GraphEdge.id).limit(
                12 - len(steps)
            )
        ).all()
        if not rows:
            break
        frontier = set()
        for edge, target, label in rows:
            steps.append(
                CallStep(
                    hop=hop,
                    caller=label,
                    path=edge.path,
                    line=edge.start_line,
                    callee=target.label,
                    target_path=target.path,
                    target_line=target.start_line,
                    inferred=edge.provenance == "inferred",
                )
            )
            visited.add(edge.source)
            frontier.add(target.id)
        frontier.difference_update(visited)
        visited.update(frontier)
        if len(steps) == 12 or not frontier:
            break
    return steps
