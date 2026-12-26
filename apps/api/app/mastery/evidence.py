"""Mastery-criteria and spaced-review evidence evaluation.

This module computes read-only learning progress states by combining existing
``ConceptMastery`` summaries, immutable ``AssessmentAttempt`` +
``EvaluationResult`` history, and version-scoped ``LearningEvent`` records.

Design constraints:
- Never mutates existing ``ConceptMastery`` scores, review schedules, or schemas.
- Treats thresholds strictly as *product criteria* for repeated, unassisted,
  and spaced exercise evidence — not as proof or a guarantee of true understanding.
- Protects historical repository snapshots from leaking future assessment
  attempts, future learning events, or current workspace-wide summary rows.
- Clearly distinguishes:
  - ``encountered``: indexed in the repository version with no learner activity.
  - ``explored``: opened/explored lesson without practice attempts.
  - ``practiced``: attempted exercise(s), not yet verified correct.
  - ``demonstrated``: at least one verified correct attempt, but product mastery
    criteria are not all satisfied.
  - ``mastered``: meets all configured product criteria based on persisted
    evidence (not a guarantee of true conceptual mastery).
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.assessments.models import (
    Assessment,
    AssessmentAttempt,
    AssessmentConcept,
    EvaluationResult,
)
from app.learning.models import Concept, ConceptEvidence, LearningEvent
from app.mastery.scheduling import review_interval
from app.repositories.models import IngestionJob, RepositoryVersion

ProgressState = Literal["encountered", "explored", "practiced", "demonstrated", "mastered"]
ReviewStatus = Literal["not_scheduled", "scheduled", "due"]

CRITERIA_POLICY_NOTE = (
    "These thresholds are product criteria for repeated, unassisted, spaced practice "
    "— not proof or a guarantee of true understanding."
)


@dataclass(frozen=True, slots=True)
class ProgressPolicy:
    """Product criteria required before a concept reaches the ``mastered`` state."""

    min_distinct_exercises: int = 2
    min_independent_passes: int = 2
    min_spacing_hours: float = 24.0
    require_latest_correct: bool = True
    require_not_overdue: bool = True


DEFAULT_POLICY = ProgressPolicy()


def policy_payload(policy: ProgressPolicy = DEFAULT_POLICY) -> dict[str, Any]:
    """Serialize policy thresholds together with an honest product-criteria note."""
    return asdict(policy) | {"note": CRITERIA_POLICY_NOTE}


@dataclass(frozen=True, slots=True)
class ExerciseAttemptRecord:
    """Normalized record of a single graded assessment attempt."""

    attempt_id: str
    exercise_id: str
    created_at: datetime
    correct: bool
    hints_used: int
    method: str = "deterministic-choice-v1"
    category: str | None = None
    evidence_paths: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ReflectionEventRecord:
    """Normalized record of a single ``LearningEvent`` row."""

    event_id: str
    kind: str
    created_at: datetime
    exercise_id: str | None = None
    outcome: str | None = None
    hints_used: int | None = None  # LearningEvent currently does not record hints_used.
    evidence_paths: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class MasterySummaryRecord:
    """Review state reconstructed from the selected practice history."""

    attempts: int
    successes: int
    streak: int
    last_practiced_at: datetime
    due_at: datetime


@dataclass(frozen=True, slots=True)
class EvidenceBreakdown:
    """Transparent counts and timestamps backing a concept's progress state."""

    explored_events: int
    assessment_attempts: int
    assessment_passes: int
    distinct_assessments_attempted: int
    distinct_assessments_passed: int
    independent_assessment_attempts: int
    independent_assessment_passes: int
    delayed_recall_attempts: int
    delayed_recall_passes: int
    distinct_independent_exercises_passed: int
    assisted_assessment_passes: int
    distinct_evidence_paths: int
    distinct_categories_passed: tuple[str, ...]
    reflection_attempts: int
    reflection_passes: int
    distinct_reflections_passed: int
    reflection_hints_unknown: bool
    earliest_independent_pass_at: str | None
    latest_independent_pass_at: str | None
    independent_spacing_hours: float | None
    latest_attempt_at: str | None
    latest_attempt_correct: bool | None
    latest_attempt_independent: bool | None
    mastery_summary_attempts: int | None
    mastery_summary_successes: int | None
    mastery_summary_streak: int | None


@dataclass(frozen=True, slots=True)
class SpacedReviewStatus:
    """Spaced-review scheduling state derived without altering stored intervals."""

    status: ReviewStatus
    due_at: str | None
    last_practiced_at: str | None
    overdue_hours: float | None
    source: Literal["concept_mastery", "none"]


@dataclass(frozen=True, slots=True)
class ConceptProgressReport:
    """Progress report for one concept evaluated against product mastery criteria."""

    concept_id: str
    concept_name: str
    state: ProgressState
    mastery_supported: bool
    evidence: EvidenceBreakdown
    review: SpacedReviewStatus
    is_historical_snapshot: bool = False
    unmet_mastery_criteria: tuple[str, ...] = field(default_factory=tuple)
    limitations: tuple[str, ...] = field(default_factory=tuple)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    return _as_utc(value).isoformat()


def _exercise_key(concept_id: str, assessment: Assessment) -> str:
    """Regeneration and option shuffling do not create a new problem."""
    spans = [
        (span.get("path"), span.get("start_line"), span.get("end_line"))
        for span in assessment.evidence
        if isinstance(span, dict)
    ]
    return json.dumps([concept_id, assessment.category, " ".join(assessment.prompt.split()), spans])


def _delayed_recall(attempts: list[ExerciseAttemptRecord], hours: float) -> tuple[int, int]:
    """Count unassisted retests after a prior unassisted pass and a practice gap."""
    previous: dict[str, ExerciseAttemptRecord] = {}
    total = passed = 0
    for attempt in attempts:
        prior = previous.get(attempt.exercise_id)
        previous[attempt.exercise_id] = attempt
        if prior is None or not prior.correct or prior.hints_used or attempt.hints_used:
            continue
        elapsed = _as_utc(attempt.created_at) - _as_utc(prior.created_at)
        if elapsed.total_seconds() >= hours * 3600:
            total += 1
            passed += int(attempt.correct)
    return total, passed


def _best_independent_by_exercise(
    attempts: list[ExerciseAttemptRecord],
) -> dict[str, ExerciseAttemptRecord]:
    """Keep the earliest passing unassisted attempt per distinct exercise."""
    chosen: dict[str, ExerciseAttemptRecord] = {}
    for attempt in sorted(attempts, key=lambda item: (_as_utc(item.created_at), item.attempt_id)):
        if attempt.correct and attempt.hints_used == 0 and attempt.exercise_id not in chosen:
            chosen[attempt.exercise_id] = attempt
    return chosen


def evaluate_concept_progress(
    *,
    concept_id: str,
    concept_name: str,
    indexed_in_version: bool,
    assessment_attempts: list[ExerciseAttemptRecord] | tuple[ExerciseAttemptRecord, ...] = (),
    learning_events: list[ReflectionEventRecord] | tuple[ReflectionEventRecord, ...] = (),
    mastery_summary: MasterySummaryRecord | None = None,
    is_historical_snapshot: bool = False,
    now: datetime | None = None,
    policy: ProgressPolicy = DEFAULT_POLICY,
) -> ConceptProgressReport:
    """Compute a ``ConceptProgressReport`` from persisted evidence.

    This function is pure and deterministic. It never inflates single-attempt
    or assisted success into ``mastered`` and records explicit unmet criteria
    and schema/snapshot limitations whenever criteria are not satisfied.
    """
    current_time = _as_utc(now or datetime.now(UTC))
    sorted_assessments = sorted(
        assessment_attempts, key=lambda item: (_as_utc(item.created_at), item.attempt_id)
    )
    sorted_events = sorted(
        learning_events, key=lambda item: (_as_utc(item.created_at), item.event_id)
    )

    explored_events = sum(1 for event in sorted_events if event.kind == "explored")
    reflection_events = [event for event in sorted_events if event.kind == "practiced"]
    reflection_passes = [event for event in reflection_events if event.outcome == "correct"]
    distinct_reflections_passed = {
        event.exercise_id for event in reflection_passes if event.exercise_id
    }
    reflection_hints_unknown = any(event.hints_used is None for event in reflection_passes)

    assessment_passes = [item for item in sorted_assessments if item.correct]
    distinct_assessments_attempted = {item.exercise_id for item in sorted_assessments}
    distinct_assessments_passed = {item.exercise_id for item in assessment_passes}
    independent_attempts = [item for item in sorted_assessments if item.hints_used == 0]
    independent_passes = [item for item in assessment_passes if item.hints_used == 0]
    assisted_passes = [item for item in assessment_passes if item.hints_used > 0]
    independent_by_exercise = _best_independent_by_exercise(sorted_assessments)
    recall_attempts, recall_passes = _delayed_recall(sorted_assessments, policy.min_spacing_hours)

    distinct_indep_times = sorted(
        _as_utc(item.created_at) for item in independent_by_exercise.values()
    )
    if distinct_indep_times:
        earliest_indep = distinct_indep_times[0]
        latest_indep = distinct_indep_times[-1]
        spacing_hours: float | None = (
            round((latest_indep - earliest_indep).total_seconds() / 3600.0, 2)
            if len(distinct_indep_times) >= 2
            else 0.0
        )
    else:
        earliest_indep = None
        latest_indep = None
        spacing_hours = None

    evidence_paths = {
        path for item in sorted_assessments for path in item.evidence_paths if path
    } | {path for event in reflection_events for path in event.evidence_paths if path}
    categories_passed = tuple(
        sorted({item.category for item in assessment_passes if item.category})
    )

    latest_assessment = sorted_assessments[-1] if sorted_assessments else None
    latest_attempt_at = _iso(latest_assessment.created_at) if latest_assessment else None
    latest_attempt_correct = latest_assessment.correct if latest_assessment else None
    latest_attempt_independent = (latest_assessment.hints_used == 0) if latest_assessment else None

    # Never attach current workspace-wide ConceptMastery summary to historical snapshots.
    effective_summary = None if is_historical_snapshot else mastery_summary

    if effective_summary is not None:
        due_utc = _as_utc(effective_summary.due_at)
        last_practiced_utc = _as_utc(effective_summary.last_practiced_at)
        if due_utc <= current_time:
            review_state: ReviewStatus = "due"
            overdue_hours: float | None = round(
                (current_time - due_utc).total_seconds() / 3600.0, 2
            )
        else:
            review_state = "scheduled"
            overdue_hours = 0.0
        review = SpacedReviewStatus(
            status=review_state,
            due_at=_iso(due_utc),
            last_practiced_at=_iso(last_practiced_utc),
            overdue_hours=overdue_hours,
            source="concept_mastery",
        )
    else:
        review = SpacedReviewStatus(
            status="not_scheduled",
            due_at=None,
            last_practiced_at=None,
            overdue_hours=None,
            source="none",
        )

    evidence = EvidenceBreakdown(
        explored_events=explored_events,
        assessment_attempts=len(sorted_assessments),
        assessment_passes=len(assessment_passes),
        distinct_assessments_attempted=len(distinct_assessments_attempted),
        distinct_assessments_passed=len(distinct_assessments_passed),
        independent_assessment_attempts=len(independent_attempts),
        independent_assessment_passes=len(independent_passes),
        delayed_recall_attempts=recall_attempts,
        delayed_recall_passes=recall_passes,
        distinct_independent_exercises_passed=len(independent_by_exercise),
        assisted_assessment_passes=len(assisted_passes),
        distinct_evidence_paths=len(evidence_paths),
        distinct_categories_passed=categories_passed,
        reflection_attempts=len(reflection_events),
        reflection_passes=len(reflection_passes),
        distinct_reflections_passed=len(distinct_reflections_passed),
        reflection_hints_unknown=reflection_hints_unknown,
        earliest_independent_pass_at=_iso(earliest_indep),
        latest_independent_pass_at=_iso(latest_indep),
        independent_spacing_hours=spacing_hours,
        latest_attempt_at=latest_attempt_at,
        latest_attempt_correct=latest_attempt_correct,
        latest_attempt_independent=latest_attempt_independent,
        mastery_summary_attempts=effective_summary.attempts if effective_summary else None,
        mastery_summary_successes=effective_summary.successes if effective_summary else None,
        mastery_summary_streak=effective_summary.streak if effective_summary else None,
    )

    unmet: list[str] = []
    limitations: list[str] = []

    if is_historical_snapshot:
        limitations.append(
            "Historical snapshot excludes current workspace-wide ConceptMastery summary "
            "state and activity recorded after a newer repository version was published."
        )
    if reflection_hints_unknown:
        limitations.append(
            "Reflection learning events do not record hint usage, so reflection passes "
            "cannot satisfy the unassisted exercise criterion on their own."
        )
    elif reflection_passes:
        limitations.append(
            "Reflection hint usage is client-reported and cannot verify independent "
            "mastery on its own."
        )
    if effective_summary is not None and not sorted_assessments:
        limitations.append(
            "ConceptMastery summary exists without matching assessment attempt rows; "
            "aggregate counters alone cannot verify distinct exercises or spacing."
        )
    elif effective_summary is not None and effective_summary.attempts > len(sorted_assessments):
        limitations.append(
            "ConceptMastery summary is workspace-scoped and includes attempts outside "
            "this repository snapshot history."
        )
    if not indexed_in_version and not sorted_assessments and not sorted_events:
        limitations.append(
            "Concept has no indexed evidence or learner activity in this repository version."
        )

    distinct_indep_count = len(independent_by_exercise)
    if distinct_indep_count < policy.min_distinct_exercises:
        unmet.append(
            f"requires_distinct_exercises:{distinct_indep_count}/{policy.min_distinct_exercises}"
        )
    if len(independent_passes) < policy.min_independent_passes:
        unmet.append(
            f"requires_independent_passes:{len(independent_passes)}/{policy.min_independent_passes}"
        )
    if spacing_hours is None or spacing_hours < policy.min_spacing_hours:
        actual = 0.0 if spacing_hours is None else spacing_hours
        unmet.append(f"requires_spacing_hours:{actual:.1f}/{policy.min_spacing_hours:.1f}")
    if policy.require_latest_correct and latest_attempt_correct is False:
        unmet.append("latest_attempt_incorrect")
    if policy.require_not_overdue and review.status == "due":
        unmet.append("spaced_review_due")

    has_any_practice = bool(
        sorted_assessments
        or reflection_events
        or (effective_summary is not None and effective_summary.attempts > 0)
    )
    has_any_pass = bool(assessment_passes or reflection_passes)

    if not unmet and has_any_pass:
        state: ProgressState = "mastered"
        mastery_supported = True
    elif has_any_pass:
        state = "demonstrated"
        mastery_supported = False
    elif has_any_practice:
        state = "practiced"
        mastery_supported = False
    elif explored_events > 0:
        state = "explored"
        mastery_supported = False
    else:
        state = "encountered"
        mastery_supported = False

    return ConceptProgressReport(
        concept_id=concept_id,
        concept_name=concept_name,
        state=state,
        mastery_supported=mastery_supported,
        evidence=evidence,
        review=review,
        is_historical_snapshot=is_historical_snapshot,
        unmet_mastery_criteria=tuple(unmet),
        limitations=tuple(limitations),
    )


def _extract_event_evidence_paths(details: dict[str, Any]) -> tuple[str, ...]:
    raw_evidence = details.get("evidence")
    if not isinstance(raw_evidence, list):
        return ()
    return tuple(
        item["path"]
        for item in raw_evidence
        if isinstance(item, dict) and isinstance(item.get("path"), str) and item["path"]
    )


def _extract_assessment_evidence_paths(raw_evidence: Any) -> tuple[str, ...]:
    if not isinstance(raw_evidence, list):
        return ()
    return tuple(
        item["path"]
        for item in raw_evidence
        if isinstance(item, dict) and isinstance(item.get("path"), str) and item["path"]
    )


def snapshot_boundary(session: Session, version: RepositoryVersion) -> tuple[bool, datetime | None]:
    """Return ``(is_historical_snapshot, next_published_at)`` for a version.

    If a newer published version exists in the same repository, this version is
    a historical snapshot and its cutoff is ``next_published_at`` (exclusive).
    """
    if version.published_at is None:
        return False, None
    if version.snapshot_hash:
        # Local imports reuse a version when its contents reappear. The first
        # distinct publication after its last activation freezes that history.
        jobs = select(IngestionJob.updated_at, IngestionJob.id).where(
            IngestionJob.repository_id == version.repository_id,
            IngestionJob.status == "succeeded",
            IngestionJob.version_id.is_not(None),
        )
        activation = session.execute(
            jobs.where(IngestionJob.version_id == version.id)
            .order_by(IngestionJob.updated_at.desc(), IngestionJob.id.desc())
            .limit(1)
        ).first()
        if activation:
            cutoff = session.scalar(
                jobs.where(
                    IngestionJob.version_id != version.id,
                    (IngestionJob.updated_at > activation.updated_at)
                    | (
                        (IngestionJob.updated_at == activation.updated_at)
                        & (IngestionJob.id > activation.id)
                    ),
                )
                .order_by(IngestionJob.updated_at, IngestionJob.id)
                .limit(1)
            )
            return cutoff is not None, cutoff
    next_published_at = session.scalar(
        select(func.min(RepositoryVersion.published_at)).where(
            RepositoryVersion.repository_id == version.repository_id,
            RepositoryVersion.published_at.is_not(None),
            RepositoryVersion.published_at > version.published_at,
        )
    )
    return (next_published_at is not None), next_published_at


def visible_publications(version: RepositoryVersion, cutoff: datetime | None):
    """Include intervening publications when an older local snapshot is reactivated."""
    if version.snapshot_hash:
        if cutoff is None:
            return RepositoryVersion.published_at.is_not(None)
        return RepositoryVersion.published_at < cutoff
    return RepositoryVersion.published_at <= version.published_at


def _project_attempts(
    session: Session,
    version: RepositoryVersion,
    concepts: Iterable[str],
    next_published_at: datetime | None,
) -> dict[str, list[ExerciseAttemptRecord]]:
    concepts = set(concepts)
    # Assessment attempt history scoped to prevent future-version or future-time leakage.
    attempts_by_concept: dict[str, list[ExerciseAttemptRecord]] = {cid: [] for cid in concepts}
    assessment_query = (
        select(AssessmentConcept.concept_id, Assessment, AssessmentAttempt, EvaluationResult)
        .select_from(AssessmentConcept)
        .join(Assessment, Assessment.id == AssessmentConcept.assessment_id)
        .join(AssessmentAttempt, AssessmentAttempt.assessment_id == Assessment.id)
        .join(EvaluationResult, EvaluationResult.attempt_id == AssessmentAttempt.id)
        .join(RepositoryVersion, RepositoryVersion.id == Assessment.version_id)
        .where(
            RepositoryVersion.repository_id == version.repository_id,
            AssessmentConcept.concept_id.in_(concepts),
        )
    )
    if version.published_at is not None:
        assessment_query = assessment_query.where(
            visible_publications(version, next_published_at),
        )
    else:
        assessment_query = assessment_query.where(Assessment.version_id == version.id)
    if next_published_at is not None:
        assessment_query = assessment_query.where(AssessmentAttempt.created_at < next_published_at)
    assessment_rows = session.execute(
        assessment_query.order_by(AssessmentAttempt.created_at, AssessmentAttempt.id)
    ).all()
    for cid, assessment, attempt, outcome in assessment_rows:
        attempts_by_concept[cid].append(
            ExerciseAttemptRecord(
                attempt_id=str(attempt.id),
                exercise_id=_exercise_key(cid, assessment),
                created_at=attempt.created_at,
                correct=outcome.correct,
                hints_used=attempt.hints_used,
                method=outcome.method,
                category=assessment.category,
                evidence_paths=_extract_assessment_evidence_paths(assessment.evidence),
            )
        )

    return attempts_by_concept


def _replay_schedule(attempts: list[ExerciseAttemptRecord]) -> MasterySummaryRecord:
    streak = 0
    for attempt in attempts:
        streak, interval = review_interval(attempt.correct, attempt.hints_used, streak)
    last = _as_utc(attempts[-1].created_at)
    return MasterySummaryRecord(
        attempts=len(attempts),
        successes=sum(item.correct for item in attempts),
        streak=streak,
        last_practiced_at=last,
        due_at=last + interval,
    )


def project_schedules(
    session: Session, version: RepositoryVersion, concepts: Iterable[str]
) -> dict[str, MasterySummaryRecord]:
    """Project-only priorities for practice selection and the knowledge map."""
    historical, cutoff = snapshot_boundary(session, version)
    if historical or version.published_at is None:
        return {}
    history = _project_attempts(session, version, concepts, cutoff)
    return {cid: _replay_schedule(rows) for cid, rows in history.items() if rows}


def concept_progress_for_version(
    session: Session,
    version: RepositoryVersion,
    *,
    concept_ids: list[str] | tuple[str, ...] | None = None,
    now: datetime | None = None,
    policy: ProgressPolicy = DEFAULT_POLICY,
) -> list[ConceptProgressReport]:
    """Load persisted evidence for a repository version and evaluate each concept.

    Read-only: reads ``Concept``, ``ConceptEvidence``, ``Assessment`` / ``AssessmentAttempt`` /
    ``EvaluationResult`` (scoped to avoid future-version leakage), and
    ``LearningEvent`` (repository history through ``version.published_at`` and
    before any newer published version).
    """
    is_historical, next_published_at = snapshot_boundary(session, version)

    indexed_ids = set(
        session.scalars(
            select(ConceptEvidence.concept_id)
            .where(ConceptEvidence.version_id == version.id)
            .distinct()
        ).all()
    )
    target_ids = set(concept_ids) if concept_ids is not None else set(indexed_ids)
    if not target_ids:
        return []

    concepts = {
        row.id: row.name
        for row in session.scalars(
            select(Concept).where(Concept.id.in_(target_ids)).order_by(Concept.name, Concept.id)
        ).all()
    }
    if not concepts:
        return []

    attempts_by_concept = _project_attempts(session, version, concepts, next_published_at)
    mastery_by_concept = {
        cid: _replay_schedule(rows)
        for cid, rows in attempts_by_concept.items()
        if rows and not is_historical and version.published_at is not None
    }

    # Repository-scoped learning events up to this version and before any newer version.
    events_by_concept: dict[str, list[ReflectionEventRecord]] = {cid: [] for cid in concepts}
    if version.published_at is not None:
        event_query = (
            select(LearningEvent)
            .join(RepositoryVersion, RepositoryVersion.id == LearningEvent.version_id)
            .where(
                RepositoryVersion.repository_id == version.repository_id,
                visible_publications(version, next_published_at),
                LearningEvent.concept_id.in_(concepts.keys()),
            )
        )
        if next_published_at is not None:
            event_query = event_query.where(LearningEvent.created_at < next_published_at)
        event_rows = session.scalars(
            event_query.order_by(LearningEvent.created_at, LearningEvent.id)
        ).all()
    else:
        event_rows = session.scalars(
            select(LearningEvent)
            .where(
                LearningEvent.version_id == version.id,
                LearningEvent.concept_id.in_(concepts.keys()),
            )
            .order_by(LearningEvent.created_at, LearningEvent.id)
        ).all()

    for event in event_rows:
        details = event.details if isinstance(event.details, dict) else {}
        exercise = details.get("exercise") if isinstance(details.get("exercise"), dict) else {}
        evaluation = (
            details.get("evaluation") if isinstance(details.get("evaluation"), dict) else {}
        )
        eval_data = evaluation.get("data") if isinstance(evaluation.get("data"), dict) else {}
        raw_hints = details.get("hints_used")
        hints_used = (
            raw_hints
            if isinstance(raw_hints, int) and not isinstance(raw_hints, bool) and raw_hints >= 0
            else None
        )
        events_by_concept[event.concept_id].append(
            ReflectionEventRecord(
                event_id=str(event.id),
                kind=event.kind,
                created_at=event.created_at,
                exercise_id=exercise.get("id") if isinstance(exercise.get("id"), str) else None,
                outcome=(
                    eval_data.get("outcome") if isinstance(eval_data.get("outcome"), str) else None
                ),
                hints_used=hints_used,
                evidence_paths=_extract_event_evidence_paths(details),
            )
        )

    current_time = now or datetime.now(UTC)
    return [
        evaluate_concept_progress(
            concept_id=cid,
            concept_name=concepts[cid],
            indexed_in_version=cid in indexed_ids,
            assessment_attempts=attempts_by_concept[cid],
            learning_events=events_by_concept[cid],
            mastery_summary=mastery_by_concept.get(cid),
            is_historical_snapshot=is_historical,
            now=current_time,
            policy=policy,
        )
        for cid in sorted(concepts, key=lambda key: (concepts[key], key))
    ]
