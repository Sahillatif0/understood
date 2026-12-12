"""Graph-driven system architecture clustering and layered subsystem map."""

from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import PurePosixPath
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.architecture.models import GraphEdge, GraphNode
from app.repositories.models import SourceFile

LAYER_ORDER = ("ui", "api", "domain", "worker", "data", "shared", "config", "tests")
LAYER_LABELS = {
    "ui": "Client & UI",
    "api": "API & Transport",
    "domain": "Domain & Core Logic",
    "worker": "Workers & Background Jobs",
    "data": "Data & Persistence",
    "shared": "Shared & Utilities",
    "config": "Config & Docs",
    "tests": "Tests & Benchmarks",
}


def _subsystem_key(path: str) -> str:
    parts = path.split("/")
    if len(parts) == 1:
        return "(root)"
    first = parts[0].lower()
    if first in {"apps", "packages", "services", "libs", "modules"} and len(parts) >= 3:
        # e.g. apps/api/app/ingestion -> apps/api/app/ingestion if deep, else apps/api/<subpkg>
        if len(parts) >= 4 and parts[2].lower() in {"app", "src", "lib"}:
            return "/".join(parts[:4]) if len(parts) >= 5 else "/".join(parts[:3])
        return "/".join(parts[:3]) if len(parts) >= 4 else "/".join(parts[:2])
    if (
        first in {"src", "lib", "app", "backend", "frontend", "server", "client"}
        and len(parts) >= 3
    ):
        if parts[1].lower() in {"app", "src"} and len(parts) >= 4:
            return "/".join(parts[:3])
        return "/".join(parts[:2])
    return parts[0]


def _classify_layer(subsystem: str, paths: list[str], languages: Counter[str]) -> str:
    lower = subsystem.lower()
    joined = " ".join(p.lower() for p in paths[:40])
    if any(tok in lower for tok in ("test", "spec", "benchmark", "fixture", "__tests__")):
        return "tests"
    if all(
        p.lower().endswith((".md", ".mdx", ".rst", ".txt", ".json", ".toml", ".yml", ".yaml"))
        for p in paths
    ):
        return "config"
    if any(tok in lower for tok in ("worker", "job", "queue", "celery", "task", "cron", "ingest")):
        return "worker"
    if any(
        tok in lower
        for tok in (
            "db",
            "database",
            "model",
            "schema",
            "migration",
            "alembic",
            "prisma",
            "storage",
            "repo",
            "persist",
        )
    ):
        return "data"
    if any(
        tok in lower
        for tok in ("web", "frontend", "client", "ui", "component", "page", "view", "screen")
    ) or (
        languages.get("tsx", 0) + languages.get("jsx", 0) > 0 and languages.get("python", 0) == 0
    ):
        return "ui"
    if any(
        tok in lower
        for tok in (
            "api",
            "route",
            "router",
            "endpoint",
            "controller",
            "http",
            "server",
            "handler",
            "graphql",
        )
    ):
        return "api"
    if any(tok in lower for tok in ("util", "helper", "common", "shared", "core", "lib", "types")):
        return "shared"
    if "routes.py" in joined or "route.ts" in joined or "router" in joined:
        return "api"
    return "domain"


def build_system_architecture(db: Session, version_id: UUID) -> dict:
    """Build a layered subsystem architecture map from indexed files and resolved graph edges."""
    file_rows = db.execute(
        select(SourceFile.path, SourceFile.language).where(SourceFile.version_id == version_id)
    ).all()
    node_rows = db.execute(
        select(GraphNode.id, GraphNode.kind, GraphNode.label, GraphNode.path).where(
            GraphNode.version_id == version_id
        )
    ).all()
    edge_rows = db.execute(
        select(
            GraphEdge.source,
            GraphEdge.target,
            GraphEdge.kind,
            GraphEdge.path,
            GraphEdge.start_line,
            GraphEdge.provenance,
        ).where(GraphEdge.version_id == version_id)
    ).all()

    file_subsystems: dict[str, str] = {}
    subsystem_files: dict[str, list[str]] = defaultdict(list)
    subsystem_langs: dict[str, Counter[str]] = defaultdict(Counter)
    language_totals: Counter[str] = Counter()

    for path, lang in file_rows:
        key = _subsystem_key(path)
        file_subsystems[path] = key
        subsystem_files[key].append(path)
        subsystem_langs[key][lang] += 1
        language_totals[lang] += 1

    # Map graph node IDs back to their owning file path & subsystem
    node_to_subsystem: dict[str, str] = {}
    frameworks: set[str] = set()
    symbol_counts: Counter[str] = Counter()
    for node_id, kind, label, path in node_rows:
        if kind == "framework" and label:
            frameworks.add(label)
        if path and path in file_subsystems:
            sub = file_subsystems[path]
            node_to_subsystem[node_id] = sub
            if kind in {"class", "function", "method"}:
                symbol_counts[sub] += 1

    # Aggregate directed inter-subsystem dependencies
    edge_agg: dict[tuple[str, str], dict] = {}
    resolved_edges = 0
    total_dep_edges = 0
    for src_id, dst_id, kind, edge_path, start_line, provenance in edge_rows:
        if kind not in {"imports", "reexports", "calls"}:
            continue
        total_dep_edges += 1
        if provenance != "unresolved":
            resolved_edges += 1
        src_sub = node_to_subsystem.get(src_id)
        dst_sub = node_to_subsystem.get(dst_id)
        if not src_sub or not dst_sub or src_sub == dst_sub:
            continue
        pair = (src_sub, dst_sub)
        bucket = edge_agg.get(pair)
        if bucket is None:
            bucket = {
                "source": src_sub,
                "target": dst_sub,
                "count": 0,
                "kinds": Counter(),
                "samples": [],
            }
            edge_agg[pair] = bucket
        bucket["count"] += 1
        bucket["kinds"][kind] += 1
        if len(bucket["samples"]) < 3:
            bucket["samples"].append({"path": edge_path, "line": start_line, "kind": kind})

    # Build sorted subsystem descriptors (cap to top 28 most significant subsystems)
    subsystems = []
    for key, paths in subsystem_files.items():
        layer = _classify_layer(key, paths, subsystem_langs[key])
        sample_files = sorted(
            paths,
            key=lambda p: (
                0
                if PurePosixPath(p).stem.lower()
                in {"index", "main", "app", "routes", "__init__", "page"}
                else 1,
                len(p),
                p,
            ),
        )[:6]
        subsystems.append(
            {
                "id": key,
                "label": key,
                "layer": layer,
                "layer_label": LAYER_LABELS[layer],
                "file_count": len(paths),
                "symbol_count": symbol_counts[key],
                "languages": dict(subsystem_langs[key].most_common(4)),
                "sample_files": sample_files,
            }
        )

    subsystems.sort(
        key=lambda item: (
            LAYER_ORDER.index(item["layer"]),
            -item["file_count"],
            item["id"],
        )
    )
    kept_ids = {item["id"] for item in subsystems[:28]}
    subsystems = [item for item in subsystems if item["id"] in kept_ids]

    edges = [
        {
            "id": f"{item['source']}->{item['target']}",
            "source": item["source"],
            "target": item["target"],
            "count": item["count"],
            "kinds": [k for k, _ in item["kinds"].most_common(3)],
            "samples": item["samples"],
        }
        for item in sorted(edge_agg.values(), key=lambda x: -x["count"])
        if item["source"] in kept_ids and item["target"] in kept_ids
    ][:80]

    return {
        "subsystems": subsystems,
        "edges": edges,
        "layers": [
            {"id": layer, "label": LAYER_LABELS[layer]}
            for layer in LAYER_ORDER
            if any(item["layer"] == layer for item in subsystems)
        ],
        "frameworks": sorted(frameworks),
        "coverage": {
            "total_files": len(file_rows),
            "languages": dict(language_totals.most_common(12)),
            "graph_nodes": len(node_rows),
            "dependency_edges": total_dep_edges,
            "resolved_dependency_edges": resolved_edges,
            "subsystem_count": len(subsystem_files),
            "truncated_subsystems": max(0, len(subsystem_files) - len(subsystems)),
        },
    }
