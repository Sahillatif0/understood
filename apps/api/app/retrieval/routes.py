from uuid import UUID, uuid5

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_, select

from app.architecture.models import GraphNode
from app.core.http import Database
from app.ingestion.models import Language
from app.intelligence.context_compiler import compile_context
from app.intelligence.providers import (
    configured_embedder,
    configured_generator,
    configured_v3_generator,
)
from app.investigation.service import Investigation, investigate
from app.repositories.routes import get_version
from app.retrieval.answers import Answer, answer_question
from app.retrieval.search import Excerpt, SearchMode, SearchResult, search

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


class InvestigationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    question: str = Field(min_length=1, max_length=800)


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
        embedder=configured_embedder(),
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
            compiled = [
                Excerpt(
                    id=uuid5(
                        version_id, item.path + ":" + str(item.start_line) + ":" + item.content_hash
                    ),
                    file_id=uuid5(version_id, item.path),
                    path=item.path,
                    language="unknown",
                    start_line=item.start_line,
                    end_line=item.end_line,
                    symbol=item.symbol_name,
                    text=item.content,
                    score=1.0,
                )
                for item in package.evidence
            ]
            results = compiled + [
                item
                for item in results
                if not any(
                    item.path == found.path and item.start_line == found.start_line
                    for found in compiled
                )
            ]
            diagnostics["compiler"] = package.diagnostics
    return answer_question(
        question, results, configured_v3_generator(), diagnostics=diagnostics, version_id=version_id
    )


@router.post("/investigations")
def investigate_source(
    db: Database, repository_id: UUID, version_id: UUID, request: InvestigationRequest
) -> Investigation:
    get_version(db, repository_id, version_id)
    return investigate(
        db, version_id, request.question, configured_generator(), configured_embedder()
    )
