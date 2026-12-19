import asyncio
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.architecture.models import GraphEdge, GraphNode
from app.core.http import session
from app.main import app
from app.repositories.behavior_evidence import EvidenceRange, changed_dependencies, compare_evidence
from app.repositories.models import Repository, RepositoryVersion, SourceFile, Workspace

PATH = "src/component/Timetable.js"
OLD = """        if (showMyRef.current) {
          return savedClasses.some((each) => val.includes(String(each.val).toLowerCase()));
        }
        if (onlyMyClasses) return val.includes(query);"""
NEW = """        if (showMyRef.current) {
          const cleanVal = val.replace(/[^a-z0-9]/g, '');
          return savedClasses.some((each) => {
            const cleanEach = String(each.val).toLowerCase().replace(/[^a-z0-9]/g, '');
            return cleanVal === cleanEach;
          });
        }
        if (onlyMyClasses) return val.includes(query);"""


@pytest.mark.parametrize(
    ("target", "state", "line"),
    [
        (None, "missing_file", None),
        (["aaa", "  run()", "bbb"], "excerpt_unchanged", 2),
        (["  run()"], "excerpt_unchanged", 1),
        (["  run()", "  run()"], "ambiguous_excerpt", None),
        (["  run(); // changed", "  run() ", "not  run()"], "excerpt_changed", None),
    ],
)
def test_compare_requires_one_exact_full_line_match(target, state, line):
    actual, match = compare_evidence(
        EvidenceRange(start_line=1, end_line=1, text="  run()"), target
    )
    assert actual == state
    assert (match.start_line if match else None) == line


def test_compare_published_timetable_snapshots_and_enforce_repository_scope():
    engine = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    tables = (Workspace, Repository, RepositoryVersion, SourceFile, GraphNode, GraphEdge)
    for model in tables:
        model.__table__.create(engine)
    factory = sessionmaker(engine)
    workspace, other_workspace, repo, other_repo, old, new, foreign, unpublished = (
        uuid4() for _ in range(8)
    )
    timestamp = datetime.now(UTC)
    with factory.begin() as db:
        db.add_all(
            [Workspace(id=workspace, slug="local"), Workspace(id=other_workspace, slug="other")]
        )
        db.add_all(
            [
                Repository(
                    id=rid,
                    workspace_id=owner,
                    name="Fixture",
                    source_kind="github",
                    source_key=f"github:fixtures/{rid}",
                )
                for rid, owner in [(repo, workspace), (other_repo, other_workspace)]
            ]
        )
        db.add_all(
            [
                RepositoryVersion(
                    id=version, repository_id=owner, commit_sha=str(i) * 40, published_at=when
                )
                for i, (version, owner, when) in enumerate(
                    [
                        (old, repo, timestamp),
                        (new, repo, timestamp),
                        (foreign, other_repo, timestamp),
                        (unpublished, repo, None),
                    ]
                )
            ]
        )
        db.add_all(
            [
                SourceFile(
                    version_id=version,
                    path=PATH,
                    language="javascript",
                    content_hash=str(i) * 64,
                    text="\n" * 75 + code,
                )
                for i, (version, code) in enumerate([(old, OLD), (new, NEW)])
            ]
        )

        for version, changed_hash, exclusive in [(old, "a", "removed"), (new, "b", "added")]:
            db.add(
                GraphNode(
                    version_id=version,
                    id="caller",
                    kind="file",
                    path=PATH,
                    label=PATH,
                    provenance="static",
                )
            )
            for name, digest in [("stable", "c"), ("changed", changed_hash), (exclusive, "d")]:
                path = name + ".js"
                db.add(
                    SourceFile(
                        version_id=version,
                        path=path,
                        language="javascript",
                        content_hash=digest * 64,
                        text=digest,
                    )
                )
                db.add(
                    GraphNode(
                        version_id=version,
                        id=name,
                        kind="file",
                        path=path,
                        label=path,
                        provenance="static",
                    )
                )
                for kind in ("calls", "imports"):
                    db.add(
                        GraphEdge(
                            version_id=version,
                            id=kind + name,
                            source="caller",
                            target=name,
                            kind=kind,
                            path=PATH,
                            start_line=1,
                            end_line=1,
                            provenance="static",
                        )
                    )
        db.flush()
        assert changed_dependencies(db, old, new, PATH, limit=2) == (
            ["added.js", "changed.js"],
            True,
        )
        assert changed_dependencies(db, old, old, PATH) == ([], False)
        assert changed_dependencies(db, old, new, "other.js") == ([], False)

    def use_fixture_db():
        with factory.begin() as db:
            yield db

    async def verify():
        def route(target, repository=repo):
            return f"/api/v1/repositories/{repository}/versions/{target}/compare-behavior-evidence"

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://127.0.0.1"
        ) as client:
            payload = {"baseline_version_id": str(old), "path": PATH}
            changed = await client.post(
                route(new), json={**payload, "start_line": 76, "end_line": 78}
            )
            assert changed.status_code == 200, changed.text
            assert changed.json()["state"] == "excerpt_changed"
            assert changed.json()["target"] is None
            assert "cleanVal === cleanEach" in changed.json()["target_context"]["text"]
            same = await client.post(route(new), json={**payload, "start_line": 79, "end_line": 79})
            assert same.status_code == 200, same.text
            assert same.json()["state"] == "excerpt_unchanged"
            assert same.json()["target"]["start_line"] == 83
            assert same.json()["changed_dependencies"] == ["added.js", "changed.js", "removed.js"]
            assert same.json()["dependencies_truncated"] is False
            assert same.json()["baseline"]["text"] == same.json()["target"]["text"]
            query = {**payload, "start_line": 79, "end_line": 79}
            assert (await client.post(route(foreign), json=query)).status_code == 404
            assert (await client.post(route(unpublished), json=query)).status_code == 404
            assert (await client.post(route(foreign, other_repo), json=query)).status_code == 404
            assert (
                await client.post(route(new), json={**query, "baseline_version_id": str(foreign)})
            ).status_code == 404
            assert (
                await client.post(route(new), json={**query, "end_line": 200})
            ).status_code == 422

    previous = app.dependency_overrides.copy()
    app.dependency_overrides[session] = use_fixture_db
    try:
        asyncio.run(verify())
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)
        engine.dispose()
