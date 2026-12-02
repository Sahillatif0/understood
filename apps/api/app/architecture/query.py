from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.architecture.indexing import Edge, Node
from app.architecture.models import GraphEdge, GraphNode


@dataclass(frozen=True, slots=True)
class GraphView:
    nodes: tuple[Node, ...]
    edges: tuple[Edge, ...]
    truncated: bool


def read_graph(
    session: Session,
    version_id: UUID,
    *,
    focus: str | None = None,
    depth: int = 1,
    limit: int = 120,
) -> GraphView:
    if not 1 <= limit <= 250 or not 0 <= depth <= 3:
        raise ValueError("Graph limits must be 1–250 nodes and 0–3 hops.")
    node_query = select(GraphNode).where(GraphNode.version_id == version_id)
    edge_query = select(GraphEdge).where(GraphEdge.version_id == version_id)
    edge_limit = min(1_000, limit * 5)
    truncated = False
    if focus is None:
        rows = list(
            session.scalars(
                node_query.where(GraphNode.kind.in_(("file", "framework", "module")))
                .order_by(GraphNode.kind, GraphNode.label, GraphNode.id)
                .limit(limit + 1)
            )
        )
        truncated = len(rows) > limit
        rows = rows[:limit]
        selected = {row.id for row in rows}
    else:
        origin = session.get(GraphNode, (version_id, focus))
        if origin is None:
            raise LookupError("Graph node was not found in this version.")
        selected = {origin.id}
        frontier = selected
        for _ in range(depth):
            if not frontier:
                break
            links = list(
                session.scalars(
                    edge_query.where(
                        or_(GraphEdge.source.in_(frontier), GraphEdge.target.in_(frontier))
                    )
                    .order_by(GraphEdge.id)
                    .limit(edge_limit + 1)
                )
            )
            truncated |= len(links) > edge_limit
            candidates = dict.fromkeys(
                endpoint
                for link in links[:edge_limit]
                for endpoint in (link.source, link.target)
                if endpoint not in selected
            )
            remaining = limit - len(selected)
            frontier = set(list(candidates)[:remaining])
            truncated |= len(candidates) > remaining
            selected = selected | frontier
        rows = list(
            session.scalars(
                node_query.where(GraphNode.id.in_(selected)).order_by(
                    GraphNode.kind, GraphNode.label, GraphNode.id
                )
            )
        )

    links = list(
        session.scalars(
            edge_query.where(GraphEdge.source.in_(selected), GraphEdge.target.in_(selected))
            .order_by(GraphEdge.id)
            .limit(edge_limit + 1)
        )
    )
    return GraphView(
        tuple(
            Node(
                row.id,
                row.kind,
                row.label,
                row.path,
                row.start_line,
                row.end_line,
                row.provenance,
                row.signature,
                row.parent_id,
            )
            for row in rows
        ),
        tuple(
            Edge(
                link.id,
                link.source,
                link.target,
                link.kind,
                link.path,
                link.start_line,
                link.end_line,
                link.provenance,
            )
            for link in links[:edge_limit]
        ),
        truncated or len(links) > edge_limit,
    )
