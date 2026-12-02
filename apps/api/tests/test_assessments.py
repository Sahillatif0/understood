import asyncio
import os
from datetime import timedelta
from uuid import uuid4

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.orm import sessionmaker
from sqlalchemy.schema import CreateSchema, DropSchema

from app.architecture.models import GraphNode
from app.assessments.generation import python_drafts, source_drafts
from app.assessments.models import (
    Assessment,
    AssessmentAttempt,
    AssessmentConcept,
    EvaluationResult,
)
from app.assessments.routes import router
from app.core.database import Base, get_engine
from app.learning.models import Concept, ConceptEvidence, ConceptPrerequisite
from app.mastery.models import ConceptMastery
from app.mastery.scheduling import remove_repository_history, review_interval
from app.repositories.models import Repository, RepositoryVersion, SourceFile, Workspace


def test_safe_arithmetic_uses_source_and_declines_function_calls() -> None:
    source = SourceFile(
        path="mathlib.py",
        text="def calculate(n):\n    return 2 * n - 1\n",
    )
    prediction = python_drafts(source, "predict", "easy")[0]
    assert prediction.expected == "5"
    assert (prediction.start_line, prediction.end_line) == (2, 2)
    assert python_drafts(source, "debug", "easy")[0].expected == "-"
    source.text = "def unsafe(n):\n    return lookup(n) + 1\n"
    assert python_drafts(source, "predict", "easy") == []


def test_intervals_reward_unassisted_success_and_reset_on_error() -> None:
    assert review_interval(True, 0, 1) == (2, timedelta(days=3))
    assert review_interval(True, 2, 3) == (3, timedelta(days=1))
    assert review_interval(False, 0, 3) == (0, timedelta(days=1))
    assert review_interval(True, 0, 20) == (21, timedelta(days=30))


def test_javascript_explain_and_defend_use_function_syntax() -> None:
    source = SourceFile(
        path="request.ts",
        language="typescript",
        text="const query = async (id: string) => fetch(id);",
    )
    explained = source_drafts(source, "explain", "easy")[0]
    assert explained.concept_id == "async"
    assert explained.expected.startswith("A Promise")
    assert source_drafts(source, "defend", "easy")[0].concept_id == "async"


@pytest.fixture
def practice(monkeypatch):
    engine = get_engine()
    schema = f"test_practice_{uuid4().hex}"
    isolated = engine.execution_options(schema_translate_map={None: schema})
    tables = [
        Workspace,
        Repository,
        RepositoryVersion,
        SourceFile,
        GraphNode,
        Concept,
        ConceptEvidence,
        ConceptPrerequisite,
        Assessment,
        AssessmentConcept,
        AssessmentAttempt,
        EvaluationResult,
        ConceptMastery,
    ]
    factory = sessionmaker(isolated, expire_on_commit=False)
    with engine.begin() as connection:
        connection.execute(CreateSchema(schema))
    try:
        Base.metadata.create_all(isolated, tables=[model.__table__ for model in tables])
        with factory.begin() as session:
            workspace = Workspace(slug="local")
            concept = Concept(
                id="functions",
                name="Functions",
                category="Programming",
                description="Group callable behavior.",
            )
            session.add_all([workspace, concept])
            session.flush()
            repo = Repository(
                workspace_id=workspace.id,
                source_kind="github",
                source_key="github:example/practice",
                name="practice",
            )
            session.add(repo)
            session.flush()
            from datetime import UTC, datetime

            version = RepositoryVersion(
                repository_id=repo.id,
                commit_sha="a" * 40,
                branch="main",
                published_at=datetime.now(UTC),
            )
            session.add(version)
            session.flush()
            session.add_all(
                [
                    SourceFile(
                        version_id=version.id,
                        path="mathlib.py",
                        language="python",
                        content_hash="b" * 64,
                        text="def add(n, *, step=1):\n    return n + step\n",
                    ),
                    ConceptEvidence(
                        version_id=version.id,
                        concept_id=concept.id,
                        path="mathlib.py",
                        start_line=1,
                        end_line=2,
                        explanation="Function definition.",
                        detection_method="static",
                        confidence="verified",
                    ),
                ]
            )
            version_id = version.id
        monkeypatch.setattr("app.assessments.routes.get_session_factory", lambda: factory)
        app = FastAPI()
        app.include_router(router)
        yield app, version_id, factory
    finally:
        with engine.begin() as connection:
            connection.execute(DropSchema(schema, cascade=True))


@pytest.mark.skipif(not os.getenv("UNDERSTOOD_TEST_DATABASE"), reason="Requires PostgreSQL.")
def test_assessment_lifecycle_is_grounded_versioned_and_idempotent(practice) -> None:
    app, version_id, factory = practice

    async def scenario() -> None:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://localhost"
        ) as client:
            await _exercise(client, version_id)

    asyncio.run(scenario())
    with factory.begin() as session:
        version = session.get(RepositoryVersion, version_id)
        repo = session.get(Repository, version.repository_id)
        remove_repository_history(session, repo)
        assert session.get(ConceptMastery, (repo.workspace_id, "functions")) is None


async def _exercise(client, version_id) -> None:
    for category in ("explain", "debug", "defend"):
        result = await client.post(
            "/api/v1/assessments",
            json={
                "version_id": str(version_id),
                "category": category,
                "path": "mathlib.py",
                "concept_id": "functions",
            },
        )
        assert result.status_code == 201, result.text
        assert result.json()["concept_ids"] == ["functions"]

    created = await client.post(
        "/api/v1/assessments",
        json={
            "version_id": str(version_id),
            "category": "predict",
            "concept_id": "functions",
        },
    )
    assert created.status_code == 201, created.text
    assessment = created.json()
    assert {"answer", "rubric", "hints", "explanation"}.isdisjoint(assessment)
    assert assessment["evidence"] == [{"path": "mathlib.py", "start_line": 2, "end_line": 2}]
    path = f"/api/v1/assessments/{assessment['id']}"
    hint = await client.post(f"{path}/hints")
    assert hint.json()["index"] == 1
    choice = next(option for option in assessment["choices"] if option["label"] == "5")
    answer = {"answer": choice["id"], "idempotency_key": str(uuid4())}
    result = await client.post(f"{path}/attempts", json=answer)
    assert result.status_code == 200, result.text
    evaluation = result.json()
    assert evaluation["correct"] is True
    assert evaluation["hints_used"] == 1
    assert evaluation["evidence"] == assessment["evidence"]
    assert evaluation["expected_answer"] == "5"
    assert (await client.post(f"{path}/attempts", json=answer)).json() == evaluation
    saved = await client.get(f"/api/v1/attempts/{evaluation['attempt_id']}/evaluation")
    assert saved.json() == evaluation
    assert len((await client.get("/api/v1/progress")).json()["items"]) == 1
    review = (await client.get("/api/v1/reviews")).json()["items"][0]
    assert review["concept_id"] == "functions"
    assert review["attempts"] == review["successes"] == 1
