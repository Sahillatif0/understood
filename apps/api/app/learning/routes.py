from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from itertools import combinations
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.http import Database
from app.learning.models import Concept, ConceptEvidence, ConceptPrerequisite
from app.mastery.models import ConceptMastery
from app.repositories.models import Repository
from app.repositories.routes import VERSION_PATH, get_version

router = APIRouter(prefix="/api/v1", tags=["learning"])


@dataclass(frozen=True, slots=True)
class EvidenceView:
    id: UUID
    path: str
    start_line: int
    end_line: int
    explanation: str
    detection_method: str
    confidence: str
    symbol_id: str | None


@dataclass(frozen=True, slots=True)
class ConceptView:
    id: str
    name: str
    description: str
    category: str
    prerequisites: tuple[str, ...]
    evidence: tuple[EvidenceView, ...]


@dataclass(frozen=True, slots=True)
class Concepts:
    concepts: tuple[ConceptView, ...]
    truncated: bool


@dataclass(frozen=True, slots=True)
class KnowledgeNode:
    id: str
    name: str
    description: str
    category: str
    detected: bool
    mastery: str = "unassessed"
    attempts: int = 0
    due_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class KnowledgeEdge:
    concept_id: str
    prerequisite_id: str


@dataclass(frozen=True, slots=True)
class RelatedConcepts:
    source: str
    target: str


@dataclass(frozen=True, slots=True)
class KnowledgeMap:
    nodes: tuple[KnowledgeNode, ...]
    edges: tuple[KnowledgeEdge, ...]
    related: tuple[RelatedConcepts, ...]


def _prerequisites(db: Session) -> dict[str, list[str]]:
    parents: dict[str, list[str]] = defaultdict(list)
    for relation in db.scalars(
        select(ConceptPrerequisite).order_by(
            ConceptPrerequisite.concept_id, ConceptPrerequisite.prerequisite_id
        )
    ):
        parents[relation.concept_id].append(relation.prerequisite_id)
    return parents


@router.get(VERSION_PATH + "/concepts")
def concepts(
    repository_id: UUID,
    version_id: UUID,
    db: Database,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> Concepts:
    get_version(db, repository_id, version_id)
    detected = list(
        db.scalars(
            select(Concept)
            .join(ConceptEvidence)
            .where(ConceptEvidence.version_id == version_id)
            .distinct()
            .order_by(Concept.name, Concept.id)
            .limit(limit + 1)
        )
    )
    if not detected:
        return Concepts((), False)
    items = detected[:limit]
    evidence: dict[str, list[EvidenceView]] = defaultdict(list)
    for source in db.scalars(
        select(ConceptEvidence)
        .where(
            ConceptEvidence.version_id == version_id,
            ConceptEvidence.concept_id.in_(topic.id for topic in items),
        )
        .order_by(ConceptEvidence.path, ConceptEvidence.start_line, ConceptEvidence.id)
    ):
        evidence[source.concept_id].append(
            EvidenceView(
                source.id,
                source.path,
                source.start_line,
                source.end_line,
                source.explanation,
                source.detection_method,
                source.confidence,
                source.symbol_id,
            )
        )
    parents = _prerequisites(db)
    return Concepts(
        tuple(
            ConceptView(
                topic.id,
                topic.name,
                topic.description,
                topic.category,
                tuple(parents[topic.id]),
                tuple(evidence[topic.id]),
            )
            for topic in items
        ),
        len(detected) > limit,
    )


@router.get(VERSION_PATH + "/knowledge-map")
def knowledge_map(repository_id: UUID, version_id: UUID, db: Database) -> KnowledgeMap:
    get_version(db, repository_id, version_id)
    detected = set(
        db.scalars(
            select(ConceptEvidence.concept_id)
            .where(ConceptEvidence.version_id == version_id)
            .distinct()
        )
    )
    included = set(detected)
    parents = _prerequisites(db)
    remaining = list(detected)
    while remaining:
        concept = remaining.pop()
        for parent in parents[concept]:
            if parent not in included:
                remaining.append(parent)
                included.add(parent)
    nodes = db.scalars(
        select(Concept).where(Concept.id.in_(included)).order_by(Concept.name, Concept.id)
    )
    mastery = {
        state.concept_id: state
        for state in db.scalars(
            select(ConceptMastery)
            .join(Repository, Repository.workspace_id == ConceptMastery.workspace_id)
            .where(Repository.id == repository_id, ConceptMastery.concept_id.in_(included))
        )
    }
    evidence_groups: dict[tuple[str, str | int], set[str]] = defaultdict(set)
    for evidence in db.scalars(
        select(ConceptEvidence).where(ConceptEvidence.version_id == version_id)
    ):
        key = (evidence.path, evidence.symbol_id or evidence.start_line)
        evidence_groups[key].add(evidence.concept_id)
    related = {
        (source, target)
        for group in evidence_groups.values()
        for source, target in combinations(sorted(group), 2)
        if target not in parents[source] and source not in parents[target]
    }
    now = datetime.now(UTC)
    return KnowledgeMap(
        tuple(
            _knowledge_node(topic, topic.id in detected, mastery.get(topic.id), now)
            for topic in nodes
        ),
        tuple(
            KnowledgeEdge(concept, prerequisite)
            for concept in sorted(included)
            for prerequisite in parents[concept]
        ),
        tuple(RelatedConcepts(source, target) for source, target in sorted(related)),
    )


def _knowledge_node(
    topic: Concept, detected: bool, progress: ConceptMastery | None, now: datetime
) -> KnowledgeNode:
    if progress is None or progress.attempts == 0:
        return KnowledgeNode(topic.id, topic.name, topic.description, topic.category, detected)
    if progress.due_at <= now:
        state = "retention_review_due"
    elif progress.streak > 0:
        state = "demonstrated"
    elif progress.attempts > 1:
        state = "practicing"
    else:
        state = "learning"
    return KnowledgeNode(
        topic.id,
        topic.name,
        topic.description,
        topic.category,
        detected,
        state,
        progress.attempts,
        progress.due_at,
    )
