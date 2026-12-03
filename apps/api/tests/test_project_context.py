from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.architecture.models import GraphEdge, GraphNode
from app.core.config import ROOT
from app.intelligence.project_context import compile_project_context
from app.repositories.models import RepositoryVersion, SourceFile


def test_scoped_project_evidence_uses_existing_full_stack_fixture():
    engine = create_engine("sqlite://")
    for table in (
        RepositoryVersion.__table__,
        SourceFile.__table__,
        GraphNode.__table__,
        GraphEdge.__table__,
    ):
        table.create(engine)
    repo, version = uuid4(), uuid4()
    with Session(engine) as db:
        db.add(
            RepositoryVersion(
                id=version, repository_id=repo, commit_sha="a" * 40, published_at=datetime.now(UTC)
            )
        )
        for file in sorted((ROOT / "benchmarks" / "fixture").rglob("*")):
            if file.is_file():
                db.add(
                    SourceFile(
                        id=uuid4(),
                        version_id=version,
                        path=file.relative_to(ROOT).as_posix(),
                        language="python" if file.suffix == ".py" else "typescript",
                        content_hash="a" * 64,
                        text=file.read_text(encoding="utf-8"),
                    )
                )
        db.add(
            SourceFile(
                id=uuid4(),
                version_id=version,
                path="outside.py",
                language="python",
                content_hash="b" * 64,
                text="PRIVATE_OUTSIDE_SCOPE",
            )
        )
        db.flush()
        p = compile_project_context(db, repo, version, "benchmarks/fixture")
        assert p == compile_project_context(db, repo, version, "benchmarks/fixture")
        content = "\n".join(e.content for e in p.evidence)
        assert "/orders/{order_id}" in content and '"/orders"' in content
        assert "lookup_record" in content and "PRIVATE_OUTSIDE_SCOPE" not in content
        assert p.estimated_input_tokens <= 6500
        with pytest.raises(ValueError, match="Invalid project scope"):
            compile_project_context(db, repo, version, "../secret")
        with pytest.raises(ValueError, match="revision not found"):
            compile_project_context(db, uuid4(), version, "benchmarks/fixture")
