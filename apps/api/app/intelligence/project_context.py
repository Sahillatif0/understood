import json
import re
from hashlib import sha256
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.architecture.models import GraphEdge, GraphNode
from app.intelligence.context_compiler import _digest, _kind, repository_map
from app.intelligence.contracts import EvidenceItem, EvidencePackage
from app.repositories.models import RepositoryVersion, SourceFile

EXCLUDE = re.compile(
    r"(^|/)(node_modules|vendor|dist|build|\.git|__pycache__)(/|$)|(^|/)(package-lock\.json|yarn\.lock|uv\.lock)$",
    re.I,
)


_STATIC_ASSET = re.compile(r"(^|/)(static|public|assets|media)(/|$)", re.I)
_ENTRY_NAMES = {
    "main.py",
    "app.py",
    "server.py",
    "wsgi.py",
    "asgi.py",
    "__main__.py",
    "__init__.py",
    "main.ts",
    "index.ts",
    "server.ts",
    "app.ts",
    "main.js",
    "index.js",
    "server.js",
    "app.js",
    "main.mjs",
    "index.mjs",
    "server.mjs",
    "app.mjs",
    "main.cjs",
    "index.cjs",
    "server.cjs",
    "app.cjs",
    "app.tsx",
    "page.tsx",
    "layout.tsx",
    "app.jsx",
    "main.jsx",
    "index.jsx",
    "main.go",
    "main.rs",
    "program.cs",
    "application.java",
}
_PERSISTENCE_PATTERN = re.compile(
    r"\b(?:sqlalchemy|sqlmodel|django\.db|tortoise|peewee|sqlite|postgres|postgresql|"
    r"psycopg|asyncpg|mysql|mariadb|mssql|oracle|cockroach|duckdb|clickhouse|"
    r"prisma|mongoose|mongodb|mongoclient|sequelize|typeorm|drizzle|knex|objection|"
    r"mikroorm|redis|ioredis|dynamodb|firestore|supabase|cassandra|neo4j|elasticsearch|"
    r"opensearch|surrealdb|convex|firebase|database|datastore|db\.collection|"
    r"create_table|create\s+table|entityschema|pgtable|mysqltable|sqlitetable|"
    r"declarative_base|new\s+(?:mongoose\.)?schema)\b",
    re.I,
)
_MIDDLEWARE_PATTERN = re.compile(
    r"(^|/)(middleware|middlewares|auth|guards|interceptors|policies)(/|$)",
    re.I,
)
_MODEL_PATH_PATTERN = re.compile(
    r"(^|/)(models?|schemas?|entities|migrations?|db|database|repositories|dao)(/|$)",
    re.I,
)


def _roles(file: SourceFile) -> set[str]:
    path, content = file.path.lower(), file.text[:12000]
    name = path.rsplit("/", 1)[-1]
    roles = set()
    if name in _ENTRY_NAMES:
        roles.add("entry")
    if re.search(
        r"@\w+\.(get|post|put|delete|patch|route)\("
        r"|\b(?:router|app|server|fastify|api|blueprint|bp|mux|gin)\."
        r"(get|post|put|delete|patch|all|use|route)\(",
        content,
        re.I,
    ):
        roles.add("interface")
    if _MIDDLEWARE_PATTERN.search(path):
        roles.add("middleware")
    if _kind(file.path) == "source" and re.search(
        r"\bfetch\s*\(|\b(?:axios|httpRequest|request)\s*\(|<\w+", content
    ):
        roles.add("frontend")
    if re.search(
        r"\b(?:class|def|function|export\s+(?:default\s+)?function|module\.exports)\b",
        content,
    ):
        roles.add("implementation")
    if _MODEL_PATH_PATTERN.search(path) or _PERSISTENCE_PATTERN.search(content):
        roles.add("persistence")
    kind = _kind(file.path)
    if kind in {"manifest", "configuration", "test", "documentation"}:
        roles.add(kind)
    return roles


def compile_project_context(
    db: Session, repository_id: UUID, version_id: UUID, path_prefix: str = ""
) -> EvidencePackage:
    path_prefix = path_prefix.strip("/")
    if len(path_prefix) > 512 or any(p in {".", ".."} for p in path_prefix.split("/")):
        raise ValueError("Invalid project scope.")
    version = db.scalar(
        select(RepositoryVersion).where(
            RepositoryVersion.id == version_id,
            RepositoryVersion.repository_id == repository_id,
            RepositoryVersion.published_at.is_not(None),
        )
    )
    if version is None:
        raise ValueError("Published repository revision not found.")
    stmt = select(SourceFile).where(SourceFile.version_id == version_id)
    if path_prefix:
        stmt = stmt.where(SourceFile.path.startswith(path_prefix + "/", autoescape=True))
    files = [
        f
        for f in db.scalars(stmt.order_by(SourceFile.path).limit(5000))
        if not EXCLUDE.search(f.path)
    ]
    paths = {f.path for f in files}
    nodes = list(
        db.scalars(
            select(GraphNode)
            .where(GraphNode.version_id == version_id, GraphNode.path.in_(paths))
            .order_by(GraphNode.path, GraphNode.start_line)
            .limit(10000)
        )
    )
    roles = {f.path: _roles(f) for f in files}
    exported_modules = set()
    for file in files:
        if file.path.endswith("/__init__.py"):
            parent = file.path.rsplit("/", 1)[0]
            for module in re.findall(r"(?m)^from\s+\.(\w+)\s+import\s+", file.text):
                exported_modules.add(f"{parent}/{module}.py")
    for path in exported_modules & paths:
        roles[path].add("public_module")
    ordered = []
    for role in (
        "entry",
        "interface",
        "middleware",
        "persistence",
        "public_module",
        "implementation",
        "frontend",
        "manifest",
        "test",
        "configuration",
        "documentation",
    ):
        matches = [f for f in files if role in roles[f.path] and f not in ordered]
        # Distribute representative files across directories and keep static assets last.
        matches.sort(
            key=lambda f: (bool(_STATIC_ASSET.search(f.path)), f.path.count("/"), f.path)
        )
        ordered.extend(
            matches[
                : 4
                if role == "public_module"
                else 3
                if role == "persistence"
                else 2
                if role in {"interface", "middleware", "frontend", "implementation"}
                else 1
            ]
        )
    ordered.extend(
        sorted(
            (f for f in files if f not in ordered and _kind(f.path) == "source"),
            key=lambda f: (bool(_STATIC_ASSET.search(f.path)), f.path.count("/"), f.path),
        )
    )
    evidence = []
    remaining = 8500
    for f in ordered[:14]:
        if remaining < 200:
            break
        lines = f.text.splitlines()
        start = 1
        if "public_module" in roles[f.path]:
            stem = f.path.rsplit("/", 1)[-1].removesuffix(".py").lower()
            candidates = [
                n
                for n in nodes
                if n.path == f.path
                and n.kind == "class"
                and n.label.lower() == stem
                and n.start_line
            ]
            if candidates:
                start = min(candidates, key=lambda n: n.start_line).start_line
        chosen = []
        limit = min(800, remaining)
        for line in lines[start - 1 :]:
            if len("\n".join([*chosen, line]).encode()) > limit:
                break
            chosen.append(line)
        if not chosen:
            continue
        content = "\n".join(chosen)
        remaining -= len(content.encode())
        evidence.append(
            EvidenceItem(
                id=f"E{len(evidence) + 1:03}",
                repository_id=repository_id,
                version_id=version_id,
                commit_sha=version.commit_sha,
                path=f.path,
                start_line=start,
                end_line=start + len(chosen) - 1,
                content=content,
                content_hash=sha256(content.encode()).hexdigest(),
                evidence_type=_kind(f.path),
                retrieval_reason="project inventory: " + ", ".join(sorted(roles[f.path])),
                partial=start > 1 or start + len(chosen) - 1 < len(lines),
            )
        )
    by_id = {n.id: n for n in nodes}
    edges = db.scalars(
        select(GraphEdge)
        .where(
            GraphEdge.version_id == version_id,
            GraphEdge.path.in_(paths),
            GraphEdge.kind.in_(("calls", "imports")),
        )
        .order_by(GraphEdge.path, GraphEdge.start_line, GraphEdge.id)
        .limit(1000)
    )
    relationships = []
    seen_relationships = set()
    for e in edges:
        source, target = by_id.get(e.source), by_id.get(e.target)
        if source and target and source.path and target.path and source.path != target.path:
            key = (source.path, target.path, e.kind)
            if key in seen_relationships:
                continue
            seen_relationships.add(key)
            relationships.append(
                {
                    "source": source.label,
                    "source_path": source.path,
                    "target": target.label,
                    "target_path": target.path,
                    "kind": e.kind,
                    "provenance": e.provenance,
                    "path": e.path,
                    "line": e.start_line,
                }
            )
        if len(relationships) >= 12:
            break
    missing = []
    if len(files) > len(evidence):
        missing.append("Repository coverage is sampled, not exhaustive.")
    if not any(e.evidence_type == "test" for e in evidence):
        missing.append("No test evidence was selected.")
    if not relationships:
        missing.append("No cross-file relationship was resolved by the graph.")
    summary = repository_map(files, nodes)
    summary["scope"] = path_prefix or "."
    data = {
        "repository_id": str(repository_id),
        "version_id": str(version_id),
        "scope": path_prefix,
        "summary": summary,
        "evidence": [e.model_dump(mode="json") for e in evidence],
        "relationships": relationships,
        "missing": missing,
    }
    estimate = (len(json.dumps(data, ensure_ascii=False).encode()) + 2) // 3 + 2500
    while estimate > 6500 and len(evidence) > 1:
        removed = evidence.pop()
        missing.append(f"Budget excluded {removed.path}.")
        data["evidence"] = [e.model_dump(mode="json") for e in evidence]
        data["missing"] = missing
        estimate = (len(json.dumps(data, ensure_ascii=False).encode()) + 2) // 3 + 2500
    return EvidencePackage(
        task_type="project_overview",
        repository_id=repository_id,
        version_id=version_id,
        target=path_prefix or "project",
        repository_summary=summary,
        evidence=evidence,
        relationships=relationships,
        missing_evidence=missing,
        estimated_input_tokens=estimate,
        evidence_hash=_digest(data),
    )
