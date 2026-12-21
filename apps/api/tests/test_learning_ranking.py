import os
from hashlib import sha256
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.architecture.indexing import Projection
from app.core.database import get_session_factory
from app.ingestion.models import Language, Snapshot, SourceFile
from app.learning.contextual import _evidence
from app.learning.curriculum import build_curriculum, track_for
from app.learning.indexing import (
    MAX_EVIDENCE_PER_CONCEPT,
    Evidence,
    evidence_priority,
    extract_concepts,
)
from app.learning.models import Concept, ConceptEvidence
from app.repositories.models import Repository, RepositoryVersion, Workspace
from app.repositories.models import SourceFile as DbSourceFile


def _source(path: str, text: str) -> SourceFile:
    return SourceFile(path, Language.PYTHON, text, sha256(text.encode()).hexdigest())


def _concept(identifier: str, name: str, paths: list[str], prerequisites=()):
    return SimpleNamespace(
        id=identifier,
        name=name,
        description=name,
        prerequisites=prerequisites,
        evidence=[
            SimpleNamespace(path=path, start_line=index + 1) for index, path in enumerate(paths)
        ],
    )


def _try_snippet() -> str:
    return "def handle():\n    try:\n        return 1\n    except ValueError:\n        return 0\n"


def test_evidence_priority_deprioritizes_non_app_paths_case_insensitively():
    app_a = Evidence("exceptions", "app/a.py", 1, 1, "app")
    app_b = Evidence("exceptions", "app/b.py", 1, 1, "app")
    app_late = Evidence("exceptions", "z_app/service.py", 1, 1, "app")
    tests_dir = Evidence("exceptions", "Tests/test_a.py", 1, 1, "tests")
    test_dir = Evidence("exceptions", "app/Test/helper.py", 1, 1, "test")
    migrations_dir = Evidence("exceptions", "app/Migrations/0001.py", 1, 1, "migrations")
    alembic_dir = Evidence("exceptions", "Alembic/env.py", 1, 1, "alembic")
    generated_dir = Evidence("exceptions", "app/GENERATED/client.py", 1, 1, "generated")

    ranked = sorted(
        [generated_dir, alembic_dir, migrations_dir, test_dir, tests_dir, app_late, app_b, app_a],
        key=evidence_priority,
    )

    assert [item.path for item in ranked] == [
        "app/a.py",
        "app/b.py",
        "z_app/service.py",
        "Alembic/env.py",
        "Tests/test_a.py",
        "app/GENERATED/client.py",
        "app/Migrations/0001.py",
        "app/Test/helper.py",
    ]


def test_extract_concepts_retains_app_code_after_more_than_24_migrations():
    migration_paths = [f"alembic/versions/{i:04d}_init.py" for i in range(1, 27)]
    app_paths = ["src/app/service.py", "src/app/handler.py", "z_app/worker.py"]
    files = tuple(_source(path, _try_snippet()) for path in (*migration_paths, *app_paths))
    snapshot = Snapshot("local:ranking", "ranking", "main", "a" * 40, files)

    result = extract_concepts(snapshot, Projection(nodes=(), edges=()))
    exceptions = [item for item in result if item.concept_id == "exceptions"]

    assert len(exceptions) == MAX_EVIDENCE_PER_CONCEPT
    assert [item.path for item in exceptions[: len(app_paths)]] == sorted(app_paths)
    expected_migrations = migration_paths[: MAX_EVIDENCE_PER_CONCEPT - len(app_paths)]
    assert [item.path for item in exceptions[len(app_paths) :]] == expected_migrations


def test_extract_concepts_deprioritizes_tests_migrations_alembic_and_generated():
    paths = [
        "app/generated/schema.py",
        "app/migrations/0001_init.py",
        "app/alembic/env.py",
        "app/tests/test_api.py",
        "app/test/helper.py",
        "z_app/core/service.py",
    ]
    files = tuple(_source(path, _try_snippet()) for path in paths)
    snapshot = Snapshot("local:deprioritize", "deprioritize", "main", "b" * 40, files)

    result = extract_concepts(snapshot, Projection(nodes=(), edges=()))
    exceptions = [item for item in result if item.concept_id == "exceptions"]

    assert [item.path for item in exceptions] == [
        "z_app/core/service.py",
        "app/alembic/env.py",
        "app/generated/schema.py",
        "app/migrations/0001_init.py",
        "app/test/helper.py",
        "app/tests/test_api.py",
    ]


def test_build_curriculum_prefers_app_code_after_more_than_24_migrations():
    migration_paths = [f"backend/migrations/{i:04d}_init.py" for i in range(1, 27)]
    evidence_paths = [
        *migration_paths,
        "backend/tests/test_service.py",
        "backend/generated/client.py",
        "z_app/main.py",
        "z_app/main.py",
        "z_app/routes.py",
        "z_app/worker.py",
        "z_app/zeta.py",
    ]

    result = build_curriculum([_concept("exceptions", "Exceptions", evidence_paths)], {})
    topics = result["tracks"][0]["topics"]
    topic = topics[0]

    assert topic["source"]["path"] == "z_app/main.py"
    assert [example["path"] for example in topic["examples"]] == [
        "z_app/main.py",
        "z_app/routes.py",
        "z_app/worker.py",
    ]


def test_build_curriculum_falls_back_when_only_boilerplate_exists():
    paths = [
        "backend/tests/test_one.py",
        "backend/migrations/0001_init.py",
        "backend/alembic/env.py",
        "backend/generated/types.py",
    ]
    result = build_curriculum([_concept("functions", "Functions", paths)], {})
    topic = result["tracks"][0]["topics"][0]

    assert topic["source"]["path"] == "backend/alembic/env.py"
    assert [example["path"] for example in topic["examples"]] == [
        "backend/alembic/env.py",
        "backend/generated/types.py",
        "backend/migrations/0001_init.py",
    ]


def test_build_curriculum_classifies_track_from_ranked_source_not_first_migration():
    result = build_curriculum(
        [
            _concept(
                "exceptions",
                "Exceptions",
                [
                    "backend/migrations/0001_init.py",
                    "frontend/src/App.tsx",
                ],
            )
        ],
        {},
    )
    assert [track["id"] for track in result["tracks"]] == ["frontend"]
    assert result["tracks"][0]["topics"][0]["source"]["path"] == "frontend/src/App.tsx"


@pytest.mark.parametrize(
    ("path", "concept_id", "expected"),
    [
        ("ai/agents/planner.py", "dependency-management", "fundamentals"),
        ("backend/migrations/0001_init.py", "dependency-management", "fundamentals"),
        ("src/ai/pipeline.py", "functions", "ai"),
        ("services/Agent/runner.py", "functions", "ai"),
        ("packages/agents/router.ts", "functions", "ai"),
        ("apps/LLM/prompt.py", "functions", "ai"),
        ("src/ai/migrations/001.py", "functions", "ai"),
        ("backend/ai/tool.py", "functions", "ai"),
        ("app/migration/001.py", "functions", "database"),
        ("app/migrations/001.py", "functions", "database"),
        ("alembic/env.py", "functions", "database"),
        ("src/database/session.py", "functions", "database"),
        ("src/db/repo.py", "functions", "database"),
        ("src/models/user.py", "functions", "database"),
        ("frontend/models/user.ts", "functions", "database"),
        ("frontend/src/page.tsx", "functions", "frontend"),
        ("apps/web/view.tsx", "functions", "frontend"),
        ("client/src/api.ts", "functions", "frontend"),
        ("ui/components/button.tsx", "functions", "frontend"),
        ("backend/components/panel.py", "functions", "frontend"),
        ("backend/service.py", "functions", "backend"),
        ("apps/api/routes.py", "functions", "backend"),
        ("server/handler.ts", "functions", "backend"),
        ("src\\WEB\\profile.tsx", "functions", "frontend"),
        # Matching keywords only in the filename do not trigger directory classification.
        ("src/database.py", "functions", "architecture"),
        ("src/client.ts", "functions", "architecture"),
        ("src/server.py", "functions", "architecture"),
        ("src/agent.py", "functions", "architecture"),
        ("utils/helpers.py", "functions", "architecture"),
    ],
)
def test_track_for_directory_classification(path: str, concept_id: str, expected: str):
    assert track_for(path, concept_id) == expected


@pytest.mark.skipif(
    not os.getenv("UNDERSTOOD_TEST_DATABASE"), reason="requires migrated PostgreSQL"
)
def test_evidence_prefers_app_code_and_honors_explicit_source_selection(monkeypatch):
    version_id = uuid4()
    concept_id = "exceptions"
    file_text = "\n".join(f"line_{i} = {i}" for i in range(1, 30)) + "\n"
    migration_path = "app/migrations/0001_init.py"
    app_path = "z_app/service.py"
    paths = [
        "app/alembic/env.py",
        "app/generated/client.py",
        migration_path,
        "app/tests/test_service.py",
        app_path,
    ]

    with get_session_factory()() as db:
        if db.get(Concept, concept_id) is None:
            db.add(
                Concept(
                    id=concept_id,
                    name="Exception handling",
                    category="Programming",
                    description="Respond to failures.",
                    aliases=[],
                )
            )
            db.flush()
        workspace = Workspace(slug=f"ranking-{uuid4().hex}")
        db.add(workspace)
        db.flush()
        repo = Repository(
            workspace_id=workspace.id,
            source_kind="local",
            source_key=f"test:{uuid4()}",
            name="Ranking fixture",
        )
        db.add(repo)
        db.flush()
        version = RepositoryVersion(id=version_id, repository_id=repo.id, commit_sha="c" * 40)
        db.add(version)
        db.flush()

        for path in paths:
            db.add(
                DbSourceFile(
                    version_id=version_id,
                    path=path,
                    language="python",
                    content_hash=sha256(file_text.encode()).hexdigest(),
                    text=file_text,
                )
            )
            db.add(
                ConceptEvidence(
                    version_id=version_id,
                    concept_id=concept_id,
                    path=path,
                    start_line=5,
                    end_line=5,
                    explanation=f"Evidence in {path}",
                    detection_method="static_analysis",
                    confidence="direct",
                )
            )
        # Add a second occurrence inside the migration file to verify line proximity.
        db.add(
            ConceptEvidence(
                version_id=version_id,
                concept_id=concept_id,
                path=migration_path,
                start_line=20,
                end_line=20,
                explanation="Second evidence in migration",
                detection_method="static_analysis",
                confidence="direct",
            )
        )
        db.flush()

        default_evidence, default_rows = _evidence(db, version, concept_id, path=None, line=None)
        assert default_evidence[0]["path"] == app_path
        assert default_rows[0].path == app_path

        explicit_evidence, explicit_rows = _evidence(
            db, version, concept_id, path=migration_path, line=None
        )
        assert explicit_evidence[0]["path"] == migration_path
        assert explicit_rows[0].start_line == 5

        line_evidence, line_rows = _evidence(db, version, concept_id, path=migration_path, line=19)
        assert line_evidence[0]["path"] == migration_path
        assert line_rows[0].start_line == 20
        assert line_evidence[0]["start_line"] <= 20 <= line_evidence[0]["end_line"]

        from app.learning import routes

        monkeypatch.setattr(routes, "get_version", lambda *_: version)
        response = routes.concepts(repo.id, version_id, db)
        indexed = next(topic for topic in response.concepts if topic.id == concept_id)
        assert indexed.evidence[0].path == app_path
        assert indexed.evidence[-1].path != app_path
        db.rollback()
