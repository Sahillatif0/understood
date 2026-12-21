import json
from dataclasses import asdict
from datetime import UTC, datetime
from hashlib import sha256
from uuid import UUID, uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.architecture.indexing import prepare_snapshot
from app.architecture.models import GraphEdge, GraphNode
from app.core.config import ROOT
from app.ingestion.models import Language, Snapshot
from app.ingestion.models import SourceFile as SnapshotFile
from app.intelligence.context_compiler import compile_context
from app.intelligence.generation import _source_integrity, _validate_schema
from app.intelligence.project_context import compile_project_context
from app.intelligence.project_knowledge import schema, validate_annotations
from app.intelligence.repository_facts import build_repository_facts, route_matches
from app.repositories.models import RepositoryVersion, SourceFile


@pytest.fixture(params=["positive", "negative"])
def indexed(request):
    engine = create_engine("sqlite://")
    for table in (
        RepositoryVersion.__table__,
        SourceFile.__table__,
        GraphNode.__table__,
        GraphEdge.__table__,
    ):
        table.create(engine)
    root = (
        (ROOT / "apps/api/tests/fixtures/v3_fullstack")
        if request.param == "positive"
        else (ROOT / "benchmarks/fixture")
    )
    source = []
    for p in sorted(root.rglob("*")):
        if p.is_file():
            text = p.read_text(encoding="utf-8")
            lang = {
                ".py": Language.PYTHON,
                ".ts": Language.TYPESCRIPT,
                ".tsx": Language.TSX,
                ".md": Language.MARKDOWN,
            }.get(p.suffix)
            if lang:
                source.append(
                    SnapshotFile(
                        path=p.relative_to(root).as_posix(),
                        language=lang,
                        text=text,
                        content_hash=sha256(text.encode()).hexdigest(),
                    )
                )
    snap = Snapshot(
        source_key="fixture:test",
        name="fixture",
        branch=None,
        commit_sha="a" * 40,
        files=tuple(source),
    )
    graph = prepare_snapshot(snap)
    repo = uuid4()
    version = (
        UUID("aeef681a-f209-4bed-9f28-25588e6e4990") if request.param == "positive" else uuid4()
    )
    with Session(engine) as db:
        db.add(
            RepositoryVersion(
                id=version,
                repository_id=repo,
                commit_sha=snap.commit_sha,
                published_at=datetime.now(UTC),
            )
        )
        db.add_all(
            [
                SourceFile(
                    id=uuid4(),
                    version_id=version,
                    path=f.path,
                    language=f.language.value,
                    content_hash=f.content_hash,
                    text=f.text,
                )
                for f in source
            ]
        )
        db.add_all([GraphNode(version_id=version, **asdict(n)) for n in graph.nodes])
        db.add_all([GraphEdge(version_id=version, **asdict(e)) for e in graph.edges])
        db.flush()
        package = compile_project_context(db, repo, version)
        yield request.param, db, package


def test_route_matching():
    assert route_matches("GET", "/orders/{order_id}", "GET", "/orders/123")
    assert not route_matches("GET", "/orders/{order_id}", "GET", "/orders")
    assert not route_matches("POST", "/orders/{order_id}", "GET", "/orders/123")
    assert not route_matches("GET", "/orders/{order_id}", "GET", "/orders/${id}")


def test_public_function_capability_stays_inside_its_exporting_package():
    engine = create_engine("sqlite://")
    for model in (RepositoryVersion, SourceFile, GraphNode, GraphEdge):
        model.__table__.create(engine)
    repo, version = uuid4(), uuid4()
    sources = {
        "pkg/__init__.py": "from .reader import load as read\n",
        "pkg/reader.py": "def load():\n    return 1\n\ndef helper():\n    return 2\n",
        "other/reader.py": "def load():\n    return 3\n",
    }
    files = tuple(
        SnapshotFile(path, Language.PYTHON, source, sha256(source.encode()).hexdigest())
        for path, source in sources.items()
    )
    projection = prepare_snapshot(Snapshot("local:test", "test", None, "a" * 40, files))
    with Session(engine) as db:
        db.add(
            RepositoryVersion(
                id=version, repository_id=repo, commit_sha="a" * 40, published_at=datetime.now(UTC)
            )
        )
        for item in files:
            db.add(
                SourceFile(
                    version_id=version,
                    path=item.path,
                    language=item.language.value,
                    content_hash=item.content_hash,
                    text=item.text,
                )
            )
        db.add_all(GraphNode(version_id=version, **asdict(n)) for n in projection.nodes)
        db.add_all(GraphEdge(version_id=version, **asdict(e)) for e in projection.edges)
        db.flush()
        facts = build_repository_facts(db, compile_project_context(db, repo, version))
        assert [(cap.trace_target, cap.trace_options) for cap in facts.capabilities] == [
            ("load", {"seed_path": "pkg/reader.py"})
        ]


def test_fact_gate(indexed):
    name, db, p = indexed
    facts = build_repository_facts(db, p)
    assert facts == build_repository_facts(db, p) and _source_integrity(db, p)
    assert all(f.version_id == p.version_id and f.evidence_ids for f in facts.facts)
    assert all(r.version_id == p.version_id and r.evidence_ids for r in facts.relationships)
    assert all(c.trace_target and c.trace_options.get("seed_path") for c in facts.capabilities)
    for candidate in facts.capabilities:
        walkthrough = compile_context(
            db,
            p.repository_id,
            p.version_id,
            "feature_walkthrough",
            candidate.trace_target,
            candidate.trace_options,
        )
        assert walkthrough.evidence[0].path == candidate.trace_options["seed_path"]
    _validate_schema(schema())
    if name == "positive":
        assert len(facts.capabilities) == 2
        assert {r.status for r in facts.relationships if r.kind == "http_match"} == {"inferred"}
        assert len([r for r in facts.relationships if r.kind == "http_match"]) == 2
        assert any(c.responsibility == "Data access" for c in facts.components)
    else:
        assert len(facts.capabilities) == 1
        assert any(r.status == "unmatched" and "/orders" in r.detail for r in facts.relationships)
        assert facts.capabilities[0].unresolved_boundaries
        assert all("may exist" in item for item in facts.capabilities[0].unresolved_boundaries)
        assert not any(
            "heading" in c.responsibility.lower() or "helper" in c.responsibility.lower()
            for c in facts.capabilities
        )
        assert all(r.status != "resolved" for r in facts.relationships if r.kind == "http_match")


def test_unknown_candidate_is_quarantined(indexed):
    _, db, package = indexed
    facts = build_repository_facts(db, package)
    raw = {
        "annotations": [
            {
                "candidate_id": "CAP_fake",
                "status": "annotated",
                "name": "Fake",
                "behavior": "Invented",
                "technical_explanation": "Invented",
                "limitations": [],
                "evidence_ids": [package.evidence[0].id],
            }
        ]
    }
    result, issues = validate_annotations(raw, package, facts, [c.id for c in facts.capabilities])
    assert not result
    assert any("unknown candidate" in item for item in issues)


def test_recorded_annotation_replay(indexed):
    name, db, package = indexed
    if name != "positive":
        return
    facts = build_repository_facts(db, package)
    expected = [c.id for c in facts.capabilities]
    replay = json.loads(
        (ROOT / "apps/api/tests/fixtures/v3_annotation_replay.json").read_text(encoding="utf-8")
    )
    assert set(expected) == {a["candidate_id"] for a in replay["correct"]["annotations"]}
    accepted, issues = validate_annotations(replay["correct"], package, facts, expected)
    assert set(accepted) == set(expected) and not issues

    accepted, issues = validate_annotations(replay["incorrect"], package, facts, expected)
    assert not accepted and any("credential-verification" in issue for issue in issues)
    accepted, issues = validate_annotations(replay["terra"], package, facts, expected)
    assert set(accepted) == set(expected) and not issues


def test_harness_experiment_tools(indexed, monkeypatch):
    if indexed[0] != "positive":
        return
    pytest.importorskip("pydantic_ai_harness")
    from types import SimpleNamespace

    from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart, ToolReturnPart
    from pydantic_ai.models.function import FunctionModel

    from app.intelligence import harness_experiment as experiment

    _, db, package = indexed
    facts = build_repository_facts(db, package)
    symbol = next(f for f in facts.facts if f.label == "notes" and f.symbol_id)
    calls = []

    def respond(messages, _info):
        calls.append(messages)
        if len(calls) == 1:
            return ModelResponse(
                parts=[
                    ToolCallPart("inspect_symbol", {"symbol_id": symbol.symbol_id}, "one"),
                    ToolCallPart("inspect_symbol", {"symbol_id": symbol.symbol_id}, "two"),
                    ToolCallPart("inspect_symbol", {"symbol_id": "../private"}, "three"),
                    ToolCallPart("expand_evidence", {"evidence_id": 5}, "four"),
                ]
            )
        returned = [
            part for msg in messages for part in msg.parts if isinstance(part, ToolReturnPart)
        ]
        assert any(
            "already ran with these exact arguments" in str(part.content) for part in returned
        )
        assert all(len(str(part.content)) <= 1600 for part in returned)
        return ModelResponse(parts=[TextPart("Done.")])

    monkeypatch.setattr(
        experiment,
        "provider_settings",
        lambda: SimpleNamespace(
            allow_source_sharing=True,
            v3_generation_provider="chatgpt",
            allow_chatgpt_source_sharing=True,
        ),
    )
    monkeypatch.setattr(experiment, "configured_v3_generator", object)

    def final(*args, compiled, **kwargs):
        assert all(e.version_id == package.version_id for e in compiled.evidence)
        assert all(e.repository_id == package.repository_id for e in compiled.evidence)
        assert all(e.path != "../private" for e in compiled.evidence)
        return {"status": "generated", "usage": {"requests": 1}}

    monkeypatch.setattr(experiment, "trace_feature", final)
    result = experiment.deep_walkthrough(
        db,
        package.repository_id,
        package.version_id,
        "login",
        model=FunctionModel(respond),
    )
    info = result["experiment"]
    assert info["requests"] == 2 and info["remaining_requests"] == 0
    assert info["tool_calls"] <= 5 and len(info["executed"]) == 1
    assert info["executed"][0]["argument"] == symbol.symbol_id


def test_harness_independent_index_tools(indexed, monkeypatch):
    if indexed[0] != "positive":
        return
    pytest.importorskip("pydantic_ai_harness")
    from types import SimpleNamespace

    from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart, ToolReturnPart
    from pydantic_ai.models.function import FunctionModel
    from sqlalchemy import select

    from app.intelligence import harness_experiment as experiment

    _, db, package = indexed
    symbol = db.scalar(
        select(GraphNode).where(
            GraphNode.version_id == package.version_id, GraphNode.label == "notes"
        )
    )
    calls = []

    def respond(messages, _info):
        calls.append(messages)
        if len(calls) == 1:
            return ModelResponse(
                parts=[
                    ToolCallPart("search_symbols", {"query": "notes"}, "one"),
                    ToolCallPart("search_source", {"query": "notes"}, "two"),
                    ToolCallPart("inspect_indexed_symbol", {"symbol_id": symbol.id}, "three"),
                    ToolCallPart("inspect_references", {"symbol_id": symbol.id}, "four"),
                    ToolCallPart(
                        "read_indexed_source",
                        {
                            "path": symbol.path,
                            "start_line": symbol.start_line,
                            "end_line": symbol.start_line,
                        },
                        "five",
                    ),
                ]
            )
        returned = [p for m in messages for p in m.parts if isinstance(p, ToolReturnPart)]
        assert len(returned) == 5
        assert any(symbol.id in str(p.content) for p in returned)
        assert all(len(str(p.content)) <= 1600 for p in returned)
        return ModelResponse(parts=[TextPart("Done.")])

    monkeypatch.setattr(
        experiment,
        "provider_settings",
        lambda: SimpleNamespace(
            allow_source_sharing=True,
            v3_generation_provider="chatgpt",
            allow_chatgpt_source_sharing=True,
        ),
    )
    monkeypatch.setattr(experiment, "configured_v3_generator", object)
    monkeypatch.setattr(
        experiment,
        "trace_feature",
        lambda *a, **kw: {"status": "generated", "usage": {"requests": 1}},
    )
    result = experiment.deep_walkthrough(
        db, package.repository_id, package.version_id, "login", model=FunctionModel(respond)
    )
    assert result["experiment"]["tool_calls"] == 5


def test_contextual_questions_use_compiler_evidence(indexed, monkeypatch):
    if indexed[0] != "positive":
        return
    from app.retrieval import routes
    from app.retrieval.search import SearchResult

    _, db, package = indexed
    monkeypatch.setattr(routes, "get_version", lambda *args: None)
    monkeypatch.setattr(routes, "configured_embedder", lambda: None)
    monkeypatch.setattr(routes, "configured_v3_generator", lambda: None)
    monkeypatch.setattr(
        routes, "search", lambda *args, **kwargs: SearchResult(mode="keyword", results=[])
    )
    seen = {}

    def answer(question, results, generator, *, diagnostics, version_id, director, depth):
        assert not director and depth is None
        assert version_id == package.version_id
        seen.update(question=question, results=results, diagnostics=diagnostics)
        return routes.Answer(mode="extractive", answer="", citations=[])

    monkeypatch.setattr(routes, "answer_question", answer)
    routes.ask_source(
        db,
        package.repository_id,
        package.version_id,
        routes.QuestionRequest(question="How does it work?", context="notes"),
    )
    assert seen["question"].startswith("About notes:")
    assert seen["results"] and seen["results"][0].symbol == "notes"
    assert seen["diagnostics"]["compiler"]["selected"]
    routes.ask_source(
        db,
        package.repository_id,
        package.version_id,
        routes.QuestionRequest(question="How does it work?", context="notes", path_prefix="other"),
    )
    assert not seen["results"] and seen["diagnostics"]["compiler"] is None


def test_harness_preserves_strict_provider_arguments():
    pytest.importorskip("pydantic_ai_harness")
    from app.intelligence.harness_experiment import StructuredExecution

    class Provider:
        last_model = "test-model"

        def generate_json_schema(self, instructions, payload, shape, **settings):
            assert instructions == "Original prompt"
            assert payload == {"evidence": ["E001"]}
            assert shape == schema()
            assert settings == {"reasoning_effort": "low", "max_completion_tokens": 1200}
            return {"annotations": []}

    run = StructuredExecution(Provider())
    assert run.generate_json_schema(
        "Original prompt",
        {"evidence": ["E001"]},
        schema(),
        reasoning_effort="low",
        max_completion_tokens=1200,
    ) == {"annotations": []}
    assert run.last_model == "test-model"


def test_cached_terra_revalidates_without_inference(indexed, monkeypatch):
    if indexed[0] != "positive":
        return
    from sqlalchemy import JSON, select

    from app.experience.models import Briefing
    from app.intelligence.project_knowledge import project_knowledge

    _, db, package = indexed
    monkeypatch.setattr(Briefing.__table__.c.document, "type", JSON())
    Briefing.__table__.create(db.connection())
    recorded = json.loads(
        (ROOT / "apps/api/tests/fixtures/v3_annotation_replay.json").read_text(encoding="utf-8")
    )["terra"]

    class Replay:
        def generate_json_schema(self, *args, **kwargs):
            return recorded

    fresh = project_knowledge(
        db, package.repository_id, package.version_id, annotate=True, generator=Replay()
    )
    assert fresh["generation_status"] == "generated"
    entry = db.scalar(select(Briefing).where(Briefing.key.like("v3p:%")))
    entry.document = {
        **entry.document,
        "status": "partial",
        "limitations": ["A security annotation lacked credential-verification evidence."],
    }
    db.flush()

    class Offline:
        def generate_json_schema(self, *args, **kwargs):
            pytest.fail("Revalidation attempted a provider request.")

    reopened = project_knowledge(
        db, package.repository_id, package.version_id, annotate=True, generator=Offline()
    )
    assert reopened["generation_status"] == "cached" and reopened["usage"]["requests"] == 0
    assert reopened["limitations"] == fresh["limitations"]
    assert all(item["annotation_status"] == "annotated" for item in reopened["data"]["features"])


def test_same_file_javascript_routes_use_named_handlers(indexed):
    _, db, previous = indexed
    source = (
        "import express from 'express'\n"
        "const app = express()\n"
        "app.get('/first', first)\n"
        "app.get('/second', second)\n"
        "app.get('/dynamic', choose())\n"
        "export function first() { return 1 }\n"
        "export function second() { return 2 }\n"
    )
    file = SnapshotFile(
        "routes.ts", Language.TYPESCRIPT, source, sha256(source.encode()).hexdigest()
    )
    version = previous.version_id
    graph = prepare_snapshot(Snapshot("test", "test", None, "a" * 40, (file,)))
    db.add(
        SourceFile(
            version_id=version,
            path=file.path,
            text=source,
            language=file.language.value,
            content_hash=file.content_hash,
        )
    )
    db.add_all(GraphNode(version_id=version, **asdict(node)) for node in graph.nodes)
    db.flush()
    facts = build_repository_facts(db, compile_project_context(db, previous.repository_id, version))
    labels = {item.symbol_id: item.label for item in facts.facts if item.kind == "symbol"}
    routes = {
        item.route: labels.get(item.symbol_id)
        for item in facts.facts
        if item.path == file.path and item.kind == "route"
    }
    assert routes == {"/first": "first", "/second": "second", "/dynamic": None}


def test_structural_entry_selection_preserves_routes_and_includes_screens():
    from types import SimpleNamespace

    from app.intelligence.repository_facts import _select_structural_entries

    entries = [
        (
            priority,
            SimpleNamespace(id=f"{priority}-{i}", path=f"{priority}/{i:03}", start_line=1),
            1,
        )
        for priority, count in ((0, 100), (1, 3), (2, 35))
        for i in range(count)
    ]
    selected = _select_structural_entries(entries)
    assert sum(item[0] == 0 for item in selected) >= 80
    assert sum(item[0] == 1 for item in selected) == 3
    assert sum(item[0] == 2 for item in selected) == 30
    assert len(selected) == 120


def test_structural_entry_selection_shares_screen_budget_across_directories():
    from types import SimpleNamespace

    from app.intelligence.repository_facts import _select_structural_entries

    entries = [
        (2, SimpleNamespace(id=f"{folder}-{i}", path=f"{folder}/screen{i}.tsx", start_line=1), 1)
        for folder in ("citizen", "officer", "shared")
        for i in range(20)
    ]
    selected = _select_structural_entries(entries)[:30]
    assert len(selected) == 30
    assert {item[1].path.split("/")[0] for item in selected} == {"citizen", "officer", "shared"}
    assert sum(item[1].path.startswith("officer/") for item in selected) == 10


def test_form_action_relationships_are_attached_to_components():
    engine = create_engine("sqlite://")
    for model in (RepositoryVersion, SourceFile, GraphNode, GraphEdge):
        model.__table__.create(engine)
    repo, version = uuid4(), uuid4()
    sources = {
        "app/actions.ts": (
            "'use server'\n"
            "export async function createNote(title: string) {\n"
            "  return { title }\n"
            "}\n"
        ),
        "app/page.tsx": (
            "'use client'\n"
            "import { createNote } from './actions'\n"
            "export function NoteForm() {\n"
            "  return (\n"
            "    <form onSubmit={async () => { await createNote('hello') }}>\n"
            "      <button type='submit'>Save</button>\n"
            "    </form>\n"
            "  )\n"
            "}\n"
        ),
    }
    files = tuple(
        SnapshotFile(
            path,
            Language.TSX if path.endswith(".tsx") else Language.TYPESCRIPT,
            source,
            sha256(source.encode()).hexdigest(),
        )
        for path, source in sources.items()
    )
    projection = prepare_snapshot(Snapshot("local:test", "test", None, "a" * 40, files))
    with Session(engine) as db:
        db.add(
            RepositoryVersion(
                id=version, repository_id=repo, commit_sha="a" * 40, published_at=datetime.now(UTC)
            )
        )
        for item in files:
            db.add(
                SourceFile(
                    version_id=version,
                    path=item.path,
                    language=item.language.value,
                    content_hash=item.content_hash,
                    text=item.text,
                )
            )
        db.add_all(GraphNode(version_id=version, **asdict(n)) for n in projection.nodes)
        db.add_all(GraphEdge(version_id=version, **asdict(e)) for e in projection.edges)
        db.flush()
        facts = build_repository_facts(db, compile_project_context(db, repo, version))
        form_rels = [r for r in facts.relationships if r.kind == "form_action"]
        assert len(form_rels) == 1
        form_rel_id = form_rels[0].id
        owners = [c for c in facts.components if form_rel_id in c.relationship_ids]
        assert len(owners) >= 1
        assert any("app/page.tsx" in c.member_files for c in owners)
