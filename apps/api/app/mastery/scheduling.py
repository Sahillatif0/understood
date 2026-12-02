from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.mastery.models import ConceptMastery

INTERVALS_DAYS = (1, 3, 7, 14, 30)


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
