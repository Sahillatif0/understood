"""Bounded, source-derived changes between immutable indexed revisions."""

import ast
import difflib
from hashlib import sha256
from textwrap import dedent
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.architecture.models import GraphEdge, GraphNode
from app.intelligence.project_context import compile_project_context
from app.intelligence.repository_facts import build_repository_facts
from app.repositories.models import RepositoryVersion, SourceFile


def snapshot_inventory(
    db: Session,
    previous: UUID | None,
    current: UUID,
    worktree_changes: tuple[tuple[str, str, str | None], ...] = (),
    git_patches: dict | None = None,
    *,
    include_capability_paths: bool = False,
) -> dict:
    def read(version):
        if version is None:
            return {}, {}, set(), {}, {}
        files = {
            f.path: f
            for f in db.scalars(select(SourceFile).where(SourceFile.version_id == version))
        }
        nodes = list(db.scalars(select(GraphNode).where(GraphNode.version_id == version)))
        symbols = {}
        bodies = {}
        lines_by_path = {}
        for node in nodes:
            if (
                node.kind not in {"function", "method", "class"}
                or node.path not in files
                or not node.start_line
            ):
                continue
            if node.path not in lines_by_path:
                lines_by_path[node.path] = files[node.path].text.splitlines()
            lines = lines_by_path[node.path]
            body = "\n".join(lines[node.start_line - 1 : node.end_line])
            symbols[(node.path, node.label)] = sha256(body.encode()).hexdigest()
            if include_capability_paths and node.path.endswith(".py"):
                bodies[node.path, node.label] = body
        edges = {
            (e.kind, e.source, e.target, e.path, e.start_line, e.provenance)
            for e in db.scalars(select(GraphEdge).where(GraphEdge.version_id == version))
            if e.kind in {"calls", "imports", "reexports"}
        }
        return files, symbols, edges, {node.id: (node.path, node.label) for node in nodes}, bodies

    old, old_symbols, old_edges, old_nodes, old_bodies = read(previous)
    new, new_symbols, new_edges, new_nodes, new_bodies = read(current)
    modified_symbols = {
        key
        for key in new_symbols.keys() & old_symbols.keys()
        if new_symbols[key] != old_symbols[key]
    }
    for key in sorted(modified_symbols & old_bodies.keys() & new_bodies.keys()):
        try:
            if ast.dump(ast.parse(dedent(old_bodies[key]))) == ast.dump(
                ast.parse(dedent(new_bodies[key]))
            ):
                modified_symbols.remove(key)
        except (SyntaxError, ValueError, RecursionError):
            pass
    changed_symbols = modified_symbols | (new_symbols.keys() ^ old_symbols.keys())
    added = sorted(new.keys() - old.keys())
    removed = sorted(old.keys() - new.keys())
    modified = sorted(
        p for p in new.keys() & old.keys() if new[p].content_hash != old[p].content_hash
    )
    changed = sorted(set(added + removed + modified))
    diffs = {}
    for path in changed[:50]:
        before = old[path].text.splitlines(keepends=True) if path in old else []
        after = new[path].text.splitlines(keepends=True) if path in new else []
        diff = "".join(
            difflib.unified_diff(before, after, fromfile="a/" + path, tofile="b/" + path)
        )
        diffs[path] = {"text": diff[:5000], "truncated": len(diff) > 5000}

    def inspect(version, nodes, edges, other_edges):
        if version is None:
            return {"components": [], "capabilities": []}, {}, set()
        revision = db.get(RepositoryVersion, version)
        package = compile_project_context(db, revision.repository_id, version)
        facts = build_repository_facts(db, package)
        routes = {
            (fact.path, fact.method, fact.route): nodes.get(fact.symbol_id)
            for fact in facts.facts
            if fact.kind == "route" and fact.method and fact.route is not None
        }
        affected_components = [
            component
            for component in facts.components
            if set(component.member_files) & set(changed)
        ]
        changed_nodes = {
            node for node, (path, label) in nodes.items() if (path, label) in changed_symbols
        }
        equivalent_edges = {edge[:4] + edge[5:] for edge in other_edges}
        changed_nodes.update(
            node
            for edge in edges
            for node in edge[1:3]
            if not include_capability_paths or edge[:4] + edge[5:] not in equivalent_edges
        )
        changed_paths = set(changed)
        facts_by_id = {fact.id: fact for fact in facts.facts}
        matched_clients = {}
        if include_capability_paths:
            for relationship in facts.relationships:
                if relationship.kind != "http_match" or relationship.status not in {
                    "resolved",
                    "inferred",
                }:
                    continue
                request = facts_by_id.get(relationship.source_id)
                route = facts_by_id.get(relationship.target_id)
                if request and route and route.symbol_id and request.path in changed_paths:
                    matched_clients.setdefault(route.symbol_id, set()).add(request.path)

        def capability(item):
            result = {"id": item.id, "responsibility": item.responsibility}
            if include_capability_paths:
                result["paths"] = sorted(
                    {
                        nodes[node][0]
                        for node in changed_nodes.intersection(
                            item.entry_point_symbol_ids + item.related_symbol_ids
                        )
                        if node in nodes and nodes[node][0] in changed_paths
                    }
                    | {
                        path
                        for symbol in item.entry_point_symbol_ids
                        for path in matched_clients.get(symbol, ())
                    }
                )
                implementations = set(item.entry_point_symbol_ids + item.related_symbol_ids)
                result["symbols"] = [
                    list(value) for key, value in sorted(nodes.items()) if key in implementations
                ]
                result["routes"] = [
                    [fact.path, fact.method, fact.route]
                    for fact in facts.facts
                    if fact.kind == "route" and fact.symbol_id in item.entry_point_symbol_ids
                ]
            return result

        selected_routes = {nodes[node] for node in changed_nodes if node in nodes}
        return (
            {
                "components": [
                    {"id": item.id, "responsibility": item.responsibility}
                    for item in affected_components
                ],
                "capabilities": [
                    capability(item)
                    for item in facts.capabilities
                    if changed_nodes.intersection(
                        item.entry_point_symbol_ids + item.related_symbol_ids
                    )
                    or any(symbol in matched_clients for symbol in item.entry_point_symbol_ids)
                ],
            },
            routes,
            selected_routes,
        )

    before, old_routes, affected_before = inspect(
        previous, old_nodes, old_edges - new_edges, new_edges
    )
    after, new_routes, affected_after = inspect(
        current, new_nodes, new_edges - old_edges, old_edges
    )

    def serial(values):
        return [list(item) for item in sorted(values)]

    return {
        "previous_version_id": str(previous) if previous else None,
        "files": {
            "added": added,
            "modified": modified,
            "removed": removed,
            "renamed": [
                {"from": old_path, "to": path, "provenance": "git_status"}
                for status, path, old_path in worktree_changes
                if "R" in status and old_path in removed and path in added
            ],
        },
        "symbols": {
            "added": serial(new_symbols.keys() - old_symbols.keys()),
            "removed": serial(old_symbols.keys() - new_symbols.keys()),
            "modified": serial(modified_symbols),
        },
        "relationships": {
            "added": serial(new_edges - old_edges),
            "removed": serial(old_edges - new_edges),
        },
        "dependencies": {
            "added": serial({e for e in new_edges - old_edges if e[0] in {"imports", "reexports"}}),
            "removed": serial(
                {e for e in old_edges - new_edges if e[0] in {"imports", "reexports"}}
            ),
        },
        "routes": {
            "added": serial(new_routes.keys() - old_routes.keys()),
            "removed": serial(old_routes.keys() - new_routes.keys()),
            "modified": serial(
                route
                for route in new_routes.keys() & old_routes.keys()
                if new_routes[route] != old_routes[route]
                or new_routes[route] in affected_after
                or old_routes[route] in affected_before
            ),
        },
        "source_diffs": diffs,
        "git_patches": git_patches,
        "potentially_affected": {"before": before, "after": after},
        "limitations": [
            "Patches are bounded and cover eligible text source only.",
            "Affected components and capabilities are approximate source-derived candidates.",
            "Routes and handlers are limited to those recognized by the indexed Fact Layer.",
        ],
    }
