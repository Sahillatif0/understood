import json
import re
from contextlib import contextmanager
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_, select, text

from app.architecture.models import GraphNode
from app.core.http import Database, fail, session
from app.experience.models import Briefing
from app.ingestion.models import Language
from app.intelligence.context_compiler import compile_context
from app.intelligence.providers import (
    ProviderSettings,
    configured_embedder,
    configured_v3_generator,
    remote_source_allowed,
    remote_source_repository,
    resolved_provider_settings,
    v3_provider_identity,
)
from app.intelligence.runner import upsert_briefing
from app.intelligence.telemetry import record_generation_usage
from app.investigation.service import Investigation, investigate
from app.learning.grounded import digest
from app.repositories.routes import get_version
from app.retrieval.answers import SYSTEM, Answer, answer_question
from app.retrieval.call_trace import CallOrigin, CallStep, trace_calls
from app.retrieval.cli_evidence import option_evidence
from app.retrieval.comparisons import GUIDANCE as COMPARISON_GUIDANCE
from app.retrieval.hosted_ask import INSTRUCTIONS, HostedAsk
from app.retrieval.lesson_changes import LessonComparison, compare_lesson
from app.retrieval.proposal_lessons import compiled_excerpt, teach_proposal
from app.retrieval.question_parts import cover_question_parts, multipart_questions
from app.retrieval.screen_evidence import screen_evidence
from app.retrieval.search import SearchMode, SearchResult, cited_calls, search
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
    prior_question: str | None = Field(default=None, min_length=1, max_length=240)
    context: str | None = Field(default=None, min_length=1, max_length=160)
    preferred_path: str | None = Field(default=None, min_length=1, max_length=512)
    preferred_line: int | None = Field(default=None, ge=1, le=1_000_000_000)
    director: bool = False
    local_only: bool = False
    hosted_free: bool = False
    prediction_pilot: bool = False
    depth: Literal["simple", "detailed", "technical"] | None = None


class InvestigationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    question: str = Field(min_length=1, max_length=800)


@router.post("/lesson-changes")
def lesson_changes(db: Database, repository_id: UUID, version_id: UUID, request: LessonComparison):
    get_version(db, repository_id, version_id)
    get_version(db, repository_id, request.original)
    return compare_lesson(db, version_id, request)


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
    scope: str = Query(default="", max_length=512),
):
    get_version(db, repository_id, version_id)
    return teach_proposal(
        db, repository_id, version_id, proposal_id, director=director, batch=batch, scope=scope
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


def resolve_question_symbol(
    db: Database, version_id: UUID, request: QuestionRequest
) -> GraphNode | Answer | None:
    """Resolve explicit context or a single named call without guessing between symbols."""
    context = request.context
    if context is None:
        calls = set(re.findall(r"(?<![\w.])([A-Za-z_]\w*(?:\.\w+)*)\(\)", request.question))
        if len(calls) == 1 and len(multipart_questions(request.question)) <= 1:
            context = calls.pop()
    if context and not request.language:
        name = context.casefold()
        label = func.lower(GraphNode.label)
        candidates = select(GraphNode).where(
            GraphNode.version_id == version_id,
            GraphNode.kind.in_(("function", "method", "class")),
            or_(label == name, label.endswith(f".{name}", autoescape=True)),
        )
        if request.path_prefix:
            prefix = request.path_prefix.rstrip("/")
            candidates = candidates.where(
                or_(
                    GraphNode.path == prefix,
                    GraphNode.path.startswith(prefix + "/", autoescape=True),
                )
            )
        # A follow-up can identify one of several same-named symbols via an inspected file.
        # Keep exact labels ahead of suffix matches and never let a hint escape a filter.
        order = [(label == name).desc()]
        if request.preferred_path:
            order.append((GraphNode.path == request.preferred_path).desc().nulls_last())
        matching = list(
            db.scalars(candidates.order_by(*order, GraphNode.path, GraphNode.id).limit(3))
        )

        def priority(node):
            return node.label.casefold() == name, bool(
                request.preferred_path and node.path == request.preferred_path
            )

        if len(matching) > 1 and priority(matching[0]) == priority(matching[1]):
            examples = [
                f"{node.label} in {node.path}:{node.start_line}"
                for node in matching
                if node.path and priority(node) == priority(matching[0])
            ]
            return Answer(
                mode="extractive",
                answer=(
                    "More than one indexed symbol matches this context. Specify its class or file."
                    + (" Matches include " + ", ".join(examples) + "." if examples else "")
                ),
                citations=[],
                insufficient_evidence=True,
                evidence_status="insufficient",
                diagnostics={"answerability": "ambiguous_symbol"},
            )
        if matching:
            return matching[0]
    return None


def _chat_unavailable(settings: ProviderSettings) -> str:
    if not remote_source_allowed.get():
        if remote_source_repository.get():
            return "Project sharing is off. Review Allow source sharing in this project's Settings."
        return "This project only permits local search."
    if settings.v3_generation_provider != "chatgpt" and not settings.chat_model:
        return "Choose a chat model in Settings or use local search."
    if not settings.allow_source_sharing:
        return "Chat sharing is off. Review provider sharing in Settings or use local search."
    if settings.v3_generation_provider == "chatgpt" and not settings.allow_chatgpt_source_sharing:
        return "ChatGPT sharing is off. Review ChatGPT in Settings or use local search."
    return "Chat is unavailable. Check the model endpoint and credentials in Settings."


@router.post("/questions")
def ask_source(
    db: Database, repository_id: UUID, version_id: UUID, request: QuestionRequest
) -> Answer:
    get_version(db, repository_id, version_id)
    matched_symbol = resolve_question_symbol(db, version_id, request)
    if isinstance(matched_symbol, Answer):
        return matched_symbol
    question = (
        f"About {request.context}: {request.question}" if request.context else request.question
    )
    if request.prior_question and (request.preferred_path or request.path_prefix):
        question = f"Previous question: {request.prior_question}\nFollow-up: {question}"
    evidence = search(
        db,
        version_id,
        question,
        language=request.language,
        path_prefix=request.path_prefix,
        preferred_path=request.preferred_path,
        preferred_line=request.preferred_line,
        mode="graph",
        embedder=None
        if request.hosted_free or request.local_only or request.director
        else configured_embedder(),
    )
    results = evidence.results
    diagnostics = {"query": question, "retrieval_mode": evidence.mode, "compiler": None}
    if evidence.semantic_coverage is not None:
        diagnostics["semantic_coverage"] = evidence.semantic_coverage.model_dump()
    # The question and provider call stay whole; only local evidence collection is split.
    parts = multipart_questions(request.question) if matched_symbol is None else []
    if parts:
        per_part = [
            search(
                db,
                version_id,
                part,
                mode="keyword",
                language=request.language,
                path_prefix=request.path_prefix,
            ).results
            for part in parts
        ]
        results = cover_question_parts(results, per_part)
        diagnostics["question_parts"] = len(parts)
    destinations: dict[UUID, list[str]] = {}
    page_calls: dict[UUID, list[int]] = {}
    if matched_symbol is None:
        screen = screen_evidence(
            db,
            version_id,
            request.question,
            destinations=destinations,
            page_calls=page_calls,
            language=request.language,
            path_prefix=request.path_prefix,
        )
        if screen:
            diagnostics["screen_anchors"] = [
                {"path": item.path, "start_line": item.start_line} for item in screen
            ]
            results = [*screen, *results]
        anchors = option_evidence(
            db,
            version_id,
            request.question,
            language=request.language,
            path_prefix=request.path_prefix,
        )
        if anchors:
            diagnostics["cli_anchors"] = [
                {"path": item.path, "start_line": item.start_line} for item in anchors
            ]
            results = [*anchors, *results]
    # Explicit search filters must continue to constrain every supplied excerpt.
    if matched_symbol is not None:
        package = compile_context(
            db,
            repository_id,
            version_id,
            "repository_question",
            matched_symbol.label,
            {"seed_path": matched_symbol.path, "seed_symbol_id": matched_symbol.id},
        )
        if (
            package.evidence
            and (package.evidence[0].symbol_name or "").casefold()
            == matched_symbol.label.casefold()
        ):
            prefix = request.path_prefix.rstrip("/") if request.path_prefix else None
            allowed = [
                item
                for item in package.evidence
                if prefix is None or item.path == prefix or item.path.startswith(prefix + "/")
            ]
            compiled = [compiled_excerpt(version_id, item) for item in allowed]
            results = compiled + [
                item
                for item in results
                if not any(
                    item.path == found.path and item.start_line == found.start_line
                    for found in compiled
                )
            ]
            diagnostics["compiler"] = (
                {
                    "scope_filtered": True,
                    "selected": [
                        {"path": item.path, "start_line": item.start_line} for item in allowed
                    ],
                }
                if prefix
                else package.diagnostics
            )
    if request.local_only:
        diagnostics["local_only"] = True
    if request.hosted_free and not request.local_only:
        diagnostics["hosted_free"] = True
    settings = None if request.local_only else resolved_provider_settings()
    provider_identity = v3_provider_identity(settings) if settings else ("local", "source", "")
    key = None
    saved = None
    if request.director and results and not request.local_only:
        identity = digest(
            [
                "cited-facts-v3",
                str(version_id),
                question,
                request.model_dump(mode="json"),
                (INSTRUCTIONS if request.hosted_free else SYSTEM + DIRECTOR)
                + (COMPARISON_GUIDANCE if parts else "")
                + ("cli-labels-v1" if diagnostics.get("cli_anchors") else ""),
                Answer.model_json_schema(),
                provider_identity,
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
    if saved is not None:
        answer = Answer.model_validate(saved.document)
        answer.cached = True
        answer.diagnostics = {**diagnostics, "cache": "hit", "generation_attempts": 0}
    else:
        extra_kwargs = {"prediction_pilot": True} if request.prediction_pilot else {}
        generator = None if request.local_only else configured_v3_generator()
        unavailable = _chat_unavailable(settings) if settings and generator is None else None
        if request.hosted_free and generator is not None:
            generator = HostedAsk(generator)
        answer = answer_question(
            question,
            results,
            generator,
            diagnostics=diagnostics,
            version_id=version_id,
            director=request.director,
            depth=request.depth,
            **extra_kwargs,
        )
        if unavailable and answer.generation_error:
            answer.generation_error = unavailable
    if destinations and (answer.insufficient_evidence or answer.generation_error):
        # Keep navigation facts available even if generation abstains.
        citations = list({item.id: item for item in screen if item.id in destinations}.values())
        routes: dict[str, list[str]] = {}
        pages = set()
        for number, item in enumerate(citations, 1):
            for route in destinations[item.id]:
                steps = routes.setdefault(route, [])
                if item.id not in page_calls:
                    steps.append(f"Navigation link in {item.path} [{number}].")
                    continue
                pages.add(route)
                steps.append(f"Page export in {item.path} [{number}].")
                if lines := page_calls[item.id]:
                    locations = ", ".join(str(line) for line in lines)
                    steps.append(
                        f"Page source contains fetch calls at lines {locations} [{number}]."
                    )
                steps.append("Runtime requests and rendering order are unconfirmed.")
        for route, steps in routes.items():
            if route not in pages:
                steps.append("The destination page could not be confirmed in this scope.")
        answer = Answer(
            mode="extractive",
            answer="\n\n".join(
                f"The link points to {route}. {' '.join(paths)}" for route, paths in routes.items()
            ),
            citations=citations,
            evidence_status="partial",
            diagnostics=answer.diagnostics,
            generation_error=answer.generation_error,
        )
    answer.diagnostics["call_links"] = cited_calls(db, version_id, answer.citations)
    if key and saved is None and answer.mode == "generated" and answer.claims:
        upsert_briefing(db, version_id, key, answer.model_dump(mode="json"))
    provider, model, _endpoint = provider_identity
    raw_usage = {} if answer.cached else answer.diagnostics.get("usage") or {}
    record_generation_usage(
        db,
        task_type="question",
        provider=provider,
        model=model,
        status=answer.mode,
        repository_id=repository_id,
        version_id=version_id,
        cache_hit=answer.cached,
        usage={
            "input_tokens": raw_usage.get("prompt_tokens"),
            "output_tokens": raw_usage.get("completion_tokens"),
            "total_tokens": raw_usage.get("total_tokens"),
        },
        repair_attempts=answer.diagnostics.get("repair_attempts", 0),
        error_code=(answer.diagnostics.get("provider_error") or {}).get("code"),
    )
    return answer


def _sse(event: str, payload: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


@router.post("/questions/stream")
def ask_question_stream(
    db: Database, repository_id: UUID, version_id: UUID, request: QuestionRequest
) -> StreamingResponse:
    """Stream structured progress stages and the final grounded Answer over SSE."""
    get_version(db, repository_id, version_id)

    def events():
        yield _sse("stage", {"stage": "retrieving"})
        try:
            # The function-scoped dependency has closed before streaming starts.
            with contextmanager(session)() as stream_db:
                answer = ask_source(stream_db, repository_id, version_id, request)
        except Exception as exc:
            yield _sse("error", {"code": "stream_failed", "message": type(exc).__name__})
            return
        yield _sse("stage", {"stage": "complete", "mode": answer.mode, "cached": answer.cached})
        yield _sse("complete", answer.model_dump(mode="json"))

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/call-trace")
def trace_source(
    db: Database, repository_id: UUID, version_id: UUID, request: CallOrigin
) -> list[CallStep]:
    get_version(db, repository_id, version_id)
    if request.end_line < request.start_line:
        raise fail(422, "invalid_span", "The end line must follow the start line.")
    return trace_calls(db, version_id, request)


@router.post("/investigations")
def investigate_source(
    db: Database, repository_id: UUID, version_id: UUID, request: InvestigationRequest
) -> Investigation:
    get_version(db, repository_id, version_id)
    return investigate(
        db, version_id, request.question, configured_v3_generator(), configured_embedder()
    )
