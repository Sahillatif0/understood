from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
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
from app.learning.models import Concept, ConceptEvidence, ConceptPrerequisite, LearningEvent
from app.mastery.evidence import (
    ExerciseAttemptRecord,
    MasterySummaryRecord,
    ReflectionEventRecord,
    concept_progress_for_version,
    evaluate_concept_progress,
)
from app.mastery.models import ConceptMastery
from app.repositories.models import Repository, RepositoryVersion, SourceFile, Workspace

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
