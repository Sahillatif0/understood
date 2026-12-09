from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_, select, text

from app.architecture.models import GraphNode
from app.core.http import Database, fail
from app.experience.models import Briefing
from app.ingestion.models import Language
from app.intelligence.context_compiler import compile_context
from app.intelligence.providers import (
    configured_embedder,
    configured_generator,
    configured_v3_generator,
    provider_settings,
    v3_provider_identity,
)
from app.investigation.service import Investigation, investigate
from app.learning.grounded import digest
from app.repositories.routes import get_version
from app.retrieval.answers import SYSTEM, Answer, answer_question
from app.retrieval.proposal_lessons import compiled_excerpt, teach_proposal
from app.retrieval.search import SearchMode, SearchResult, search
from app.retrieval.teaching_images import ImageRequest, lesson_image
from app.retrieval.teaching_visual import DIRECTOR

router = APIRouter(
    prefix="/api/v1/repositories/{repository_id}/versions/{version_id}",
    tags=["retrieval"],
)


class Filters(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    language: Language | None = None
    path_prefix: str | None = Field(default=None, min_length=1, max_length=512)


class SearchRequest(Filters):
    query: str = Field(min_length=1, max_length=800)
    limit: int = Field(default=8, ge=1, le=20)
    mode: SearchMode = "hybrid"


class QuestionRequest(Filters):
    question: str = Field(min_length=1, max_length=800)
    context: str | None = Field(default=None, min_length=1, max_length=160)
    director: bool = False
    depth: Literal["simple", "detailed", "technical"] | None = None


class InvestigationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    question: str = Field(min_length=1, max_length=800)


@router.post("/teaching/illustrations")
def make_illustration(db: Database, repository_id: UUID, version_id: UUID, request: ImageRequest):
    get_version(db, repository_id, version_id)
    return lesson_image(db, version_id, request)


@router.post("/questions/proposals/{proposal_id}")
def ask_about_proposal(
    db: Database,
    repository_id: UUID,
    version_id: UUID,
    proposal_id: str,
    director: bool = False,
    batch: int = Query(default=0, ge=0, le=99),
):
    get_version(db, repository_id, version_id)
    return teach_proposal(
        db, repository_id, version_id, proposal_id, director=director, batch=batch
    )


@router.post("/search")
def search_source(
    db: Database, repository_id: UUID, version_id: UUID, request: SearchRequest
) -> SearchResult:
    get_version(db, repository_id, version_id)
    return search(
        db,
        version_id,
        request.query,
        language=request.language,
        path_prefix=request.path_prefix,
        limit=request.limit,
        mode=request.mode,
        embedder=configured_embedder(),
    )


@router.post("/questions")
def ask_source(
    db: Database, repository_id: UUID, version_id: UUID, request: QuestionRequest
) -> Answer:
    get_version(db, repository_id, version_id)
    if request.context and not request.path_prefix and not request.language:
        name = request.context.casefold()
        label = func.lower(GraphNode.label)
        matching = list(
            db.scalars(
                select(GraphNode.label)
                .where(
                    GraphNode.version_id == version_id,
                    GraphNode.kind.in_(("function", "method", "class")),
                    or_(label == name, label.endswith(f".{name}", autoescape=True)),
                )
                .order_by((label == name).desc(), GraphNode.id)
                .limit(2)
            )
        )
        if len(matching) == 2 and (
            matching[0].casefold() != name or matching[1].casefold() == name
        ):
            return Answer(
                mode="extractive",
                answer=(
                    "More than one indexed symbol matches this context. Specify its class or file."
                ),
                citations=[],
                insufficient_evidence=True,
                evidence_status="insufficient",
                diagnostics={"answerability": "ambiguous_symbol"},
            )
    question = (
        f"About {request.context}: {request.question}" if request.context else request.question
    )
    evidence = search(
        db,
        version_id,
        question,
        language=request.language,
        path_prefix=request.path_prefix,
        mode="graph",
        embedder=None if request.director else configured_embedder(),
    )
    results = evidence.results
    diagnostics = {"query": question, "retrieval_mode": evidence.mode, "compiler": None}
    # Explicit search filters must continue to constrain every supplied excerpt.
    if request.context and not request.path_prefix and not request.language:
        package = compile_context(
            db, repository_id, version_id, "repository_question", request.context
        )
        if (
            package.evidence
            and (package.evidence[0].symbol_name or "").casefold() == request.context.casefold()
        ):
            compiled = [compiled_excerpt(version_id, item) for item in package.evidence]
            results = compiled + [
                item
                for item in results
                if not any(
                    item.path == found.path and item.start_line == found.start_line
                    for found in compiled
                )
            ]
            diagnostics["compiler"] = package.diagnostics
    key = None
    if request.director and results:
        identity = digest(
            [
                str(version_id),
                question,
                request.model_dump(mode="json"),
                SYSTEM + DIRECTOR,
                Answer.model_json_schema(),
                v3_provider_identity(provider_settings()),
                [item.model_dump(mode="json", exclude={"score"}) for item in results],
            ]
        )
        key = "directed-question:" + identity
        if db.get_bind().dialect.name == "postgresql" and not db.scalar(
            text("SELECT pg_try_advisory_xact_lock(:key)"),
            {"key": int.from_bytes(bytes.fromhex(identity[:16]), "big", signed=True)},
        ):
            raise fail(409, "lesson_pending", "This explanation is already being prepared.")
        saved = db.get(Briefing, (version_id, key))
        if saved:
            answer = Answer.model_validate(saved.document)
            answer.cached = True
            answer.diagnostics = {**diagnostics, "cache": "hit", "generation_attempts": 0}
            return answer
    answer = answer_question(
        question,
        results,
        configured_v3_generator(),
        diagnostics=diagnostics,
        version_id=version_id,
        director=request.director,
        depth=request.depth,
    )
    if key and answer.mode == "generated" and answer.claims:
        db.add(Briefing(version_id=version_id, key=key, document=answer.model_dump(mode="json")))
    return answer


@router.post("/investigations")
def investigate_source(
    db: Database, repository_id: UUID, version_id: UUID, request: InvestigationRequest
) -> Investigation:
    get_version(db, repository_id, version_id)
    return investigate(
        db, version_id, request.question, configured_generator(), configured_embedder()
    )
