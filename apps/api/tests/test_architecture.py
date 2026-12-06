import os
from hashlib import sha256
from uuid import uuid4

import pytest
from sqlalchemy import func, select

from app.architecture.analysis_cache import cached_analyses
from app.architecture.indexing import analyze_snapshot, persist_projection, prepare_snapshot
from app.architecture.models import FileAnalysisCache, GraphNode
from app.architecture.query import read_graph
from app.core.database import get_session_factory
from app.ingestion.models import Language, Snapshot, SourceFile
from app.repositories.models import Repository, RepositoryVersion, Workspace


def file(path: str, language: Language, text: str) -> SourceFile:
    return SourceFile(path, language, text, sha256(text.encode()).hexdigest())


def test_incremental_analysis_rebuilds_cross_file_relationships():
    first = Snapshot(
        "local:x",
        "example",
        "main",
        "a" * 40,
        (
            file("app.py", Language.PYTHON, "from worker import run\ndef main():\n    run()\n"),
            file("worker.py", Language.PYTHON, "def run():\n    return 1\n"),
        ),
    )
    previous, reused = analyze_snapshot(first)
    assert reused == 0
    second = Snapshot(
        first.source_key,
        first.name,
        first.branch,
        first.commit_sha,
        (first.files[0], file("worker.py", Language.PYTHON, "def other():\n    return 2\n")),
    )
    current, reused = analyze_snapshot(second, previous)
    assert reused == 1 and current["app.py"] is previous["app.py"]
    graph = prepare_snapshot(second, analyses=current)
    assert graph == prepare_snapshot(second)
    assert not any(node.label == "run" and node.path == "worker.py" for node in graph.nodes)
    with pytest.raises(ValueError, match="does not match"):
        prepare_snapshot(second, analyses=previous)


def test_persisted_analysis_reuse_is_revision_and_repository_scoped(tmp_path):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    engine = create_engine(f"sqlite:///{tmp_path / 'cache.sqlite'}")
    FileAnalysisCache.__table__.create(engine)
    repo = uuid4()
    first = Snapshot(
        "local:x",
        "example",
        "main",
        "a" * 40,
        (
            file("app.py", Language.PYTHON, "from worker import run\ndef main():\n    run()\n"),
            file("worker.py", Language.PYTHON, "def run():\n    return 1\n"),
        ),
    )
    with Session(engine) as db, db.begin():
        _, reused = cached_analyses(db, repo, first)
        assert reused == 0
    second = Snapshot(
        first.source_key,
        first.name,
        first.branch,
        first.commit_sha,
        (
            first.files[0],
            file("worker.py", Language.PYTHON, "def other():\n    return 2\n"),
        ),
    )
    with Session(engine) as db, db.begin():
        analyses, reused = cached_analyses(db, repo, second)
        assert reused == 1
        assert prepare_snapshot(second, analyses=analyses) == prepare_snapshot(second)
        _, other_reused = cached_analyses(db, uuid4(), first)
        assert other_reused == 0


def test_python_graph_exposes_dependency_evidence_and_framework_provenance() -> None:
    source = Snapshot(
        "local:x",
        "example",
        "main",
        "a" * 40,
        (
            file(
                "src/example/app.py",
                Language.PYTHON,
                "from .worker import run\nfrom fastapi import FastAPI\n\n"
                "def handle():\n    run()\n",
            ),
            file("src/example/worker.py", Language.PYTHON, "def run():\n    return 1\n"),
        ),
    )
    graph = prepare_snapshot(source)
    labels = {node.id: node.label for node in graph.nodes}
    assert any(
        edge.kind == "imports"
        and labels[edge.target] == "src/example/worker.py"
        and edge.path == "src/example/app.py"
        and edge.start_line == 1
        and edge.provenance == "static"
        for edge in graph.edges
    )
    assert any(
        edge.kind == "implements"
        and labels[edge.target] == "FastAPI"
        and edge.start_line == 2
        and edge.provenance == "inferred"
        for edge in graph.edges
    )
    assert any(
        edge.kind == "calls"
        and labels[edge.source] == "handle"
        and labels[edge.target] == "run"
        and edge.start_line == 5
        and edge.provenance == "inferred"
        for edge in graph.edges
    )
    assert graph == prepare_snapshot(source)


def test_typescript_graph_resolves_exports_and_keeps_missing_targets_explicit() -> None:
    source = Snapshot(
        "local:y",
        "example-ts",
        "main",
        "b" * 40,
        (
            file(
                "src/site.ts",
                Language.TYPESCRIPT,
                'import { getData as get } from "./lib.js";\n'
                'import broken from "./missing";\n'
                "export function render() { get(); broken(); }\n",
            ),
            file("src/lib.ts", Language.TYPESCRIPT, "export function getData() { return 'data'; }"),
            file("package.json", Language.JSON, '{"dependencies": { "next": "^16" }}'),
        ),
    )
    graph = prepare_snapshot(source)
    labels = {node.id: node.label for node in graph.nodes}
    expected = {
        ("imports", "src/lib.ts", "static", "src/site.ts", 1),
        ("imports", "./missing", "unresolved", "src/site.ts", 2),
        ("calls", "getData", "inferred", "src/site.ts", 3),
        ("calls", "broken", "unresolved", "src/site.ts", 3),
        ("implements", "Next.js", "inferred", "package.json", 1),
    }
    found = {
        (edge.kind, labels[edge.target], edge.provenance, edge.path, edge.start_line)
        for edge in graph.edges
    }
    assert expected <= found


@pytest.mark.parametrize("ambiguous", [False, True])
def test_nested_python_absolute_imports_remain_unresolved_when_ambiguous(ambiguous):
    files = [
        file(
            "apps/api/app/routes.py",
            Language.PYTHON,
            "from app.jobs import enqueue as submit\nfrom app.missing import absent\n"
            "def handle():\n    submit()\n    absent()\n",
        ),
        file("apps/api/app/jobs.py", Language.PYTHON, "def enqueue():\n    pass\n"),
    ]
    if ambiguous:
        files.append(file("app/jobs.py", Language.PYTHON, "def enqueue():\n    pass\n"))
    graph = prepare_snapshot(Snapshot("local:x", "x", "main", "a" * 40, tuple(files)))
    nodes = {node.id: node for node in graph.nodes}
    calls = [
        edge
        for edge in graph.edges
        if edge.kind == "calls" and nodes[edge.source].label == "handle"
    ]
    assert any(
        nodes[edge.target].label == "absent" and edge.provenance == "unresolved" for edge in calls
    )
    assert any(
        nodes[edge.target].label == ("submit" if ambiguous else "enqueue")
        and edge.provenance == ("unresolved" if ambiguous else "inferred")
        for edge in calls
    )


@pytest.mark.skipif(
    not os.getenv("UNDERSTOOD_TEST_DATABASE"), reason="requires migrated PostgreSQL"
)
def test_version_graph_focus_bounds_and_cascade() -> None:
    snapshot = Snapshot(
        "local:graph",
        "graph",
        "main",
        "a" * 40,
        (
            file("service.py", Language.PYTHON, "def render(): pass\ndef load(): pass\n"),
            file("extra.py", Language.PYTHON, "import service\n"),
        ),
    )
    projection = prepare_snapshot(snapshot)
    focus = next(node.id for node in projection.nodes if node.label == "service.py")
    with get_session_factory()() as session:
        workspace = Workspace(id=uuid4(), slug=f"graph-{uuid4()}")
        session.add(workspace)
        session.flush()
        repository = Repository(
            workspace_id=workspace.id,
            source_kind="local",
            source_key=snapshot.source_key,
            name=snapshot.name,
        )
        session.add(repository)
        session.flush()
        version = RepositoryVersion(
            id=uuid4(),
            repository_id=repository.id,
            commit_sha=snapshot.commit_sha,
        )
        empty_version = RepositoryVersion(
            id=uuid4(),
            repository_id=repository.id,
            commit_sha="b" * 40,
        )
        session.add_all((version, empty_version))
        session.flush()
        persist_projection(session, version.id, projection)

        with pytest.raises(LookupError):
            read_graph(session, empty_version.id, focus=focus)
        bounded = read_graph(session, version.id, focus=focus, depth=1, limit=2)
        assert len(bounded.nodes) == 2 and bounded.truncated
        assert len(bounded.edges) == 1
        isolated = read_graph(session, version.id, focus=focus, depth=0, limit=1)
        assert len(isolated.nodes) == 1 and not isolated.edges

        session.delete(repository)
        session.flush()
        assert not session.scalar(
            select(func.count()).select_from(GraphNode).where(GraphNode.version_id == version.id)
        )
