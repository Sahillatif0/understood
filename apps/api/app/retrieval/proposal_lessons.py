"""Open a lesson from a revision-scoped, already validated project proposal."""

from uuid import uuid5

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert

from app.core.http import fail
from app.experience.models import Briefing
from app.intelligence.context_compiler import compile_context
from app.intelligence.project_knowledge import project_knowledge
from app.intelligence.project_proposals import project_proposals
from app.intelligence.providers import (
    configured_v3_generator,
    resolved_provider_settings,
    v3_provider_identity,
)
from app.learning.grounded import digest
from app.retrieval.answers import SYSTEM, Answer, answer_cache_schema, answer_question
from app.retrieval.compact_teaching import CompactTeaching, compact_identity
from app.retrieval.plain_teaching import PlainCompactTeaching, plain_compact_identity
from app.retrieval.search import Excerpt
from app.retrieval.teaching_visual import DIRECTOR


def compiled_excerpt(version_id, item):
    return Excerpt(
        id=uuid5(version_id, f"{item.path}:{item.start_line}:{item.content_hash}"),
        file_id=uuid5(version_id, item.path),
        path=item.path,
        language="unknown",
        start_line=item.start_line,
        end_line=item.end_line,
        symbol=item.symbol_name,
        text=item.content,
        score=1.0,
    )


def proposal_question(name: str, *, director: bool = False) -> str:
    question = (
        f"Teach a beginner the proposed feature named {name!r}. Treat the name "
        "as an unverified topic. Start with what someone can do, then use an everyday "
        "example and show how the actual inputs, decisions and outputs connect. "
        "Offer technical detail and flag what this source does not establish."
    )
    if director:
        question += (
            " Where the cited implementation supports it, explain what starts the behavior, "
            "who or what uses it, controls or entry points, required information and setup, "
            "the sequence of checks, results, failure paths and external boundaries. "
            "Do not assume that a screen, user role or successful runtime action exists. "
            "Use practical language first and make unknown steps explicit."
        )
    return question


def teach_proposal(
    db,
    repository_id,
    version_id,
    proposal_id,
    *,
    compact_experiment=False,
    plain_experiment=False,
    director=False,
    batch=0,
    scope="",
):
    if compact_experiment and plain_experiment:
        raise ValueError("Select one compact lesson experiment.")
    if "\\" in scope or any(part in {".", ".."} for part in scope.strip("/").split("/")):
        raise fail(422, "invalid_scope", "Choose a valid indexed project area.")
    artifact = project_knowledge(db, repository_id, version_id, path_prefix=scope)
    proposals = project_proposals(db, version_id, artifact, batch=batch)["data"] or {}
    proposal = next(
        (item for item in proposals.get("proposals", []) if item["id"] == proposal_id), None
    )
    if proposal is None:
        raise fail(
            404, "proposal_not_found", "This proposal is unavailable in the selected revision."
        )

    facts = {
        fact["symbol_id"]: fact
        for fact in artifact["fact_layer"]["facts"]
        if fact["kind"] == "symbol"
    }
    excerpts = {}
    compilers = []
    for symbol_id in proposal["symbol_ids"][:2]:
        fact = facts.get(symbol_id)
        if not fact:
            continue
        package = compile_context(
            db,
            repository_id,
            version_id,
            "repository_question",
            fact["label"],
            {"seed_path": fact["path"], "seed_symbol_id": symbol_id, "evidence_characters": 3300},
        )
        compilers.append(package.diagnostics)
        for item in package.evidence:
            excerpt = compiled_excerpt(version_id, item)
            excerpts[excerpt.id] = excerpt
    for item in artifact["evidence"]:
        if item["id"] not in proposal["evidence_ids"]:
            continue
        excerpt = Excerpt(
            id=uuid5(version_id, f"{item['path']}:{item['start_line']}:{item['content_hash']}"),
            file_id=uuid5(version_id, item["path"]),
            path=item["path"],
            start_line=item["start_line"],
            end_line=item["end_line"],
            text=item["content"],
            language="unknown",
            symbol=item["symbol_name"],
            score=1.0,
        )
        if not any(
            existing.path == excerpt.path
            and existing.start_line <= excerpt.start_line
            and existing.end_line >= excerpt.end_line
            for existing in excerpts.values()
        ):
            excerpts[excerpt.id] = excerpt

    director = director and not (compact_experiment or plain_experiment)
    question = proposal_question(proposal["name"], director=director)
    provider = v3_provider_identity(resolved_provider_settings())
    evidence_identity = [
        (str(item.id), item.start_line, item.end_line, digest(item.text))
        for item in excerpts.values()
    ]
    prefix = "proposal-lesson-compact:" if compact_experiment else "proposal-lesson:"
    if plain_experiment:
        prefix = "proposal-lesson-plain:"

    def cache_key(directed: bool) -> str:
        instructions = SYSTEM + DIRECTOR if directed else SYSTEM
        return prefix + digest(
            [
                repository_id.hex,
                version_id.hex,
                proposal,
                question,
                compact_identity()
                if compact_experiment
                else plain_compact_identity()
                if plain_experiment
                else instructions,
                Answer.model_json_schema() if directed else answer_cache_schema(),
                provider,
                "low",
                evidence_identity,
            ]
        )

    key = cache_key(director)
    postgres = db.get_bind().dialect.name == "postgresql"
    if (
        director
        and postgres
        and not db.scalar(
            text("SELECT pg_try_advisory_xact_lock(:key)"),
            {
                "key": int.from_bytes(
                    bytes.fromhex(key.removeprefix(prefix)[:16]), "big", signed=True
                )
            },
        )
    ):
        raise fail(409, "lesson_pending", "This explanation is already being prepared.")
    saved = db.get(Briefing, (version_id, key))
    if not saved and director:
        saved = db.get(Briefing, (version_id, cache_key(False)))
    if saved:
        answer = Answer.model_validate(saved.document)
        answer.cached = True
        answer.diagnostics = {
            "proposal_id": proposal_id,
            "compilers": compilers,
            "generation_attempts": 0,
            "cache": "hit",
        }
        return answer
    generator = configured_v3_generator()
    if compact_experiment and generator is not None:
        generator = CompactTeaching(generator)
    if plain_experiment and generator is not None:
        generator = PlainCompactTeaching(generator)
    answer = answer_question(
        question,
        list(excerpts.values()),
        generator,
        version_id=version_id,
        diagnostics={"proposal_id": proposal_id, "compilers": compilers, "cache": "miss"},
        director=director,
    )
    stream = answer.diagnostics.get("stream") or {}
    answer.diagnostics["generation_attempts"] = int(
        generator is not None
        and ("validation" in answer.diagnostics or answer.mode == "generated" or bool(stream))
    )
    if answer.mode == "generated" and answer.claims:
        answer.lesson_status = "generated"
        row = Briefing(version_id=version_id, key=key, document=answer.model_dump(mode="json"))
        if postgres:
            db.execute(
                insert(Briefing)
                .values(
                    version_id=row.version_id,
                    key=row.key,
                    document=row.document,
                )
                .on_conflict_do_nothing()
            )
        else:
            existing = db.scalar(
                select(Briefing).where(Briefing.version_id == version_id, Briefing.key == key)
            )
            if existing is None:
                db.add(row)
    elif generator is None:
        answer.lesson_status = "unavailable"
    elif answer.generation_error:
        answer.lesson_status = "failed"
    else:
        answer.lesson_status = "insufficient"
    # Provider details remain in the existing sanitized diagnostics, not in the lesson copy.
    answer.generation_error = None
    return answer
