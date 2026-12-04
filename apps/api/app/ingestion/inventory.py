"""Bounded, source-derived changes between immutable indexed revisions."""

import difflib
import re
from hashlib import sha256
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.architecture.models import GraphEdge, GraphNode
from app.repositories.models import RepositoryVersion, SourceFile

ROUTE = re.compile(r"@\w+\.(get|post|put|patch|delete)\(\s*['\"]([^'\"]+)", re.I)


def snapshot_inventory(
    db: Session,
    previous: UUID | None,
    current: UUID,
    worktree_changes: tuple[tuple[str, str, str | None], ...] = (),
) -> dict:
    def read(version):
        if version is None:
            return {}, {}, set()
        files = {
            f.path: f
            for f in db.scalars(select(SourceFile).where(SourceFile.version_id == version))
        }
        nodes = list(db.scalars(select(GraphNode).where(GraphNode.version_id == version)))
        symbols = {}
        for node in nodes:
            if (
                node.kind not in {"function", "method", "class"}
                or node.path not in files
                or not node.start_line
            ):
                continue
            lines = files[node.path].text.splitlines()
            body = "\n".join(lines[node.start_line - 1 : node.end_line])
            symbols[(node.path, node.label)] = sha256(body.encode()).hexdigest()
        edges = {
            (e.kind, e.source, e.target, e.path, e.start_line, e.provenance)
            for e in db.scalars(select(GraphEdge).where(GraphEdge.version_id == version))
            if e.kind in {"calls", "imports", "reexports"}
        }
        return files, symbols, edges

    old, old_symbols, old_edges = read(previous)
    new, new_symbols, new_edges = read(current)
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

    def routes(files):
        return {
            (path, method.upper(), route)
            for path in changed
            if path in files
            for method, route in ROUTE.findall(files[path].text)
        }

    old_routes, new_routes = routes(old), routes(new)

    def affected(version):
        if version is None:
            return {"components": [], "capabilities": []}
        from app.intelligence.project_context import compile_project_context
        from app.intelligence.repository_facts import build_repository_facts

        revision = db.get(RepositoryVersion, version)
        package = compile_project_context(db, revision.repository_id, version)
        facts = build_repository_facts(db, package)
        affected_components = [
            component
            for component in facts.components
            if set(component.member_files) & set(changed)
        ]
        ids = {component.id for component in affected_components}
        return {
            "components": [
                {"id": item.id, "responsibility": item.responsibility}
                for item in affected_components
            ],
            "capabilities": [
                {"id": item.id, "responsibility": item.responsibility}
                for item in facts.capabilities
                if set(item.component_ids) & ids
            ],
        }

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
            "modified": serial(
                {
                    key
                    for key in new_symbols.keys() & old_symbols.keys()
                    if new_symbols[key] != old_symbols[key]
                }
            ),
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
            "added": serial(new_routes - old_routes),
            "removed": serial(old_routes - new_routes),
        },
        "source_diffs": diffs,
        "potentially_affected": {"before": affected(previous), "after": affected(current)},
        "limitations": [
            "Source diffs are bounded; staged and unstaged Git patches are not retained.",
            "Affected components and capabilities are approximate source-derived candidates.",
            "Route detection covers literal Python-style HTTP decorators only.",
        ],
    }
