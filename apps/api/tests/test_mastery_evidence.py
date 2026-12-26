from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.schema import CreateSchema, DropSchema

from app.architecture.models import GraphNode
from app.assessments.models import (
    Assessment,
    AssessmentAttempt,
    AssessmentConcept,
    EvaluationResult,
)
from app.core.database import Base, get_engine
from app.core.http import session as db_session
from app.learning.models import Concept, ConceptEvidence, ConceptPrerequisite, LearningEvent
from app.mastery.evidence import (
    CRITERIA_POLICY_NOTE,
    ExerciseAttemptRecord,
    MasterySummaryRecord,
    ReflectionEventRecord,
    _exercise_key,
    concept_progress_for_version,
    evaluate_concept_progress,
)
from app.mastery.models import ConceptMastery
from app.mastery.routes import router as mastery_router
from app.repositories.models import (
    IngestionJob,
    Repository,
    RepositoryVersion,
    SourceFile,
    Workspace,
)


@compiles(JSONB, "sqlite")
def _compile_jsonb_sqlite(_type, _compiler, **_kw):
    return "JSON"


BASE_TIME = datetime(2026, 1, 10, 12, 0, tzinfo=UTC)


def _attempt(
    attempt_id: str,
    exercise_id: str,
    offset_hours: float = 0.0,
    *,
    correct: bool = True,
    hints_used: int = 0,
    category: str = "predict",
    paths: tuple[str, ...] = ("app/service.py",),
) -> ExerciseAttemptRecord:
    return ExerciseAttemptRecord(
        attempt_id=attempt_id,
        exercise_id=exercise_id,
        created_at=BASE_TIME + timedelta(hours=offset_hours),
        correct=correct,
        hints_used=hints_used,
        category=category,
        evidence_paths=paths,
    )


def _event(
    event_id: str,
    kind: str,
    offset_hours: float = 0.0,
    *,
    exercise_id: str | None = None,
    outcome: str | None = None,
    hints_used: int | None = None,
    paths: tuple[str, ...] = (),
) -> ReflectionEventRecord:
    return ReflectionEventRecord(
        event_id=event_id,
        kind=kind,
        created_at=BASE_TIME + timedelta(hours=offset_hours),
        exercise_id=exercise_id,
        outcome=outcome,
        hints_used=hints_used,
        evidence_paths=paths,
    )


def _summary(
    *,
    attempts: int,
    successes: int,
    streak: int,
    last_offset_hours: float,
    due_offset_hours: float,
) -> MasterySummaryRecord:
    return MasterySummaryRecord(
        attempts=attempts,
        successes=successes,
        streak=streak,
        last_practiced_at=BASE_TIME + timedelta(hours=last_offset_hours),
        due_at=BASE_TIME + timedelta(hours=due_offset_hours),
    )


def test_encountered_when_indexed_with_no_activity() -> None:
    report = evaluate_concept_progress(
        concept_id="functions",
        concept_name="Functions",
        indexed_in_version=True,
        now=BASE_TIME,
    )
    assert report.state == "encountered"
    assert report.mastery_supported is False
    assert report.review.status == "not_scheduled"
    assert report.evidence.explored_events == 0
    assert report.evidence.assessment_attempts == 0


def test_explored_when_only_explored_event_exists() -> None:
    report = evaluate_concept_progress(
        concept_id="functions",
        concept_name="Functions",
        indexed_in_version=True,
        learning_events=[_event("e1", "explored", 0)],
        now=BASE_TIME + timedelta(hours=1),
    )
    assert report.state == "explored"
    assert report.mastery_supported is False
    assert report.evidence.explored_events == 1
    assert report.evidence.reflection_attempts == 0


def test_practiced_when_attempted_without_correct_result() -> None:
    report = evaluate_concept_progress(
        concept_id="async",
        concept_name="Async",
        indexed_in_version=True,
        assessment_attempts=[_attempt("a1", "ex1", 0, correct=False, hints_used=0)],
        learning_events=[
            _event("e1", "practiced", 1, exercise_id="r1", outcome="partially_correct")
        ],
        now=BASE_TIME + timedelta(hours=2),
    )
    assert report.state == "practiced"
    assert report.mastery_supported is False
    assert report.evidence.assessment_attempts == 1
    assert report.evidence.assessment_passes == 0
    assert report.evidence.reflection_attempts == 1
    assert report.evidence.reflection_passes == 0


def test_single_independent_pass_is_demonstrated_not_mastered() -> None:
    report = evaluate_concept_progress(
        concept_id="closures",
        concept_name="Closures",
        indexed_in_version=True,
        assessment_attempts=[_attempt("a1", "ex1", 0, correct=True, hints_used=0)],
        mastery_summary=_summary(
            attempts=1, successes=1, streak=1, last_offset_hours=0, due_offset_hours=24
        ),
        now=BASE_TIME + timedelta(hours=2),
    )
    assert report.state == "demonstrated"
    assert report.mastery_supported is False
    assert "requires_distinct_exercises:1/2" in report.unmet_mastery_criteria
    assert "requires_independent_passes:1/2" in report.unmet_mastery_criteria
    assert "requires_spacing_hours:0.0/24.0" in report.unmet_mastery_criteria


def test_regenerated_exercise_with_reordered_options_has_stable_identity() -> None:
    evidence = [{"path": "a.py", "start_line": 1, "end_line": 5}]
    first = Assessment(
        id=uuid4(),
        category="predict",
        prompt="What happens?",
        evidence=evidence,
        choices=[{"label": "yes"}, {"label": "no"}],
    )
    second = Assessment(
        id=uuid4(),
        category="predict",
        prompt="What  happens?",
        evidence=evidence,
        choices=list(reversed(first.choices)),
    )
    assert _exercise_key("guards", first) == _exercise_key("guards", second)
    second.prompt = "Which guard fails?"
    assert _exercise_key("guards", first) != _exercise_key("guards", second)


def test_delayed_recall_excludes_immediate_retries_and_hints() -> None:
    report = evaluate_concept_progress(
        concept_id="guards",
        concept_name="Guards",
        indexed_in_version=True,
        assessment_attempts=[
            _attempt("a1", "ex1", 0, correct=True, hints_used=0),
            _attempt("a2", "ex1", 24, correct=False, hints_used=0),
            _attempt("a3", "ex1", 25, correct=True, hints_used=0),
            _attempt("a4", "ex1", 50, correct=True, hints_used=1),
            _attempt("a5", "ex1", 75, correct=True, hints_used=0),
        ],
    )
    assert report.evidence.delayed_recall_attempts == 1
    assert report.evidence.delayed_recall_passes == 0


def test_repeating_same_exercise_spaced_apart_is_not_mastered() -> None:
    report = evaluate_concept_progress(
        concept_id="closures",
        concept_name="Closures",
        indexed_in_version=True,
        assessment_attempts=[
            _attempt("a1", "ex1", 0, correct=True, hints_used=0),
            _attempt("a2", "ex1", 48, correct=True, hints_used=0),
        ],
        mastery_summary=_summary(
            attempts=2, successes=2, streak=2, last_offset_hours=48, due_offset_hours=120
        ),
        now=BASE_TIME + timedelta(hours=50),
    )
    assert report.state == "demonstrated"
    assert report.mastery_supported is False
    assert report.evidence.distinct_independent_exercises_passed == 1
    assert report.evidence.delayed_recall_attempts == 1
    assert report.evidence.delayed_recall_passes == 1
    assert "requires_distinct_exercises:1/2" in report.unmet_mastery_criteria


def test_assisted_passes_with_hints_do_not_grant_mastery() -> None:
    report = evaluate_concept_progress(
        concept_id="decorators",
        concept_name="Decorators",
        indexed_in_version=True,
        assessment_attempts=[
            _attempt("a1", "ex1", 0, correct=True, hints_used=1),
            _attempt("a2", "ex2", 36, correct=True, hints_used=2),
        ],
        mastery_summary=_summary(
            attempts=2, successes=2, streak=0, last_offset_hours=36, due_offset_hours=60
        ),
        now=BASE_TIME + timedelta(hours=40),
    )
    assert report.state == "demonstrated"
    assert report.mastery_supported is False
    assert report.evidence.assisted_assessment_passes == 2
    assert report.evidence.distinct_independent_exercises_passed == 0
    assert "requires_independent_passes:0/2" in report.unmet_mastery_criteria


def test_back_to_back_distinct_independent_passes_require_spacing() -> None:
    report = evaluate_concept_progress(
        concept_id="generators",
        concept_name="Generators",
        indexed_in_version=True,
        assessment_attempts=[
            _attempt("a1", "ex1", 0, correct=True, hints_used=0, category="predict"),
            _attempt("a2", "ex2", 1.5, correct=True, hints_used=0, category="explain"),
        ],
        mastery_summary=_summary(
            attempts=2, successes=2, streak=2, last_offset_hours=1.5, due_offset_hours=73.5
        ),
        now=BASE_TIME + timedelta(hours=2),
    )
    assert report.state == "demonstrated"
    assert report.mastery_supported is False
    assert report.evidence.independent_spacing_hours == 1.5
    assert "requires_spacing_hours:1.5/24.0" in report.unmet_mastery_criteria


def test_reflection_only_passes_disclose_missing_hint_tracking() -> None:
    report = evaluate_concept_progress(
        concept_id="http-routing",
        concept_name="HTTP Routing",
        indexed_in_version=True,
        learning_events=[
            _event("e1", "practiced", 0, exercise_id="r1", outcome="correct"),
            _event("e2", "practiced", 48, exercise_id="r2", outcome="correct"),
        ],
        now=BASE_TIME + timedelta(hours=50),
    )
    assert report.state == "demonstrated"
    assert report.mastery_supported is False
    assert report.evidence.distinct_reflections_passed == 2
    assert report.evidence.reflection_hints_unknown is True
    assert any("do not record hint usage" in item for item in report.limitations)


def test_mastered_requires_distinct_independent_spaced_and_current() -> None:
    report = evaluate_concept_progress(
        concept_id="functions",
        concept_name="Functions",
        indexed_in_version=True,
        assessment_attempts=[
            _attempt(
                "a1",
                "ex1",
                0,
                correct=True,
                hints_used=0,
                category="predict",
                paths=("app/a.py",),
            ),
            _attempt(
                "a2",
                "ex2",
                30,
                correct=True,
                hints_used=0,
                category="explain",
                paths=("app/b.py",),
            ),
        ],
        mastery_summary=_summary(
            attempts=2, successes=2, streak=2, last_offset_hours=30, due_offset_hours=102
        ),
        now=BASE_TIME + timedelta(hours=36),
    )
    assert report.state == "mastered"
    assert report.mastery_supported is True
    assert report.unmet_mastery_criteria == ()
    assert report.review.status == "scheduled"
    assert report.evidence.distinct_evidence_paths == 2
    assert report.evidence.distinct_categories_passed == ("explain", "predict")
    assert report.evidence.independent_spacing_hours == 30.0
    payload = report.to_dict()
    assert payload["state"] == "mastered"
    assert payload["mastery_supported"] is True


def test_regression_and_overdue_review_cap_state_at_demonstrated() -> None:
    regressed = evaluate_concept_progress(
        concept_id="functions",
        concept_name="Functions",
        indexed_in_version=True,
        assessment_attempts=[
            _attempt("a1", "ex1", 0, correct=True, hints_used=0),
            _attempt("a2", "ex2", 30, correct=True, hints_used=0),
            _attempt("a3", "ex3", 60, correct=False, hints_used=0),
        ],
        mastery_summary=_summary(
            attempts=3, successes=2, streak=0, last_offset_hours=60, due_offset_hours=84
        ),
        now=BASE_TIME + timedelta(hours=62),
    )
    assert regressed.state == "demonstrated"
    assert regressed.mastery_supported is False
    assert "latest_attempt_incorrect" in regressed.unmet_mastery_criteria

    overdue = evaluate_concept_progress(
        concept_id="functions",
        concept_name="Functions",
        indexed_in_version=True,
        assessment_attempts=[
            _attempt("a1", "ex1", 0, correct=True, hints_used=0),
            _attempt("a2", "ex2", 30, correct=True, hints_used=0),
        ],
        mastery_summary=_summary(
            attempts=2, successes=2, streak=2, last_offset_hours=30, due_offset_hours=102
        ),
        now=BASE_TIME + timedelta(hours=110),
    )
    assert overdue.state == "demonstrated"
    assert overdue.mastery_supported is False
    assert overdue.review.status == "due"
    assert overdue.review.overdue_hours == 8.0
    assert "spaced_review_due" in overdue.unmet_mastery_criteria


def test_summary_without_attempt_rows_reports_limitation() -> None:
    report = evaluate_concept_progress(
        concept_id="modules",
        concept_name="Modules",
        indexed_in_version=True,
        mastery_summary=_summary(
            attempts=4, successes=4, streak=4, last_offset_hours=72, due_offset_hours=240
        ),
        now=BASE_TIME + timedelta(hours=80),
    )
    assert report.state == "practiced"
    assert report.mastery_supported is False
    assert any("without matching assessment attempt rows" in item for item in report.limitations)


def test_historical_snapshot_excludes_current_workspace_summary() -> None:
    report = evaluate_concept_progress(
        concept_id="functions",
        concept_name="Functions",
        indexed_in_version=True,
        assessment_attempts=[_attempt("a1", "ex1", 0, correct=True, hints_used=0)],
        mastery_summary=_summary(
            attempts=5, successes=5, streak=5, last_offset_hours=100, due_offset_hours=200
        ),
        is_historical_snapshot=True,
        now=BASE_TIME + timedelta(hours=10),
    )
    assert report.is_historical_snapshot is True
    assert report.state == "demonstrated"
    assert report.evidence.mastery_summary_attempts is None
    assert report.evidence.mastery_summary_streak is None
    assert report.review.source == "none"
    assert any("Historical snapshot excludes" in item for item in report.limitations)


def test_workspace_summary_mismatch_reports_limitation() -> None:
    report = evaluate_concept_progress(
        concept_id="functions",
        concept_name="Functions",
        indexed_in_version=True,
        assessment_attempts=[_attempt("a1", "ex1", 0, correct=True, hints_used=0)],
        mastery_summary=_summary(
            attempts=3, successes=3, streak=3, last_offset_hours=48, due_offset_hours=120
        ),
        is_historical_snapshot=False,
        now=BASE_TIME + timedelta(hours=50),
    )
    assert report.evidence.mastery_summary_attempts == 3
    assert any("workspace-scoped" in item for item in report.limitations)


def test_sqlite_historical_snapshot_blocks_future_attempts_events_and_summary() -> None:
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    tables = [
        Workspace,
        Repository,
        RepositoryVersion,
        IngestionJob,
        SourceFile,
        GraphNode,
        Concept,
        ConceptEvidence,
        ConceptPrerequisite,
        LearningEvent,
        Assessment,
        AssessmentConcept,
        AssessmentAttempt,
        EvaluationResult,
        ConceptMastery,
    ]
    Base.metadata.create_all(engine, tables=[model.__table__ for model in tables])
    factory = sessionmaker(engine, expire_on_commit=False)

    with factory.begin() as session:
        ws = Workspace(slug="local")
        concept = Concept(
            id="functions",
            name="Functions",
            category="Programming",
            description="Callable units.",
        )
        session.add_all([ws, concept])
        session.flush()

        repo = Repository(
            workspace_id=ws.id,
            source_kind="github",
            source_key="github:example/history",
            name="history-repo",
        )
        session.add(repo)
        session.flush()

        v1 = RepositoryVersion(
            repository_id=repo.id,
            commit_sha="1" * 40,
            branch="main",
            published_at=BASE_TIME,
        )
        v2 = RepositoryVersion(
            repository_id=repo.id,
            commit_sha="2" * 40,
            branch="main",
            published_at=BASE_TIME + timedelta(hours=30),
        )
        session.add_all([v1, v2])
        session.flush()

        session.add_all(
            [
                ConceptEvidence(
                    version_id=v1.id,
                    concept_id="functions",
                    path="app/a.py",
                    start_line=1,
                    end_line=5,
                    explanation="Defines fn.",
                    detection_method="ast",
                    confidence="high",
                ),
                ConceptEvidence(
                    version_id=v2.id,
                    concept_id="functions",
                    path="app/a.py",
                    start_line=1,
                    end_line=5,
                    explanation="Defines fn.",
                    detection_method="ast",
                    confidence="high",
                ),
            ]
        )

        # Exercise 1 created on v1, attempted before v2 publication.
        ex1 = Assessment(
            version_id=v1.id,
            category="predict",
            difficulty="easy",
            prompt="Predict v1",
            choices=[{"id": "1", "label": "a"}, {"id": "2", "label": "b"}],
            answer="1",
            explanation="ok",
            hints=[],
            evidence=[{"path": "app/a.py", "start_line": 1, "end_line": 5}],
            rubric="r",
        )
        # Exercise 2 created on v2, attempted after v2 publication.
        ex2 = Assessment(
            version_id=v2.id,
            category="explain",
            difficulty="easy",
            prompt="Explain v2",
            choices=[{"id": "1", "label": "x"}, {"id": "2", "label": "y"}],
            answer="1",
            explanation="ok",
            hints=[],
            evidence=[{"path": "app/b.py", "start_line": 1, "end_line": 5}],
            rubric="r",
        )
        session.add_all([ex1, ex2])
        session.flush()
        session.add_all(
            [
                AssessmentConcept(assessment_id=ex1.id, concept_id="functions"),
                AssessmentConcept(assessment_id=ex2.id, concept_id="functions"),
            ]
        )

        att1_v1 = AssessmentAttempt(
            assessment_id=ex1.id,
            idempotency_key=uuid4(),
            answer="1",
            hints_used=0,
            created_at=BASE_TIME + timedelta(hours=1),
        )
        # Late attempt against v1 exercise AFTER v2 was published — must NOT leak into v1!
        att_late_on_v1 = AssessmentAttempt(
            assessment_id=ex1.id,
            idempotency_key=uuid4(),
            answer="2",
            hints_used=0,
            created_at=BASE_TIME + timedelta(hours=32),
        )
        att2_v2 = AssessmentAttempt(
            assessment_id=ex2.id,
            idempotency_key=uuid4(),
            answer="1",
            hints_used=0,
            created_at=BASE_TIME + timedelta(hours=35),
        )
        session.add_all([att1_v1, att_late_on_v1, att2_v2])
        session.flush()
        session.add_all(
            [
                EvaluationResult(
                    attempt_id=att1_v1.id,
                    correct=True,
                    method="deterministic-choice-v1",
                    feedback="ok",
                ),
                EvaluationResult(
                    attempt_id=att_late_on_v1.id,
                    correct=False,
                    method="deterministic-choice-v1",
                    feedback="wrong",
                ),
                EvaluationResult(
                    attempt_id=att2_v2.id,
                    correct=True,
                    method="deterministic-choice-v1",
                    feedback="ok",
                ),
                # Future reflection event attached to v1 created AFTER v2 was published.
                LearningEvent(
                    version_id=v1.id,
                    concept_id="functions",
                    kind="practiced",
                    details={
                        "exercise": {"id": "r1"},
                        "evaluation": {"data": {"outcome": "correct"}},
                    },
                    created_at=BASE_TIME + timedelta(hours=40),
                ),
                # Current mutable workspace summary state (must NOT leak into v1!).
                ConceptMastery(
                    workspace_id=ws.id,
                    concept_id="functions",
                    last_attempt_id=att2_v2.id,
                    attempts=3,
                    successes=2,
                    streak=2,
                    last_practiced_at=BASE_TIME + timedelta(hours=35),
                    due_at=BASE_TIME + timedelta(hours=107),
                ),
            ]
        )
        session.flush()

        # Check historical snapshot v1: only att1_v1 is visible.
        v1_reports = concept_progress_for_version(session, v1, now=BASE_TIME + timedelta(hours=45))
        assert len(v1_reports) == 1
        r1 = v1_reports[0]
        assert r1.is_historical_snapshot is True
        assert r1.state == "demonstrated"
        assert r1.evidence.assessment_attempts == 1
        assert r1.evidence.assessment_passes == 1
        assert r1.evidence.reflection_attempts == 0
        assert r1.evidence.mastery_summary_attempts is None
        assert r1.review.source == "none"
        assert any("Historical snapshot excludes" in msg for msg in r1.limitations)

        # Check latest snapshot v2: all attempts + summary visible, meets criteria!
        v2_reports = concept_progress_for_version(session, v2, now=BASE_TIME + timedelta(hours=45))
        assert len(v2_reports) == 1
        r2 = v2_reports[0]
        assert r2.is_historical_snapshot is False
        assert r2.state == "mastered"
        assert r2.mastery_supported is True
        assert r2.evidence.assessment_attempts == 3
        assert r2.evidence.distinct_independent_exercises_passed == 2
        assert r2.evidence.reflection_attempts == 1
        assert r2.evidence.mastery_summary_attempts == 3

        other = Repository(
            workspace_id=ws.id,
            source_kind="github",
            source_key="github:example/other",
            name="other",
        )
        session.add(other)
        session.flush()
        other_version = RepositoryVersion(
            repository_id=other.id,
            commit_sha="3" * 40,
            published_at=BASE_TIME + timedelta(hours=40),
        )
        session.add(other_version)
        session.flush()
        isolated = concept_progress_for_version(session, other_version, concept_ids=["functions"])[
            0
        ]
        assert isolated.state == "encountered"
        assert isolated.evidence.assessment_attempts == 0
        assert isolated.evidence.mastery_summary_attempts is None
        assert isolated.review.status == "not_scheduled"

        # Verify FastAPI read-only endpoint wiring & criteria_policy note.
        app = FastAPI()
        app.include_router(mastery_router)

        def _override_db():
            yield session

        app.dependency_overrides[db_session] = _override_db
        client = TestClient(app)

        res_v1 = client.get(f"/api/v1/repositories/{repo.id}/versions/{v1.id}/mastery-evidence")
        assert res_v1.status_code == 200
        body_v1 = res_v1.json()
        assert body_v1["is_historical_snapshot"] is True
        assert body_v1["criteria_policy"]["note"] == CRITERIA_POLICY_NOTE
        assert (
            "not proof or a guarantee of true understanding" in body_v1["criteria_policy"]["note"]
        )
        assert body_v1["items"][0]["evidence"]["assessment_attempts"] == 1

        res_v2 = client.get(
            f"/api/v1/repositories/{repo.id}/versions/{v2.id}/mastery-evidence",
            params={"concept_id": "functions"},
        )
        assert res_v2.status_code == 200
        body_v2 = res_v2.json()
        assert body_v2["is_historical_snapshot"] is False
        assert len(body_v2["items"]) == 1
        assert body_v2["items"][0]["evidence"]["assessment_attempts"] == 3
        assert body_v2["items"][0]["evidence"]["distinct_independent_exercises_passed"] == 2
        # Route uses real wall-clock time; Jan 2026 due_at is overdue today, capping state.
        assert body_v2["items"][0]["state"] == "demonstrated"
        assert "spaced_review_due" in body_v2["items"][0]["unmet_mastery_criteria"]

        res_missing = client.get(
            f"/api/v1/repositories/{repo.id}/versions/{v2.id}/mastery-evidence",
            params={"concept_id": "nonexistent"},
        )
        assert res_missing.status_code == 200
        assert res_missing.json()["items"] == []

        # A -> B -> A -> A. The final no-op cannot move the historical B cutoff.
        v1.snapshot_hash = "a" * 64
        v2.snapshot_hash = "b" * 64
        for hour, snapshot in ((0, v1), (30, v2), (36, v1), (50, v1)):
            session.add(
                IngestionJob(
                    repository_id=repo.id,
                    version_id=snapshot.id,
                    status="succeeded",
                    updated_at=BASE_TIME + timedelta(hours=hour),
                )
            )
        fresh = AssessmentAttempt(
            assessment_id=ex1.id,
            idempotency_key=uuid4(),
            answer="1",
            hints_used=0,
            created_at=BASE_TIME + timedelta(hours=41),
        )
        session.add(fresh)
        session.flush()
        session.add(
            EvaluationResult(
                attempt_id=fresh.id,
                correct=True,
                method="deterministic-choice-v1",
                feedback="ok",
            )
        )
        session.flush()
        active = concept_progress_for_version(session, v1)[0]
        frozen = concept_progress_for_version(session, v2)[0]
        assert not active.is_historical_snapshot
        assert active.evidence.assessment_attempts == 4
        assert active.evidence.mastery_summary_attempts == 4
        assert active.evidence.reflection_attempts == 1
        assert frozen.is_historical_snapshot
        assert frozen.evidence.assessment_attempts == 3
        assert frozen.evidence.reflection_attempts == 0
        assert frozen.review.status == "not_scheduled"


def test_db_integration_reads_assessments_mastery_and_events_read_only() -> None:
    engine = get_engine()
    try:
        schema = f"test_mastery_evidence_{uuid4().hex}"
        isolated = engine.execution_options(schema_translate_map={None: schema})
        with engine.begin() as connection:
            connection.execute(CreateSchema(schema))
    except Exception:
        pytest.skip("PostgreSQL database unavailable for mastery evidence integration test.")

    tables = [
        Workspace,
        Repository,
        RepositoryVersion,
        SourceFile,
        GraphNode,
        Concept,
        ConceptEvidence,
        ConceptPrerequisite,
        LearningEvent,
        Assessment,
        AssessmentConcept,
        AssessmentAttempt,
        EvaluationResult,
        ConceptMastery,
    ]
    factory = sessionmaker(isolated, expire_on_commit=False)
    try:
        Base.metadata.create_all(isolated, tables=[model.__table__ for model in tables])
        with factory.begin() as session:
            ws = Workspace(slug="local")
            c_mastered = Concept(
                id="functions",
                name="Functions",
                category="Programming",
                description="Callable units.",
            )
            c_explored = Concept(
                id="modules",
                name="Modules",
                category="Architecture",
                description="File organization.",
            )
            c_encountered = Concept(
                id="classes",
                name="Classes",
                category="Programming",
                description="Data and behavior.",
            )
            session.add_all([ws, c_mastered, c_explored, c_encountered])
            session.flush()

            repo = Repository(
                workspace_id=ws.id,
                source_kind="github",
                source_key="github:example/evidence",
                name="evidence-repo",
            )
            session.add(repo)
            session.flush()

            version = RepositoryVersion(
                repository_id=repo.id,
                commit_sha="a" * 40,
                branch="main",
                published_at=BASE_TIME,
            )
            session.add(version)
            session.flush()

            session.add_all(
                [
                    ConceptEvidence(
                        version_id=version.id,
                        concept_id="functions",
                        path="app/a.py",
                        start_line=1,
                        end_line=5,
                        explanation="Defines helper.",
                        detection_method="ast",
                        confidence="high",
                    ),
                    ConceptEvidence(
                        version_id=version.id,
                        concept_id="modules",
                        path="app/b.py",
                        start_line=1,
                        end_line=3,
                        explanation="Imports helper.",
                        detection_method="ast",
                        confidence="high",
                    ),
                    ConceptEvidence(
                        version_id=version.id,
                        concept_id="classes",
                        path="app/c.py",
                        start_line=1,
                        end_line=10,
                        explanation="Defines class.",
                        detection_method="ast",
                        confidence="high",
                    ),
                    LearningEvent(
                        version_id=version.id,
                        concept_id="modules",
                        kind="explored",
                        details={},
                        created_at=BASE_TIME,
                    ),
                ]
            )

            ex1 = Assessment(
                version_id=version.id,
                category="predict",
                difficulty="easy",
                prompt="Predict result 1",
                choices=[{"id": "1", "label": "a"}, {"id": "2", "label": "b"}],
                answer="1",
                explanation="Because a.",
                hints=[],
                evidence=[{"path": "app/a.py", "start_line": 1, "end_line": 5}],
                rubric="r",
            )
            ex2 = Assessment(
                version_id=version.id,
                category="explain",
                difficulty="easy",
                prompt="Explain result 2",
                choices=[{"id": "1", "label": "x"}, {"id": "2", "label": "y"}],
                answer="1",
                explanation="Because x.",
                hints=[],
                evidence=[{"path": "app/a2.py", "start_line": 1, "end_line": 5}],
                rubric="r",
            )
            session.add_all([ex1, ex2])
            session.flush()
            session.add_all(
                [
                    AssessmentConcept(assessment_id=ex1.id, concept_id="functions"),
                    AssessmentConcept(assessment_id=ex2.id, concept_id="functions"),
                ]
            )
            att1 = AssessmentAttempt(
                assessment_id=ex1.id,
                idempotency_key=uuid4(),
                answer="1",
                hints_used=0,
                created_at=BASE_TIME,
            )
            att2 = AssessmentAttempt(
                assessment_id=ex2.id,
                idempotency_key=uuid4(),
                answer="1",
                hints_used=0,
                created_at=BASE_TIME + timedelta(hours=26),
            )
            session.add_all([att1, att2])
            session.flush()
            session.add_all(
                [
                    EvaluationResult(
                        attempt_id=att1.id,
                        correct=True,
                        method="deterministic-choice-v1",
                        feedback="ok",
                    ),
                    EvaluationResult(
                        attempt_id=att2.id,
                        correct=True,
                        method="deterministic-choice-v1",
                        feedback="ok",
                    ),
                    ConceptMastery(
                        workspace_id=ws.id,
                        concept_id="functions",
                        last_attempt_id=att2.id,
                        attempts=2,
                        successes=2,
                        streak=2,
                        last_practiced_at=BASE_TIME + timedelta(hours=26),
                        due_at=BASE_TIME + timedelta(hours=98),
                    ),
                ]
            )
            session.flush()

            reports = {
                item.concept_id: item
                for item in concept_progress_for_version(
                    session, version, now=BASE_TIME + timedelta(hours=30)
                )
            }
            assert reports["functions"].state == "mastered"
            assert reports["functions"].mastery_supported is True
            assert reports["functions"].evidence.distinct_evidence_paths == 2
            assert reports["modules"].state == "explored"
            assert reports["classes"].state == "encountered"
    finally:
        with engine.begin() as connection:
            connection.execute(DropSchema(schema, cascade=True))
