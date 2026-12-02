from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.assessments.models import (
    Assessment,
    AssessmentAttempt,
    AssessmentConcept,
    EvaluationResult,
)
from app.mastery.models import ConceptMastery
from app.repositories.models import Repository, RepositoryVersion, Workspace

INTERVALS_DAYS = (1, 3, 7, 14, 30)


def lock_practice(session: Session, workspace_id: UUID) -> None:
    session.execute(select(Workspace.id).where(Workspace.id == workspace_id).with_for_update())


def remove_repository_history(session: Session, repository: Repository) -> None:
    workspace_id = repository.workspace_id
    lock_practice(session, workspace_id)
    history = (
        select(AssessmentConcept.concept_id, AssessmentAttempt, EvaluationResult.correct)
        .select_from(AssessmentConcept)
        .join(Assessment, Assessment.id == AssessmentConcept.assessment_id)
        .join(AssessmentAttempt, AssessmentAttempt.assessment_id == Assessment.id)
        .join(EvaluationResult, EvaluationResult.attempt_id == AssessmentAttempt.id)
        .join(RepositoryVersion, RepositoryVersion.id == Assessment.version_id)
        .join(Repository, Repository.id == RepositoryVersion.repository_id)
        .where(Repository.workspace_id == workspace_id)
    )
    affected = set(session.scalars(history.where(Repository.id == repository.id)).all())
    session.delete(repository)
    session.flush()
    if not affected:
        return
    session.execute(
        delete(ConceptMastery).where(
            ConceptMastery.workspace_id == workspace_id, ConceptMastery.concept_id.in_(affected)
        )
    )
    survivors = session.execute(
        history.where(AssessmentConcept.concept_id.in_(affected)).order_by(
            AssessmentAttempt.created_at, AssessmentAttempt.id
        )
    ).all()
    for concept_id, attempt, correct in survivors:
        record_practice(
            session,
            workspace_id,
            [concept_id],
            attempt_id=attempt.id,
            practiced_at=attempt.created_at,
            correct=correct,
            hints_used=attempt.hints_used,
        )


def review_interval(correct: bool, hints_used: int, streak: int) -> tuple[int, timedelta]:
    if not correct:
        return 0, timedelta(days=1)
    if hints_used:
        return streak, timedelta(days=1)
    streak += 1
    index = min(streak - 1, len(INTERVALS_DAYS) - 1)
    return streak, timedelta(days=INTERVALS_DAYS[index])


def record_practice(
    session: Session,
    workspace_id: UUID,
    concept_ids: list[str],
    *,
    attempt_id: UUID,
    practiced_at: datetime,
    correct: bool,
    hints_used: int,
) -> None:
    for concept_id in sorted(concept_ids):
        session.execute(
            insert(ConceptMastery)
            .values(
                workspace_id=workspace_id,
                concept_id=concept_id,
                last_attempt_id=attempt_id,
                last_practiced_at=practiced_at,
                due_at=practiced_at,
            )
            .on_conflict_do_nothing()
        )
        state = session.scalars(
            select(ConceptMastery)
            .where(
                ConceptMastery.workspace_id == workspace_id,
                ConceptMastery.concept_id == concept_id,
            )
            .with_for_update()
        ).one()
        state.streak, interval = review_interval(correct, hints_used, state.streak)
        state.attempts += 1
        state.successes += int(correct)
        state.last_attempt_id = attempt_id
        state.last_practiced_at = practiced_at
        state.due_at = practiced_at + interval
