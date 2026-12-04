import hashlib
import json
import re
import tomllib
from dataclasses import asdict, dataclass
from pathlib import PurePosixPath
from uuid import UUID

import networkx as nx
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.architecture.models import GraphEdge, GraphNode
from app.architecture.resolution import JS_LANGUAGES, DependencyResolver
from app.ingestion.models import Language, Snapshot, SourceFile
from app.parsing.contracts import FileAnalysis, ImportKind, SourceSpan
from app.parsing.service import analyze_file

FRAMEWORKS = {
    "fastapi": "FastAPI",
    "flask": "Flask",
    "django": "Django",
    "react": "React",
    "next": "Next.js",
    "vue": "Vue",
    "svelte": "Svelte",
    "express": "Express",
    "@nestjs/core": "NestJS",
}
DEPENDENCY_NAME = re.compile(r"^([A-Za-z0-9_.-]+)")


@dataclass(frozen=True, slots=True)
class Node:
    id: str
    kind: str
    label: str
    path: str | None = None
    start_line: int | None = None
    end_line: int | None = None
    provenance: str = "static"
    signature: str | None = None
    parent_id: str | None = None


@dataclass(frozen=True, slots=True)
class Edge:
    id: str
    source: str
    target: str
    kind: str
    path: str
    start_line: int
    end_line: int
    provenance: str = "static"


@dataclass(frozen=True, slots=True)
class Projection:
    nodes: tuple[Node, ...]
    edges: tuple[Edge, ...]


def _id(*parts: str | int) -> str:
    return hashlib.sha256(json.dumps(parts, separators=(",", ":")).encode()).hexdigest()


class _ProjectionBuilder:
    def __init__(self) -> None:
        self.graph = nx.MultiDiGraph()

    def node(self, node: Node) -> str:
        if "record" not in self.graph.nodes.get(node.id, {}):
            self.graph.add_node(node.id, record=node)
        return node.id

    def edge(
        self,
        source: str,
        target: str,
        kind: str,
        path: str,
        span: SourceSpan,
        *,
        provenance: str = "static",
    ) -> None:
        identifier = _id(source, target, kind, path, span.start_line, span.end_line)
        self.graph.add_edge(
            source,
            target,
            key=identifier,
            record=Edge(
                identifier, source, target, kind, path, span.start_line, span.end_line, provenance
            ),
        )

    def framework(self, name: str, source: str, path: str, span: SourceSpan) -> None:
        if framework := FRAMEWORKS.get(name):
            key = self.node(
                Node(_id("framework", name), "framework", framework, provenance="inferred")
            )
            self.edge(source, key, "implements", path, span, provenance="inferred")


def analyze_snapshot(
    snapshot: Snapshot, previous: dict[str, FileAnalysis] | None = None
) -> tuple[dict[str, FileAnalysis], int]:
    """Reuse analysis only for the same path and content; callers own its lifetime."""
    previous = previous or {}
    analyses = {}
    reused = 0
    for file in snapshot.files:
        cached = previous.get(file.path)
        if (
            cached is not None
            and cached.path == file.path
            and cached.content_hash == file.content_hash
        ):
            analyses[file.path] = cached
            reused += 1
        else:
            analyses[file.path] = analyze_file(file)
    return analyses, reused


def prepare_snapshot(
    snapshot: Snapshot, *, analyses: dict[str, FileAnalysis] | None = None
) -> Projection:
    if analyses is None:
        analyses, _ = analyze_snapshot(snapshot)
    elif any(
        file.path not in analyses or analyses[file.path].content_hash != file.content_hash
        for file in snapshot.files
    ):
        raise ValueError("Analysis does not match snapshot source.")
    resolver = DependencyResolver(snapshot.files, analyses)
    builder = _ProjectionBuilder()

    for file in snapshot.files:
        start = SourceSpan(1, 1)
        file_id = builder.node(
            Node(
                _id("file", file.path),
                "file",
                file.path,
                file.path,
                1,
                max(1, len(file.text.splitlines())),
            )
        )
        directory = PurePosixPath(file.path).parent.as_posix()
        if directory != ".":
            module = builder.node(Node(_id("module", directory), "module", directory))
            builder.edge(module, file_id, "contains", file.path, start)

        analysis = analyses[file.path]
        for symbol in analysis.symbols:
            builder.node(
                Node(
                    symbol.id,
                    symbol.kind.value,
                    symbol.qualified_name,
                    file.path,
                    symbol.span.start_line,
                    symbol.span.end_line,
                    signature=symbol.signature,
                    parent_id=symbol.parent_id,
                )
            )
            builder.edge(symbol.parent_id or file_id, symbol.id, "contains", file.path, symbol.span)

        _project_dependencies(builder, resolver, file, file_id)
        for name, span in _manifest_frameworks(file):
            builder.framework(name, file_id, file.path, span)

    return Projection(
        tuple(record for _, record in builder.graph.nodes(data="record")),
        tuple(record for _, _, record in builder.graph.edges(data="record")),
    )


def _project_dependencies(
    builder: _ProjectionBuilder, resolver: DependencyResolver, file: SourceFile, file_id: str
) -> None:
    for link in resolver.analyses[file.path].imports:
        source = link.parent_id or file_id
        targets = resolver.import_targets(file.path, link)
        specifier = "." * link.relative_level + (link.module or "")
        kind = "reexports" if link.kind == ImportKind.REEXPORT else "imports"
        if targets:
            for target in targets:
                builder.edge(source, _id("file", target), kind, file.path, link.span)
        else:
            label = specifier or "(dynamic import)"
            key = builder.node(
                Node(
                    _id("external", file.language.value, label),
                    "external",
                    label,
                    provenance="unresolved",
                )
            )
            builder.edge(source, key, kind, file.path, link.span, provenance="unresolved")
            if name := _framework_name(file.language, specifier):
                builder.framework(name, source, file.path, link.span)

    for call in resolver.analyses[file.path].calls:
        target = resolver.call_target(file.path, call)
        provenance = "inferred" if target else "unresolved"
        if target is None:
            label = ".".join(call.callee) or "(dynamic call)"
            target = builder.node(
                Node(
                    _id("reference", file.language.value, label),
                    "reference",
                    label,
                    provenance=provenance,
                )
            )
        builder.edge(
            call.parent_id or file_id, target, "calls", file.path, call.span, provenance=provenance
        )


def _framework_name(language: Language, specifier: str) -> str | None:
    if language == Language.PYTHON and not specifier.startswith("."):
        return specifier.partition(".")[0].lower()
    if language in JS_LANGUAGES and not specifier.startswith("."):
        segments = specifier.split("/")
        return "/".join(segments[:2]) if specifier.startswith("@") else segments[0]
    return None


def _manifest_frameworks(file: SourceFile) -> list[tuple[str, SourceSpan]]:
    basename = PurePosixPath(file.path).name
    names = set()
    try:
        if basename == "package.json":
            package = json.loads(file.text)
            for key in ("dependencies", "devDependencies", "peerDependencies"):
                dependencies = package.get(key) if isinstance(package, dict) else None
                if isinstance(dependencies, dict):
                    names.update(dependencies)
        elif basename == "pyproject.toml":
            project = tomllib.loads(file.text).get("project")
            dependencies = project.get("dependencies") if isinstance(project, dict) else None
            if isinstance(dependencies, list):
                names.update(
                    match[1].lower()
                    for dependency in dependencies
                    if isinstance(dependency, str) and (match := DEPENDENCY_NAME.match(dependency))
                )
    except (ValueError, RecursionError):
        return []

    if not names:
        return []
    results = []
    for line_number, line in enumerate(file.text.splitlines(), 1):
        for name in sorted(names & FRAMEWORKS.keys()):
            if re.search(rf"""["']{re.escape(name)}(?:["'<>=!~;\s\[])""", line, re.IGNORECASE):
                results.append((name, SourceSpan(line_number, line_number)))
                names.remove(name)
    return results


def persist_projection(session: Session, version_id: UUID, projection: Projection) -> None:
    for model, rows in ((GraphNode, projection.nodes), (GraphEdge, projection.edges)):
        for offset in range(0, len(rows), 500):
            session.execute(
                insert(model).on_conflict_do_nothing(),
                [{"version_id": version_id, **asdict(row)} for row in rows[offset : offset + 500]],
            )
