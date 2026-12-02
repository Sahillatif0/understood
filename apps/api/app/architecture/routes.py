from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query
from sqlalchemy import select

from app.architecture.models import GraphNode
from app.architecture.query import GraphView, read_graph
from app.core.http import Database, fail
from app.repositories.routes import VERSION_PATH, get_version

router = APIRouter(prefix="/api/v1", tags=["architecture"])


@router.get(VERSION_PATH + "/graph")
@router.get(VERSION_PATH + "/dependencies")
def graph(
    repository_id: UUID,
    version_id: UUID,
    db: Database,
    focus: Annotated[str | None, Query(max_length=128)] = None,
    depth: Annotated[int, Query(ge=0, le=3)] = 1,
    limit: Annotated[int, Query(ge=1, le=250)] = 120,
) -> GraphView:
    get_version(db, repository_id, version_id)
    try:
        return read_graph(db, version_id, focus=focus, depth=depth, limit=limit)
    except LookupError as exc:
        raise fail(404, "node_not_found", "Graph node was not found.") from exc


@router.get(VERSION_PATH + "/symbols")
def symbols(
    repository_id: UUID,
    version_id: UUID,
    db: Database,
    path: Annotated[str | None, Query(max_length=1024)] = None,
    after: Annotated[str | None, Query(max_length=128)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
) -> list[dict]:
    get_version(db, repository_id, version_id)
    query = (
        select(GraphNode)
        .where(
            GraphNode.version_id == version_id, GraphNode.kind.in_(["class", "function", "method"])
        )
        .order_by(GraphNode.id)
        .limit(limit)
    )
    if path is not None:
        query = query.where(GraphNode.path == path)
    if after is not None:
        query = query.where(GraphNode.id > after)
    return [
        {
            "id": node.id,
            "kind": node.kind,
            "label": node.label,
            "path": node.path,
            "start_line": node.start_line,
            "end_line": node.end_line,
            "signature": node.signature,
            "parent_id": node.parent_id,
        }
        for node in db.scalars(query)
    ]
