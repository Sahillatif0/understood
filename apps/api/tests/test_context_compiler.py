from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.architecture.models import GraphEdge, GraphNode
from app.intelligence.context_compiler import compile_context
from app.repositories.models import RepositoryVersion, SourceFile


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
