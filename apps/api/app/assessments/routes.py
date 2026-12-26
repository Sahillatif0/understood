from collections.abc import Iterator
from datetime import UTC, datetime
from random import Random
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, aliased

from app.architecture.models import GraphEdge, GraphNode
from app.assessments.generation import (
    CONCEPT_CATEGORIES,
    EXPLAIN_AND_DEFEND,
    SUPPORTED_SOURCE_LANGUAGES,
    Category,
    Comparison,
    Difficulty,
    difficulty_distance,
    graph_comprehension_drafts,
    is_manifest_source,
    source_drafts,
    supported_categories,
)
from app.assessments.models import (
    Assessment,
    AssessmentAttempt,
    AssessmentConcept,
    EvaluationResult,
)
from app.core.database import get_session_factory
from app.ingestion.jobs import LOCAL_WORKSPACE
from app.learning.models import Concept, ConceptEvidence, ConceptPrerequisite
from app.mastery.evidence import MasterySummaryRecord, project_schedules
from app.mastery.models import ConceptMastery
from app.mastery.scheduling import record_practice
from app.parsing.javascript import GRAMMARS
from app.repositories.models import Repository, RepositoryVersion, SourceFile, Workspace

router = APIRouter(prefix="/api/v1", tags=["Practice"])


class AssessmentRequest(BaseModel):
    version_id: UUID
    category: Category
    difficulty: Difficulty = "easy"
    concept_id: str | None = Field(default=None, max_length=100)
    path: str | None = Field(default=None, max_length=1024)
    start_line: int | None = Field(default=None, ge=1)
    end_line: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def check_span(self) -> "AssessmentRequest":
        if self.start_line is not None or self.end_line is not None:
            if (
                not self.path
                or self.start_line is None
                or self.end_line is None
                or self.start_line > self.end_line
            ):
                raise ValueError("A source span requires a path and ordered start and end lines.")
        return self

    def overlaps(self, path: str, start: int, end: int) -> bool:
        if self.start_line is None or self.end_line is None:
            return True
        return path == self.path and start <= self.end_line and end >= self.start_line


class Evidence(BaseModel):
    path: str
    start_line: int
    end_line: int


class Choice(BaseModel):
    id: str
    label: str


class PublicAssessment(BaseModel):
    id: UUID
    version_id: UUID
    category: str
    difficulty: str
    prompt: str
    choices: list[Choice]
    hint_count: int
    evidence: list[Evidence]
    concept_ids: list[str]
    comparison: Comparison | None = None


class Hint(BaseModel):
    hint: str
    index: int
    remaining: int


class AttemptRequest(BaseModel):
    answer: str = Field(min_length=1, max_length=8)
    idempotency_key: UUID


class RubricResult(BaseModel):
    criterion: str
    met: bool


class Evaluation(BaseModel):
    attempt_id: UUID
    assessment_id: UUID
    correct: bool
    score: int
    feedback: str
    expected_answer: str
    method: str
    evidence: list[Evidence]
    rubric: list[RubricResult]
    hints_used: int
    related_concept_ids: list[str]


class Review(BaseModel):
    concept_id: str
    concept_name: str
    attempts: int
    successes: int
    due_at: datetime
    last_practiced_at: datetime
    due: bool


class Reviews(BaseModel):
    items: list[Review]


class ProgressItem(BaseModel):
    assessment_id: UUID
    attempt_id: UUID
    version_id: UUID
    category: str
    difficulty: str
    prompt: str
    correct: bool
    method: str
    hints_used: int
    created_at: datetime


class Progress(BaseModel):
    items: list[ProgressItem]


def _session() -> Iterator[Session]:
    with get_session_factory()() as session:
        yield session


DBSession = Annotated[Session, Depends(_session)]


def _version_query():
    return (
        select(RepositoryVersion, Workspace.id)
        .join(Repository, Repository.id == RepositoryVersion.repository_id)
        .join(Workspace, Workspace.id == Repository.workspace_id)
        .where(Workspace.slug == LOCAL_WORKSPACE, RepositoryVersion.published_at.is_not(None))
    )


def _assessment_query():
    return (
        select(Assessment, Workspace.id)
        .join(RepositoryVersion, RepositoryVersion.id == Assessment.version_id)
        .join(Repository, Repository.id == RepositoryVersion.repository_id)
        .join(Workspace, Workspace.id == Repository.workspace_id)
        .where(Workspace.slug == LOCAL_WORKSPACE, RepositoryVersion.published_at.is_not(None))
    )


def _locked_assessment(session: Session, assessment_id: UUID):
    result = session.execute(
        _assessment_query().where(Assessment.id == assessment_id).with_for_update(of=Assessment)
    ).one_or_none()
    if result is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Assessment not found.")
    return result


def _practice_priority(state: MasterySummaryRecord | None, now: datetime) -> tuple[int, float]:
    if state is None:
        return 1, 0
    accuracy = state.successes / max(1, state.attempts)
    return (0 if state.due_at <= now else 2), accuracy


def _unsupported_assessment_detail(session: Session, body: AssessmentRequest) -> str:
    if body.path is not None:
        source_file = session.scalar(
            select(SourceFile).where(
                SourceFile.version_id == body.version_id,
                SourceFile.path == body.path,
            )
        )
        if source_file is None:
            return f"Path '{body.path}' was not found in this repository version."
        if source_file.language not in SUPPORTED_SOURCE_LANGUAGES and not is_manifest_source(
            source_file.path, source_file.language
        ):
            return (
                f"Language '{source_file.language}' in '{body.path}' is not supported for "
                "assessment generation. Supported languages: Python, JavaScript, TypeScript, "
                "and package manifests."
            )

    if body.concept_id is not None:
        if (
            body.concept_id not in CONCEPT_CATEGORIES
            and session.get(Concept, body.concept_id) is None
        ):
            return f"Concept '{body.concept_id}' is not a supported assessment concept."
        supported = supported_categories(body.concept_id)
        if body.category not in supported:
            if supported:
                supported_list = ", ".join(sorted(supported))
                return (
                    f"Category '{body.category}' is not supported for concept "
                    f"'{body.concept_id}'. Supported categories: {supported_list}."
                )
            return f"Concept '{body.concept_id}' is not supported for assessment generation."
        evidence_query = select(ConceptEvidence.id).where(
            ConceptEvidence.version_id == body.version_id,
            ConceptEvidence.concept_id == body.concept_id,
        )
        if body.path is not None:
            evidence_query = evidence_query.where(ConceptEvidence.path == body.path)
        if session.scalar(evidence_query.limit(1)) is None:
            if body.path is not None:
                return f"Concept '{body.concept_id}' has no indexed evidence in '{body.path}'."
            return (
                f"Concept '{body.concept_id}' has no indexed evidence in this repository version."
            )

    if body.category in {"predict", "debug"}:
        scope = f"in '{body.path}'" if body.path is not None else "in this repository version"
        return (
            f"No matching '{body.category}' exercise is available {scope} yet. "
            "Try 'explain' or 'defend' for this concept."
        )

    return (
        f"No grounded '{body.category}' exercise pattern matched this selection. "
        "Try another concept, path, or category."
    )


@router.post("/assessments", status_code=status.HTTP_201_CREATED)
def create_assessment(body: AssessmentRequest, session: DBSession) -> PublicAssessment:
    with session.begin():
        version = session.execute(
            _version_query().where(RepositoryVersion.id == body.version_id)
        ).one_or_none()
        if version is None:
            raise HTTPException(
                status.HTTP_404_NOT_FOUND, "Published repository version not found."
            )
        if body.concept_id is not None and body.concept_id in CONCEPT_CATEGORIES:
            supported = supported_categories(body.concept_id)
            if body.category not in supported:
                supported_list = ", ".join(sorted(supported))
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_CONTENT,
                    f"Category '{body.category}' is not supported for concept "
                    f"'{body.concept_id}'. Supported categories: {supported_list}.",
                )

        manifest_filter = (
            (SourceFile.path == "package.json")
            | SourceFile.path.endswith("/package.json")
            | (SourceFile.path == "pyproject.toml")
            | SourceFile.path.endswith("/pyproject.toml")
        )
        source_query = select(SourceFile).where(
            SourceFile.version_id == body.version_id,
            or_(
                SourceFile.language.in_(("python", *GRAMMARS)),
                manifest_filter,
            ),
        )
        if body.path is not None:
            source_query = source_query.where(SourceFile.path == body.path)
        if body.concept_id is not None:
            source_query = source_query.where(
                SourceFile.path.in_(
                    select(ConceptEvidence.path).where(
                        ConceptEvidence.version_id == body.version_id,
                        ConceptEvidence.concept_id == body.concept_id,
                    )
                )
            )

        assessment_id = uuid4()
        random = Random(assessment_id.int)
        sources = session.scalars(source_query.order_by(SourceFile.path).limit(60)).all()
        generated = [
            (source.path, draft)
            for source in sources
            for draft in source_drafts(
                source,
                body.category,
                body.difficulty,
                concept_id=body.concept_id,
                span=(body.start_line, body.end_line)
                if body.start_line and body.end_line
                else None,
            )
            if (body.concept_id is None or draft.concept_id == body.concept_id)
            and body.overlaps(source.path, draft.start_line, draft.end_line)
        ]
        if (
            not generated
            and body.concept_id in {None, "modules"}
            and body.category in EXPLAIN_AND_DEFEND
        ):
            # Include every direct dependency before selecting distractors.
            source_node, target_node = aliased(GraphNode), aliased(GraphNode)
            edges = (
                select(
                    source_node.path,
                    target_node.path,
                    GraphEdge.kind,
                    func.min(GraphEdge.start_line),
                )
                .select_from(GraphEdge)
                .join(
                    source_node,
                    (GraphEdge.source == source_node.id)
                    & (source_node.version_id == GraphEdge.version_id),
                )
                .join(
                    target_node,
                    (GraphEdge.target == target_node.id)
                    & (target_node.version_id == GraphEdge.version_id),
                )
                .where(
                    GraphEdge.version_id == body.version_id,
                    GraphEdge.kind.in_(("imports", "reexports", "calls")),
                    GraphEdge.provenance != "unresolved",
                    source_node.path != target_node.path,
                )
                .group_by(source_node.path, target_node.path, GraphEdge.kind)
                .order_by(source_node.path, target_node.path, GraphEdge.kind)
            )
            if body.path is not None:
                edges = edges.where(source_node.path == body.path)
            resolved_pairs = [tuple(row) for row in session.execute(edges)]
            all_paths = list(
                session.scalars(
                    select(GraphNode.path)
                    .where(GraphNode.version_id == body.version_id, GraphNode.path.is_not(None))
                    .distinct()
                )
            )
            generated = graph_comprehension_drafts(
                resolved_pairs, all_paths, body.category, body.difficulty
            )
            generated = [
                (path, draft)
                for path, draft in generated
                if body.overlaps(path, draft.start_line, draft.end_line)
            ]
        if not generated and body.start_line is not None:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                f"No supported {body.category} exercise overlaps these source lines.",
            )
        if not generated:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                _unsupported_assessment_detail(session, body),
            )
        concepts = {draft.concept_id for _, draft in generated}
        mastery = project_schedules(session, version[0], concepts)
        now = datetime.now(UTC)
        ranked = [
            (
                (
                    difficulty_distance(draft.difficulty, body.difficulty),
                    _practice_priority(mastery.get(draft.concept_id), now),
                ),
                path,
                draft,
            )
            for path, draft in generated
        ]
        best = min(entry[0] for entry in ranked)
        path, draft = random.choice([(path, draft) for rank, path, draft in ranked if rank == best])
        choices, answer = draft.numbered_choices(random)
        evidence = [dict(path=path, start_line=draft.start_line, end_line=draft.end_line)]
        assessment = Assessment(
            id=assessment_id,
            version_id=body.version_id,
            category=body.category,
            difficulty=draft.difficulty,
            prompt=draft.prompt,
            choices=choices,
            answer=answer,
            explanation=draft.explanation,
            hints=list(draft.hints),
            evidence=evidence,
            rubric="Select the answer supported by the referenced source and language behavior.",
        )
        session.add(assessment)
        session.flush()
        concept = session.get(Concept, draft.concept_id)
        concept_ids = [draft.concept_id] if concept else []
        if concept is not None:
            session.add(AssessmentConcept(assessment_id=assessment_id, concept_id=concept.id))
        return PublicAssessment(
            id=assessment.id,
            version_id=assessment.version_id,
            category=assessment.category,
            difficulty=assessment.difficulty,
            prompt=assessment.prompt,
            choices=[Choice.model_validate(choice) for choice in choices],
            hint_count=len(assessment.hints),
            comparison=draft.comparison,
            evidence=[Evidence.model_validate(span) for span in evidence],
            concept_ids=concept_ids,
        )


@router.post("/assessments/{assessment_id}/hints")
def show_hint(assessment_id: UUID, session: DBSession) -> Hint:
    with session.begin():
        assessment, _ = _locked_assessment(session, assessment_id)
        if assessment.hints_used >= len(assessment.hints):
            raise HTTPException(status.HTTP_409_CONFLICT, "All hints have already been shown.")
        hint = assessment.hints[assessment.hints_used]
        assessment.hints_used += 1
        return Hint(
            hint=hint,
            index=assessment.hints_used,
            remaining=len(assessment.hints) - assessment.hints_used,
        )


def _evaluation(
    session: Session,
    attempt: AssessmentAttempt,
    outcome: EvaluationResult,
    assessment: Assessment,
) -> Evaluation:
    expected = next(
        option["label"] for option in assessment.choices if option["id"] == assessment.answer
    )
    related = session.scalars(
        select(ConceptPrerequisite.prerequisite_id)
        .join(
            AssessmentConcept,
            ConceptPrerequisite.concept_id == AssessmentConcept.concept_id,
        )
        .where(AssessmentConcept.assessment_id == assessment.id)
        .distinct()
        .order_by(ConceptPrerequisite.prerequisite_id)
    ).all()
    return Evaluation(
        attempt_id=attempt.id,
        assessment_id=attempt.assessment_id,
        correct=outcome.correct,
        score=int(outcome.correct),
        feedback=outcome.feedback,
        expected_answer=expected,
        method=outcome.method,
        evidence=[Evidence.model_validate(evidence) for evidence in assessment.evidence],
        rubric=[RubricResult(criterion=assessment.rubric, met=outcome.correct)],
        hints_used=attempt.hints_used,
        related_concept_ids=list(related),
    )


@router.post("/assessments/{assessment_id}/attempts")
def submit_attempt(assessment_id: UUID, body: AttemptRequest, session: DBSession) -> Evaluation:
    with session.begin():
        session.execute(
            select(Workspace.id).where(Workspace.slug == LOCAL_WORKSPACE).with_for_update()
        )
        assessment, workspace_id = _locked_assessment(session, assessment_id)
        attempt = session.scalar(
            select(AssessmentAttempt).where(
                AssessmentAttempt.assessment_id == assessment_id,
                AssessmentAttempt.idempotency_key == body.idempotency_key,
            )
        )
        if attempt is not None:
            if attempt.answer != body.answer:
                raise HTTPException(status.HTTP_409_CONFLICT, "This attempt key was already used.")
            outcome = session.scalars(
                select(EvaluationResult).where(EvaluationResult.attempt_id == attempt.id)
            ).one()
            return _evaluation(session, attempt, outcome, assessment)
        if body.answer not in {option["id"] for option in assessment.choices}:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Choose one of the options.")

        attempt = AssessmentAttempt(
            assessment_id=assessment.id,
            idempotency_key=body.idempotency_key,
            answer=body.answer,
            hints_used=assessment.hints_used,
        )
        session.add(attempt)
        session.flush()
        outcome = EvaluationResult(
            attempt_id=attempt.id,
            correct=body.answer == assessment.answer,
            method="deterministic-choice-v1",
            feedback=assessment.explanation,
        )
        session.add(outcome)
        concepts = session.scalars(
            select(AssessmentConcept.concept_id).where(
                AssessmentConcept.assessment_id == assessment.id
            )
        ).all()
        record_practice(
            session,
            workspace_id,
            list(concepts),
            attempt_id=attempt.id,
            practiced_at=attempt.created_at,
            correct=outcome.correct,
            hints_used=attempt.hints_used,
        )
        return _evaluation(session, attempt, outcome, assessment)


def _attempt_query():
    return (
        select(AssessmentAttempt, EvaluationResult, Assessment)
        .join(EvaluationResult, EvaluationResult.attempt_id == AssessmentAttempt.id)
        .join(Assessment, Assessment.id == AssessmentAttempt.assessment_id)
        .join(RepositoryVersion, RepositoryVersion.id == Assessment.version_id)
        .join(Repository, Repository.id == RepositoryVersion.repository_id)
        .join(Workspace, Workspace.id == Repository.workspace_id)
        .where(Workspace.slug == LOCAL_WORKSPACE, RepositoryVersion.published_at.is_not(None))
    )


@router.get("/attempts/{attempt_id}/evaluation")
def fetch_evaluation(attempt_id: UUID, session: DBSession) -> Evaluation:
    row = session.execute(_attempt_query().where(AssessmentAttempt.id == attempt_id)).one_or_none()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Evaluation not found.")
    return _evaluation(session, *row)


@router.get("/reviews")
def reviews(session: DBSession, limit: Annotated[int, Query(ge=1, le=100)] = 20) -> Reviews:
    now = datetime.now(UTC)
    rows = session.execute(
        select(ConceptMastery, Concept.name)
        .join(Concept, Concept.id == ConceptMastery.concept_id)
        .join(Workspace, Workspace.id == ConceptMastery.workspace_id)
        .where(Workspace.slug == LOCAL_WORKSPACE)
        .order_by(ConceptMastery.due_at, ConceptMastery.concept_id)
        .limit(limit)
    )
    return Reviews(
        items=[
            Review(
                concept_id=state.concept_id,
                concept_name=name,
                attempts=state.attempts,
                successes=state.successes,
                due_at=state.due_at,
                last_practiced_at=state.last_practiced_at,
                due=state.due_at <= now,
            )
            for state, name in rows
        ]
    )


@router.get("/progress")
def progress(session: DBSession, limit: Annotated[int, Query(ge=1, le=100)] = 20) -> Progress:
    rows = session.execute(
        _attempt_query()
        .order_by(AssessmentAttempt.created_at.desc(), AssessmentAttempt.id.desc())
        .limit(limit)
    )
    return Progress(
        items=[
            ProgressItem(
                assessment_id=assessment.id,
                attempt_id=attempt.id,
                version_id=assessment.version_id,
                category=assessment.category,
                difficulty=assessment.difficulty,
                prompt=assessment.prompt,
                correct=outcome.correct,
                method=outcome.method,
                hints_used=attempt.hints_used,
                created_at=attempt.created_at,
            )
            for attempt, outcome, assessment in rows
        ]
    )
