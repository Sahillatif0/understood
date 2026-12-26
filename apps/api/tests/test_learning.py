import os
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.architecture.indexing import persist_projection, prepare_snapshot
from app.assessments.models import (
    Assessment,
    AssessmentAttempt,
    AssessmentConcept,
    EvaluationResult,
)
from app.core.database import get_session_factory
from app.experience.models import Briefing
from app.ingestion.models import Language, Snapshot, SourceFile
from app.learning.contextual import _saved_walkthrough, validate_lesson
from app.learning.indexing import extract_concepts, persist_concepts
from app.learning.routes import concepts, knowledge_map
from app.mastery.models import ConceptMastery
from app.mastery.scheduling import record_practice
from app.repositories.models import Repository, RepositoryVersion, Workspace


def source(path: str, language: Language, text: str) -> SourceFile:
    return SourceFile(path, language, text, sha256(text.encode()).hexdigest())


def test_lesson_must_cite_the_selected_occurrence():
    evidence = [{"id": "selected"}, {"id": "neighbor"}]
    lesson = {
        "meaning": "A predicate selects items.",
        "why": "It preserves only matching items.",
        "tradeoffs": ["Complex predicates can be harder to read."],
        "misconceptions": ["A filter mutates the original list in place."],
        "example": "Imagine filtering a list of prices.",
        "observations": [{"text": "The predicate checks a bound.", "evidence_ids": ["neighbor"]}],
        "walkthrough": [{"text": "Trace the condition check.", "evidence_ids": ["selected"]}],
        "alternatives": ["Use an explicit loop when multiple side effects are needed."],
        "what_if": "What might change if the comparison boundary were strict?",
        "exercise": "Predict which items pass the selected predicate.",
        "hint": "Check the comparison operator against a boundary value.",
        "criteria": ["Identify the predicate", "Explain the boundary case"],
        "limitations": [],
    }
    with pytest.raises(ValueError, match="selected occurrence"):
        validate_lesson(lesson, evidence)
    lesson["observations"][0]["evidence_ids"].append("selected")
    assert not validate_lesson(lesson, evidence)[1]
    lesson["walkthrough"] = [{"text": "An unsupported step", "evidence_ids": ["missing"]}]
    with pytest.raises(ValueError, match="Unknown lesson citation"):
        validate_lesson(lesson, evidence)
    lesson["walkthrough"][0]["evidence_ids"] = ["selected"]
    assert validate_lesson(lesson, evidence)[0]["walkthrough"][0]["text"] == "An unsupported step"


@pytest.mark.skipif(
    not os.getenv("UNDERSTOOD_TEST_DATABASE"), reason="requires migrated PostgreSQL"
)
def test_saved_walkthrough_reuse_requires_exact_line_and_revision():
    version = uuid4()
    concept = SimpleNamespace(name="Filtering", id="filtering", aliases=[])
    with get_session_factory()() as db:
        workspace = Workspace(slug=f"lesson-cache-{uuid4().hex}")
        db.add(workspace)
        db.flush()
        repo = Repository(
            workspace_id=workspace.id,
            source_kind="local",
            source_key=f"test:{uuid4()}",
            name="Cache fixture",
        )
        db.add(repo)
        db.flush()
        db.add(RepositoryVersion(id=version, repository_id=repo.id, commit_sha="a" * 40))
        db.flush()
        db.add(
            Briefing(
                version_id=version,
                key="v3:walkthrough",
                document={
                    "status": "generated",
                    "data": {
                        "steps": [
                            {
                                "concepts": ["Filtering"],
                                "evidence_ids": ["saved"],
                                "simple_explanation": "Keeps matching values.",
                            }
                        ]
                    },
                    "evidence": [
                        {
                            "id": "saved",
                            "path": "app.py",
                            "start_line": 3,
                            "end_line": 3,
                            "content": "keep(value)",
                        }
                    ],
                },
            )
        )
        evidence = [
            {
                "id": "current",
                "path": "app.py",
                "start_line": 2,
                "end_line": 3,
                "content": "keep(value)\nremove(value)",
            }
        ]
        assert _saved_walkthrough(db, version, concept, evidence) is None
        evidence[0]["content"] = "remove(value)\nkeep(value)"
        assert _saved_walkthrough(db, uuid4(), concept, evidence) is None
        assert _saved_walkthrough(db, version, concept, evidence) == {
            "text": "Keeps matching values.",
            "evidence_id": "current",
        }


def fixture() -> Snapshot:
    return Snapshot(
        "local:learning",
        "learning",
        "main",
        "a" * 40,
        (
            source(
                "server.py",
                Language.PYTHON,
                "from fastapi import FastAPI\n"
                "app = FastAPI()\n"
                "@app.get('/')\n"
                "async def home(value: int):\n"
                "    def inner():\n"
                "        return value\n"
                "    return inner()\n",
            ),
            source(
                "index.tsx",
                Language.TSX,
                'import { useState } from "react";\n'
                "function App() {\n"
                "  const [count, setCount] = useState(0);\n"
                "  return <main><span>{count}</span></main>;\n"
                "}",
            ),
            source("comment.py", Language.PYTHON, "# async await try with yield\n"),
        ),
    )


def test_concept_evidence_tracks_constructs_and_framework_inference() -> None:
    snapshot = fixture()
    graph = prepare_snapshot(snapshot)
    records = extract_concepts(snapshot, graph)
    assert records == extract_concepts(snapshot, graph)
    indexed = {(item.concept_id, item.path): item for item in records}

    assert indexed["closures", "server.py"].start_line == 5
    assert indexed["async", "server.py"].symbol_id is not None
    assert indexed["type-annotations", "server.py"].confidence == "direct"
    assert indexed["http-routing", "server.py"].detection_method == "framework_convention"
    assert indexed["component-composition", "index.tsx"].start_line == 4
    assert indexed["state-management", "index.tsx"].confidence == "inferred"
    assert not any(item.path == "comment.py" for item in records)


@pytest.mark.skipif(
    not os.getenv("UNDERSTOOD_TEST_DATABASE"), reason="requires migrated PostgreSQL"
)
def test_learning_reads_repository_evidence_and_unassessed_prerequisites(monkeypatch) -> None:
    snapshot = fixture()
    graph = prepare_snapshot(snapshot)
    evidence = extract_concepts(snapshot, graph)
    with get_session_factory()() as session:
        workspace = Workspace(slug=f"learning-test-{uuid4().hex}")
        session.add(workspace)
        session.flush()
        from app.repositories import routes as repository_routes

        monkeypatch.setattr(
            repository_routes,
            "_repositories",
            lambda: select(Repository).where(Repository.workspace_id == workspace.id),
        )
        repository = Repository(
            workspace_id=workspace.id,
            source_kind="local",
            source_key=f"local:learning-{uuid4()}",
            name=snapshot.name,
        )
        session.add(repository)
        session.flush()
        version = RepositoryVersion(
            repository_id=repository.id,
            commit_sha=snapshot.commit_sha,
            published_at=datetime.now(UTC),
        )
        session.add(version)
        session.flush()
        persist_projection(session, version.id, graph)
        persist_concepts(session, version.id, evidence)
        persist_concepts(session, version.id, evidence)

        response = concepts(repository.id, version.id, session)
        assert "async" in {topic.id for topic in response.concepts}
        async_topic = next(topic for topic in response.concepts if topic.id == "async")
        assert len(async_topic.evidence) == 1
        assert async_topic.evidence[0].path == "server.py"

        knowledge = knowledge_map(repository.id, version.id, session)
        assert all(node.mastery == "unassessed" for node in knowledge.nodes)
        assert any(
            edge.concept_id == "async" and edge.prerequisite_id == "functions"
            for edge in knowledge.edges
        )
        assert ("async", "decorators") in {(edge.source, edge.target) for edge in knowledge.related}

        assessment = Assessment(
            version_id=version.id,
            category="explain",
            difficulty="easy",
            prompt="What does async mean?",
            choices=[{"id": "A", "text": "May suspend"}],
            answer="A",
            explanation="It declares a coroutine function.",
            hints=[],
            evidence=[],
            rubric="Match the correct option.",
        )
        session.add(assessment)
        session.flush()
        attempt = AssessmentAttempt(
            assessment_id=assessment.id,
            idempotency_key=uuid4(),
            answer="A",
            hints_used=0,
        )
        session.add(attempt)
        session.flush()
        now = datetime.now(UTC)
        attempt.created_at = now
        session.add(AssessmentConcept(assessment_id=assessment.id, concept_id="async"))
        session.add(
            EvaluationResult(
                attempt_id=attempt.id, correct=True, method="deterministic-choice-v1", feedback="ok"
            )
        )
        record_practice(
            session,
            workspace.id,
            ["async"],
            attempt_id=attempt.id,
            practiced_at=now,
            correct=True,
            hints_used=0,
        )
        session.flush()

        nodes = {node.id: node for node in knowledge_map(repository.id, version.id, session).nodes}
        assert nodes["async"].mastery == "demonstrated"
        assert nodes["async"].attempts == 1
        assert nodes["async"].due_at == now + timedelta(days=1)
        assert nodes["functions"].mastery == "unassessed"

        progress = session.get(ConceptMastery, (workspace.id, "async"))
        assert progress is not None
        progress.due_at = now - timedelta(seconds=1)
        session.flush()
        nodes = {node.id: node for node in knowledge_map(repository.id, version.id, session).nodes}
        assert nodes["async"].mastery == "demonstrated"
        attempt.created_at = now - timedelta(days=2)
        session.flush()
        nodes = {node.id: node for node in knowledge_map(repository.id, version.id, session).nodes}
        assert nodes["async"].mastery == "retention_review_due"


@pytest.mark.skipif(
    not os.getenv("UNDERSTOOD_TEST_DATABASE"), reason="requires migrated PostgreSQL"
)
def test_lesson_cache_reuse_requires_same_repository_and_evidence(monkeypatch):
    from app.learning import grounded

    monkeypatch.setattr(grounded, "v3_provider_identity", lambda _: ("test", "model", "endpoint"))
    with get_session_factory()() as db:
        workspace = Workspace(slug=f"reuse-test-{uuid4().hex}")
        db.add(workspace)
        db.flush()
        repositories = [
            Repository(
                workspace_id=workspace.id,
                source_kind="local",
                source_key=f"test:{uuid4()}",
                name="Reuse",
            )
            for _ in range(2)
        ]
        db.add_all(repositories)
        db.flush()
        versions = [
            RepositoryVersion(
                repository_id=repo.id, commit_sha=uuid4().hex, published_at=datetime.now(UTC)
            )
            for repo in (repositories[0], repositories[0], repositories[1])
        ]
        versions[1].published_at = versions[0].published_at + timedelta(days=2)
        db.add_all(versions)
        db.flush()
        between = RepositoryVersion(
            repository_id=repositories[0].id,
            commit_sha=uuid4().hex,
            published_at=versions[0].published_at
            + (versions[1].published_at - versions[0].published_at) / 2,
        )
        historical = RepositoryVersion(
            repository_id=repositories[0].id,
            commit_sha=uuid4().hex,
            published_at=versions[0].published_at - timedelta(days=1),
        )
        db.add_all([between, historical])
        db.flush()
        payload = {
            "evidence": [{"id": "E1", "hash": "hash", "version_id": str(versions[0].id)}],
            "depth": "simple",
        }
        reusable = {"evidence": [{"id": "E1", "hash": "hash"}], "depth": "simple"}
        schema = {}
        reuse_key = "v3-learning-reuse:lesson:" + grounded.digest(
            [
                "lesson",
                "prompt",
                reusable,
                schema,
                "test",
                "model",
                grounded.digest("endpoint"),
                "low",
                1300,
            ]
        )
        db.add(
            Briefing(
                version_id=versions[0].id,
                key=reuse_key,
                document={
                    "data": {"answer": "cited"},
                    "usage": {"requests": 1},
                    "status": "generated",
                },
            )
        )
        db.flush()
        db.add(
            Briefing(
                version_id=between.id,
                key=reuse_key,
                document={
                    "data": {"invalid": True},
                    "usage": {"requests": 1},
                    "status": "generated",
                },
            )
        )
        db.flush()

        def validate(raw):
            if raw.get("invalid"):
                raise ValueError("invalid")
            return raw, False

        def read(version, evidence_hash="hash", validator=validate):
            payload["evidence"][0].update(version_id=str(version.id), hash=evidence_hash)
            return grounded.structured_learning(
                db, version.id, "lesson", "prompt", payload, schema, validator
            )

        assert read(versions[1])["cached"] is True
        assert read(versions[1])["usage"] == {"requests": 0, "provider": "test", "model": "model"}
        assert read(historical)["cached"] is False
        assert read(versions[1], "changed")["cached"] is False
        assert read(versions[2])["cached"] is False

        def reject(_):
            raise ValueError("stale citation")

        assert read(versions[1], validator=reject)["cached"] is False

        exact_key = "v3-learning:lesson:" + grounded.digest(
            [
                "lesson",
                "prompt",
                payload,
                schema,
                "test",
                "model",
                grounded.digest("endpoint"),
                "low",
                1300,
            ]
        )
        db.add(
            Briefing(
                version_id=versions[1].id,
                key=exact_key,
                document={"data": {"answer": "exact"}, "status": "generated"},
            )
        )
        db.flush()
        exact = read(versions[1])
        assert exact["cached"] is True
        assert exact["data"] == {"answer": "exact"}
        assert exact["usage"] == {"requests": 0, "provider": "test", "model": "model"}


@pytest.mark.skipif(
    not os.getenv("UNDERSTOOD_TEST_DATABASE"), reason="requires migrated PostgreSQL"
)
def test_knowledge_activity_preserves_progress_beyond_300_events():
    from app.learning.contextual import knowledge_activity
    from app.learning.models import ConceptEvidence, LearningEvent

    with get_session_factory()() as db:
        workspace = Workspace(slug=f"activity-cap-{uuid4().hex}")
        db.add(workspace)
        db.flush()
        repo = Repository(
            workspace_id=workspace.id,
            source_kind="local",
            source_key=f"test:{uuid4()}",
            name="Activity cap",
        )
        db.add(repo)
        db.flush()
        base = datetime.now(UTC)
        version = RepositoryVersion(
            repository_id=repo.id,
            commit_sha=uuid4().hex,
            published_at=base,
        )
        db.add(version)
        db.flush()
        from app.learning.indexing import persist_concepts

        persist_concepts(db, version.id, ())
        db.add(
            ConceptEvidence(
                version_id=version.id,
                concept_id="async",
                path="app.py",
                start_line=1,
                end_line=2,
                explanation="Async function.",
                detection_method="ast",
                confidence="direct",
            )
        )
        db.add(
            LearningEvent(
                version_id=version.id,
                concept_id="async",
                kind="practiced",
                created_at=base - timedelta(days=10),
                details={
                    "evidence": [],
                    "evaluation": {"data": {"outcome": "correct"}},
                },
            )
        )
        db.add_all(
            [
                LearningEvent(
                    version_id=version.id,
                    concept_id="functions",
                    kind="practiced",
                    created_at=base - timedelta(minutes=i),
                    details={"evidence": []},
                )
                for i in range(305)
            ]
        )
        db.flush()

        activity = knowledge_activity(db, version)
        assert activity["states"]["async"] == "demonstrated"
        assert activity["states"]["functions"] == "practiced"
        assert len(activity["attempts"]) == 30


@pytest.mark.skipif(
    not os.getenv("UNDERSTOOD_TEST_DATABASE"), reason="requires migrated PostgreSQL"
)
def test_knowledge_activity_tracks_recently_explored_with_snapshot_scoping_and_focus():
    from app.learning.contextual import knowledge_activity
    from app.learning.models import ConceptEvidence, LearningEvent

    with get_session_factory()() as db:
        workspace = Workspace(slug=f"recently-explored-{uuid4().hex}")
        db.add(workspace)
        db.flush()
        repo = Repository(
            workspace_id=workspace.id,
            source_kind="local",
            source_key=f"test:{uuid4()}",
            name="Recently explored",
        )
        db.add(repo)
        db.flush()
        base = datetime.now(UTC)
        older = RepositoryVersion(
            repository_id=repo.id,
            commit_sha=uuid4().hex,
            published_at=base - timedelta(hours=2),
        )
        current = RepositoryVersion(
            repository_id=repo.id,
            commit_sha=uuid4().hex,
            published_at=base - timedelta(hours=1),
        )
        future = RepositoryVersion(
            repository_id=repo.id,
            commit_sha=uuid4().hex,
            published_at=base + timedelta(hours=1),
        )
        db.add_all([older, current, future])
        db.flush()
        from app.learning.indexing import persist_concepts

        persist_concepts(db, current.id, ())

        def add_evidence(ver, concept_id, path, line):
            db.add(
                ConceptEvidence(
                    version_id=ver.id,
                    concept_id=concept_id,
                    path=path,
                    start_line=line,
                    end_line=line + 1,
                    explanation=f"{concept_id} evidence",
                    detection_method="ast",
                    confidence="direct",
                )
            )

        # classes is first seen in older, functions is first seen in current.
        add_evidence(older, "classes", "models.py", 10)
        add_evidence(older, "exceptions", "errors.py", 5)
        add_evidence(older, "async", "worker.py", 1)

        add_evidence(current, "classes", "models.py", 10)
        add_evidence(current, "functions", "app.py", 20)
        add_evidence(current, "async", "worker.py", 1)

        add_evidence(future, "decorators", "routes.py", 1)

        latest_classes_at = base - timedelta(minutes=10)
        earlier_functions_at = base - timedelta(minutes=30)

        db.add_all(
            [
                # Older explored event for classes without focus
                LearningEvent(
                    version_id=older.id,
                    concept_id="classes",
                    kind="explored",
                    created_at=base - timedelta(minutes=90),
                    details={},
                ),
                # Latest explored event for classes with focus/depth
                LearningEvent(
                    version_id=current.id,
                    concept_id="classes",
                    kind="explored",
                    created_at=latest_classes_at,
                    details={
                        "focus": {
                            "path": "models.py",
                            "line": 10,
                            "depth": "detailed",
                        }
                    },
                ),
                # functions was first indexed later than classes, but explored earlier
                LearningEvent(
                    version_id=current.id,
                    concept_id="functions",
                    kind="explored",
                    created_at=earlier_functions_at,
                    details={},
                ),
                # async was explored more recently, then practiced (state != explored)
                LearningEvent(
                    version_id=current.id,
                    concept_id="async",
                    kind="explored",
                    created_at=base - timedelta(minutes=5),
                    details={"focus": {"depth": "technical"}},
                ),
                LearningEvent(
                    version_id=current.id,
                    concept_id="async",
                    kind="practiced",
                    created_at=base - timedelta(minutes=1),
                    details={"evidence": []},
                ),
                # exceptions was explored in older snapshot but is absent from current
                LearningEvent(
                    version_id=older.id,
                    concept_id="exceptions",
                    kind="explored",
                    created_at=base - timedelta(minutes=70),
                    details={},
                ),
                # decorators was explored in a future snapshot
                LearningEvent(
                    version_id=future.id,
                    concept_id="decorators",
                    kind="explored",
                    created_at=base + timedelta(minutes=5),
                    details={},
                ),
            ]
        )
        db.flush()

        activity = knowledge_activity(db, current)

        # Backward compatibility: `recent` still reflects concept first_seen order
        # (tie-broken by Concept.name).
        assert [item["id"] for item in activity["recent"]] == [
            "functions",
            "async",
            "classes",
        ]

        # `recently_explored` reflects LearningEvent timestamps scoped to current snapshot
        # and only includes explored-only concepts still present in the snapshot.
        explored = activity["recently_explored"]
        assert [item["id"] for item in explored] == ["classes", "functions"]
        assert explored[0]["explored_at"] == latest_classes_at
        assert explored[0]["focus"] == {
            "path": "models.py",
            "line": 10,
            "depth": "detailed",
        }
        assert explored[1]["explored_at"] == earlier_functions_at
        assert "focus" not in explored[1]

        # Older snapshot sees only events through `older` and concepts indexed in `older`.
        older_activity = knowledge_activity(db, older)
        assert [item["id"] for item in older_activity["recently_explored"]] == [
            "exceptions",
            "classes",
        ]


@pytest.mark.skipif(
    not os.getenv("UNDERSTOOD_TEST_DATABASE"), reason="requires migrated PostgreSQL"
)
def test_contextual_activity_updates_explored_timestamp_and_focus_without_duplicating():
    from app.learning.models import ConceptEvidence, LearningEvent
    from app.learning.routes import ActivityAction, contextual_activity

    with get_session_factory()() as db:
        workspace = db.scalar(select(Workspace).where(Workspace.slug == "local"))
        if workspace is None:
            workspace = Workspace(slug="local")
            db.add(workspace)
            db.flush()
        repo = Repository(
            workspace_id=workspace.id,
            source_kind="local",
            source_key=f"test:{uuid4()}",
            name="Explored upsert",
        )
        db.add(repo)
        db.flush()
        version = RepositoryVersion(
            repository_id=repo.id,
            commit_sha=uuid4().hex,
            published_at=datetime.now(UTC),
        )
        db.add(version)
        db.flush()
        from app.learning.indexing import persist_concepts

        persist_concepts(db, version.id, ())
        db.add_all(
            [
                ConceptEvidence(
                    version_id=version.id,
                    concept_id="classes",
                    path="models.py",
                    start_line=10,
                    end_line=15,
                    explanation="Class definition.",
                    detection_method="ast",
                    confidence="direct",
                ),
                ConceptEvidence(
                    version_id=version.id,
                    concept_id="functions",
                    path="app.py",
                    start_line=5,
                    end_line=8,
                    explanation="Function definition.",
                    detection_method="ast",
                    confidence="direct",
                ),
            ]
        )
        db.flush()

        # 1. Record classes with initial focus/depth.
        first = contextual_activity(
            repo.id,
            version.id,
            "classes",
            ActivityAction(action="explored", path="models.py", line=10, depth="simple"),
            db,
        )
        assert [item["id"] for item in first["recently_explored"]] == ["classes"]
        first_at = first["recently_explored"][0]["explored_at"]
        assert first["recently_explored"][0]["focus"] == {
            "path": "models.py",
            "line": 10,
            "depth": "simple",
        }

        # 2. Explore functions next so it leads recently_explored.
        second = contextual_activity(
            repo.id,
            version.id,
            "functions",
            ActivityAction(action="explored"),
            db,
        )
        assert [item["id"] for item in second["recently_explored"]] == ["functions", "classes"]
        assert "focus" not in second["recently_explored"][0]

        # 3. Reopen classes with updated line/depth: moves to front, refreshes timestamp,
        #    and stays bounded to one explored row per (version_id, concept_id).
        reopened = contextual_activity(
            repo.id,
            version.id,
            "classes",
            ActivityAction(action="explored", path="models.py", line=12, depth="detailed"),
            db,
        )
        assert [item["id"] for item in reopened["recently_explored"]] == ["classes", "functions"]
        reopened_at = reopened["recently_explored"][0]["explored_at"]
        assert reopened_at > first_at
        assert reopened["recently_explored"][0]["focus"] == {
            "path": "models.py",
            "line": 12,
            "depth": "detailed",
        }

        # 4. Backward-compatible client sends only {"action": "explored"}:
        #    advances timestamp while preserving previously recorded focus.
        legacy = contextual_activity(
            repo.id,
            version.id,
            "classes",
            ActivityAction(action="explored"),
            db,
        )
        assert legacy["recently_explored"][0]["explored_at"] > reopened_at
        assert legacy["recently_explored"][0]["focus"] == {
            "path": "models.py",
            "line": 12,
            "depth": "detailed",
        }

        explored_rows = list(
            db.scalars(
                select(LearningEvent).where(
                    LearningEvent.version_id == version.id,
                    LearningEvent.kind == "explored",
                )
            )
        )
        assert len(explored_rows) == 2

        # Publishing a successor freezes the older snapshot's recency and focus.
        db.add(
            RepositoryVersion(
                repository_id=repo.id,
                commit_sha=uuid4().hex,
                published_at=legacy["recently_explored"][0]["explored_at"]
                + timedelta(microseconds=1),
            )
        )
        db.flush()
        archived = contextual_activity(
            repo.id,
            version.id,
            "classes",
            ActivityAction(action="explored", path="elsewhere.py", line=2),
            db,
        )
        assert archived["recently_explored"] == legacy["recently_explored"]
