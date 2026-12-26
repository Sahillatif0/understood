from types import SimpleNamespace
from uuid import uuid4

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.architecture.models import GraphNode
from app.retrieval import routes


def test_scoped_question_compiles_selected_symbol_without_leaking_other_paths(monkeypatch):
    engine = create_engine("sqlite://")
    GraphNode.__table__.create(engine)
    repository, version, previous = uuid4(), uuid4(), uuid4()
    with Session(engine) as db:
        for rev, node_id, path in [
            (version, "helper", "frontend/helper/page.tsx"),
            (version, "staff", "frontend/staff/page.tsx"),
            (previous, "old", "frontend/helper/old.tsx"),
        ]:
            db.add(
                GraphNode(
                    version_id=rev,
                    id=node_id,
                    kind="function",
                    label="Page.save",
                    path=path,
                    start_line=10,
                    end_line=20,
                    provenance="static",
                )
            )
        db.flush()
        monkeypatch.setattr(routes, "get_version", lambda *_: None)
        monkeypatch.setattr(
            routes, "search", lambda *a, **k: routes.SearchResult(results=[], mode="keyword")
        )
        monkeypatch.setattr(routes, "configured_embedder", lambda: None)
        monkeypatch.setattr(routes, "configured_v3_generator", lambda: None)
        monkeypatch.setattr(routes, "compiled_excerpt", lambda _version, item: item)
        seen = {}

        def compile_mock(_db, _repo, selected_version, _task, target, options):
            seen["seed"] = (selected_version, target, options)
            return SimpleNamespace(
                evidence=[
                    SimpleNamespace(
                        path="frontend/helper/page.tsx", start_line=10, symbol_name="Page.save"
                    ),
                    SimpleNamespace(
                        path="frontend/staff/page.tsx", start_line=30, symbol_name="staff"
                    ),
                ],
                diagnostics={"private": "frontend/staff/page.tsx"},
            )

        def answer_mock(question, evidence, generator, **kwargs):
            seen["evidence"] = evidence
            seen["diagnostics"] = kwargs["diagnostics"]
            return routes.Answer(mode="extractive", answer="", citations=[])

        monkeypatch.setattr(routes, "compile_context", compile_mock)
        monkeypatch.setattr(routes, "answer_question", answer_mock)
        request = routes.QuestionRequest(
            question="What happens?", context="save", path_prefix="frontend/helper"
        )
        routes.ask_source(db, repository, version, request)
        assert seen["seed"] == (
            version,
            "Page.save",
            {"seed_path": "frontend/helper/page.tsx", "seed_symbol_id": "helper"},
        )
        assert [item.path for item in seen["evidence"]] == ["frontend/helper/page.tsx"]
        assert "frontend/staff" not in str(seen["diagnostics"])
        ambiguous = routes.ask_source(
            db,
            repository,
            version,
            routes.QuestionRequest(question="What happens?", context="save"),
        )
        assert ambiguous.diagnostics["answerability"] == "ambiguous_symbol"
        assert "frontend/staff/page.tsx:10" in ambiguous.answer
        assert "frontend/helper/old.tsx" not in ambiguous.answer
        assert (
            routes.ask_source(
                db, repository, version, routes.QuestionRequest(question="What does save() do?")
            ).diagnostics["answerability"]
            == "ambiguous_symbol"
        )
        assert (
            routes.resolve_question_symbol(
                db, version, routes.QuestionRequest(question="Compare save() with cancel()")
            )
            is None
        )
        routes.ask_source(
            db,
            repository,
            version,
            routes.QuestionRequest(
                question="What happens?", context="save", preferred_path="frontend/staff/page.tsx"
            ),
        )
        assert seen["seed"][2]["seed_symbol_id"] == "staff"
        routes.ask_source(
            db,
            repository,
            version,
            request.model_copy(update={"preferred_path": "frontend/staff/page.tsx"}),
        )
        assert seen["seed"][2]["seed_symbol_id"] == "helper"
        follow_up = request.model_copy(update={"prior_question": "How does save work?"})
        routes.ask_source(db, repository, version, follow_up)
        assert seen["diagnostics"]["query"].startswith("Previous question: How does save work?")
