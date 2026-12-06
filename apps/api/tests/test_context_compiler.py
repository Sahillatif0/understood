from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.architecture.models import GraphEdge, GraphNode
from app.intelligence.context_compiler import compile_context, uncovered_ranges
from app.repositories.models import RepositoryVersion, SourceFile


def test_overlap_subtraction_keeps_order_and_exact_inclusive_boundaries():
    assert uncovered_ranges(2, 12, [(8, 9), (3, 5), (4, 6)]) == [(2, 2), (7, 7), (10, 12)]
    assert uncovered_ranges(4, 6, [(3, 7)]) == []
    assert uncovered_ranges(4, 6, [(1, 3), (7, 9)]) == [(4, 6)]


def test_nested_compiler_ranges_are_reused_only_inside_the_selected_revision():
    from hashlib import sha256

    from app.intelligence.generation import _source_integrity

    engine = create_engine("sqlite://")
    for table in (
        RepositoryVersion.__table__,
        SourceFile.__table__,
        GraphNode.__table__,
        GraphEdge.__table__,
    ):
        table.create(engine)
    repo = uuid4()
    versions = [uuid4(), uuid4()]
    with Session(engine) as db:
        for value, version in enumerate(versions, 1):
            source = f"def outer():\n    def inner():\n        return {value}\n    return inner()"
            db.add(
                RepositoryVersion(
                    id=version,
                    repository_id=repo,
                    commit_sha=str(value) * 40,
                    published_at=datetime.now(UTC),
                )
            )
            db.add(
                SourceFile(
                    id=uuid4(),
                    version_id=version,
                    path="nested.py",
                    language="python",
                    text=source,
                    content_hash=sha256(source.encode()).hexdigest(),
                )
            )
            for symbol, first, last in (("outer", 1, 4), ("inner", 2, 3)):
                db.add(
                    GraphNode(
                        version_id=version,
                        id=symbol,
                        kind="function",
                        label=symbol,
                        path="nested.py",
                        start_line=first,
                        end_line=last,
                        provenance="static",
                    )
                )
            db.add(
                GraphEdge(
                    version_id=version,
                    id="call",
                    source="outer",
                    target="inner",
                    kind="calls",
                    path="nested.py",
                    start_line=4,
                    end_line=4,
                    provenance="static",
                )
            )
            db.flush()
            package = compile_context(db, repo, version, "feature_walkthrough", "outer")
            assert [(e.start_line, e.end_line, e.content) for e in package.evidence] == [
                (1, 4, source)
            ]
            assert package.estimated_input_tokens <= 6500
            assert _source_integrity(db, package)


def test_compiler_exact_symbol_cross_file_and_scope():
    engine = create_engine("sqlite://")
    for table in (
        RepositoryVersion.__table__,
        SourceFile.__table__,
        GraphNode.__table__,
        GraphEdge.__table__,
    ):
        table.create(engine)
    repo, version, other = uuid4(), uuid4(), uuid4()
    with Session(engine) as db:
        db.add(
            RepositoryVersion(
                id=version, repository_id=repo, commit_sha="a" * 40, published_at=datetime.now(UTC)
            )
        )
        for path, text in (
            ("serializer.py", "class Serializer:\n def loads(self, x):\n  return signer.unsign(x)"),
            (
                "signer.py",
                "class Signer:\n def unsign(self, x):\n  return self.verify_signature(x)\n"
                " def verify_signature(self, x):\n  return x",
            ),
            (
                "tests/test_serializer.py",
                "def test_invalid():\n with raises(Error):\n  serializer.loads('bad')",
            ),
        ):
            db.add(
                SourceFile(
                    id=uuid4(),
                    version_id=version,
                    path=path,
                    language="python",
                    content_hash="b" * 64,
                    text=text,
                )
            )
        db.add_all(
            [
                GraphNode(
                    version_id=version,
                    id="test",
                    kind="function",
                    label="test_invalid",
                    path="tests/test_serializer.py",
                    start_line=1,
                    end_line=3,
                    provenance="static",
                ),
                GraphNode(
                    version_id=version,
                    id="a",
                    kind="method",
                    label="Serializer.loads",
                    path="serializer.py",
                    start_line=2,
                    end_line=3,
                    parent_id="p",
                    provenance="static",
                ),
                GraphNode(
                    version_id=version,
                    id="b",
                    kind="method",
                    label="Signer.unsign",
                    path="signer.py",
                    start_line=2,
                    end_line=3,
                    parent_id="q",
                    provenance="static",
                ),
                GraphNode(
                    version_id=version,
                    id="c",
                    kind="method",
                    label="Signer.verify_signature",
                    path="signer.py",
                    start_line=4,
                    end_line=5,
                    parent_id="q",
                    provenance="static",
                ),
                GraphNode(
                    version_id=version,
                    id="u",
                    kind="external",
                    label="signer.unsign",
                    path=None,
                    provenance="unresolved",
                ),
                GraphNode(
                    version_id=version,
                    id="v",
                    kind="external",
                    label="self.verify_signature",
                    path=None,
                    provenance="unresolved",
                ),
            ]
        )
        db.add_all(
            [
                GraphEdge(
                    version_id=version,
                    id="e1",
                    source="a",
                    target="u",
                    kind="calls",
                    path="serializer.py",
                    start_line=3,
                    end_line=3,
                    provenance="unresolved",
                ),
                GraphEdge(
                    version_id=version,
                    id="e2",
                    source="b",
                    target="v",
                    kind="calls",
                    path="signer.py",
                    start_line=3,
                    end_line=3,
                    provenance="unresolved",
                ),
            ]
        )
        db.flush()
        p = compile_context(db, repo, version, "feature_walkthrough", "Serializer.loads")
        assert p == compile_context(db, repo, version, "feature_walkthrough", "Serializer.loads")
        assert {e.symbol_name for e in p.evidence} == {
            "Serializer.loads",
            "Signer.unsign",
            "Signer.verify_signature",
            "test_invalid",
        }
        assert any(e.evidence_type == "test" for e in p.evidence)
        assert {a.description for a in p.aspects} >= {
            "Behavior implemented by Serializer.loads",
            "Behavior implemented by Signer.unsign",
            "Behavior implemented by Signer.verify_signature",
            "Observable successful return paths",
        }
        assert all(set(a.evidence_ids) <= {e.id for e in p.evidence} for a in p.aspects)
        assert p.estimated_input_tokens <= 6500
        assert all(e.repository_id == repo and e.version_id == version for e in p.evidence)
        assert any("not resolved" in m for m in p.missing_evidence)
        with pytest.raises(ValueError, match="revision not found"):
            compile_context(db, other, version, "feature_walkthrough", "Serializer.loads")
        edge = db.get(GraphEdge, (version, "e1"))
        edge.target = "b"
        edge.provenance = "inferred"
        db.flush()
        linked = compile_context(db, repo, version, "feature_walkthrough", "Serializer.loads")
        call = next(item for item in linked.relationships if item["target"] == "Signer.unsign")
        assert call["evidence_coverage"] == "both_endpoints"
        assert call["provenance"] == "inferred"
        assert {item.path for item in linked.evidence if item.id in call["evidence_ids"]} == {
            "serializer.py",
            "signer.py",
        }


def test_compiler_follows_persisted_work_with_http_evidence():
    from dataclasses import asdict
    from hashlib import sha256

    from app.architecture.indexing import prepare_snapshot
    from app.ingestion.models import Language, Snapshot
    from app.ingestion.models import SourceFile as SnapshotFile
    from app.intelligence.generation import _source_integrity

    sources = {
        "app/api.py": (
            "from .jobs import enqueue\n"
            '@router.post("/jobs")\n'
            "def create():\n    return enqueue()\n"
        ),
        "app/jobs.py": (
            "def enqueue():\n    job = Work()\n    session.add(job)\n    return job\n"
            "def claim():\n"
            '    candidate = select(Work).where(Work.status == "queued").with_for_update()\n'
            '    job.status = "running"\n    return job\n'
            "def publish():\n    db.execute(insert(Record))\n    version.published_at = now()\n"
        ),
        "app/worker.py": (
            "from .jobs import claim, publish\ndef run():\n    claim()\n    publish()\n"
        ),
        "tests/test_api.py": (
            "def test_create():\n"
            '    result = client.post("/jobs")\n'
            "    assert result.status_code == 202\n"
        ),
    }
    engine = create_engine("sqlite://")
    for table in (
        RepositoryVersion.__table__,
        SourceFile.__table__,
        GraphNode.__table__,
        GraphEdge.__table__,
    ):
        table.create(engine)
    snapshot_files = tuple(
        SnapshotFile(path, Language.PYTHON, source, sha256(source.encode()).hexdigest())
        for path, source in sources.items()
    )
    projection = prepare_snapshot(Snapshot("local:x", "x", "main", "a" * 40, snapshot_files))
    repo, version = uuid4(), uuid4()
    with Session(engine) as db:
        db.add(
            RepositoryVersion(
                id=version, repository_id=repo, commit_sha="a" * 40, published_at=datetime.now(UTC)
            )
        )
        db.add_all(
            [
                SourceFile(
                    id=uuid4(),
                    version_id=version,
                    path=f.path,
                    language=f.language.value,
                    content_hash=f.content_hash,
                    text=f.text,
                )
                for f in snapshot_files
            ]
        )
        db.add_all([GraphNode(version_id=version, **asdict(n)) for n in projection.nodes])
        db.add_all([GraphEdge(version_id=version, **asdict(e)) for e in projection.edges])
        db.flush()
        package = compile_context(
            db, repo, version, "feature_walkthrough", "create", {"seed_path": "app/api.py"}
        )
        assert package == compile_context(
            db, repo, version, "feature_walkthrough", "create", {"seed_path": "app/api.py"}
        )
        assert _source_integrity(db, package)
        names = {e.symbol_name for e in package.evidence}
        assert {"create", "enqueue", "claim", "run", "test_create"} <= names
        link = next(r for r in package.relationships if r["kind"] == "persisted_work")
        assert link["provenance"] == "inferred" and len(link["evidence_ids"]) == 2
        assert package.diagnostics["selected"]
        bounded = compile_context(
            db,
            repo,
            version,
            "feature_walkthrough",
            "create",
            {"seed_path": "app/api.py", "max_items": 1},
        )
        link = next(r for r in bounded.relationships if r["kind"] == "persisted_work")
        assert link["provenance"] == "unresolved"
        assert set(link["evidence_ids"]) <= {item.id for item in bounded.evidence}
        assert any("Selection limit excluded" in item for item in bounded.diagnostics["omitted"])
