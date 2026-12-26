import asyncio
import os
from contextlib import nullcontext
from datetime import timedelta
from random import Random
from textwrap import dedent
from uuid import uuid4

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.orm import sessionmaker
from sqlalchemy.schema import CreateSchema, DropSchema

from app.architecture.models import GraphEdge, GraphNode
from app.assessments.generation import (
    CONCEPT_CATEGORIES,
    Draft,
    graph_comprehension_drafts,
    python_drafts,
    source_drafts,
)
from app.assessments.models import (
    Assessment,
    AssessmentAttempt,
    AssessmentConcept,
    EvaluationResult,
)
from app.assessments.routes import AssessmentRequest, create_assessment, router
from app.core.database import Base, get_engine
from app.learning.models import Concept, ConceptEvidence, ConceptPrerequisite
from app.learning.taxonomy import TAXONOMY
from app.mastery.models import ConceptMastery
from app.mastery.scheduling import remove_repository_history, review_interval
from app.repositories.models import Repository, RepositoryVersion, SourceFile, Workspace


def test_safe_arithmetic_uses_source_and_declines_function_calls() -> None:
    source = SourceFile(
        path="mathlib.py",
        text="def calculate(n):\n    return 2 * n - 1\n",
    )
    prediction = python_drafts(source, "predict", "easy")[0]
    assert prediction.expected == "5"
    assert (prediction.start_line, prediction.end_line) == (2, 2)
    assert python_drafts(source, "debug", "easy")[0].expected == "-"
    source.text = "def unsafe(n):\n    return lookup(n) + 1\n"
    assert python_drafts(source, "predict", "easy") == []


def test_intervals_reward_unassisted_success_and_reset_on_error() -> None:
    assert review_interval(True, 0, 1) == (2, timedelta(days=3))
    assert review_interval(True, 2, 3) == (3, timedelta(days=1))
    assert review_interval(False, 0, 3) == (0, timedelta(days=1))
    assert review_interval(True, 0, 20) == (21, timedelta(days=30))


def test_javascript_explain_and_defend_use_function_syntax() -> None:
    source = SourceFile(
        path="request.ts",
        language="typescript",
        text="const query = async (id: string) => fetch(id);",
    )
    explained = source_drafts(source, "explain", "easy")[0]
    assert explained.concept_id == "async"
    assert explained.expected.startswith("A Promise")
    assert source_drafts(source, "defend", "easy")[0].concept_id == "async"


@pytest.fixture
def practice(monkeypatch):
    engine = get_engine()
    schema = f"test_practice_{uuid4().hex}"
    isolated = engine.execution_options(schema_translate_map={None: schema})
    tables = [
        Workspace,
        Repository,
        RepositoryVersion,
        SourceFile,
        GraphNode,
        GraphEdge,
        Concept,
        ConceptEvidence,
        ConceptPrerequisite,
        Assessment,
        AssessmentConcept,
        AssessmentAttempt,
        EvaluationResult,
        ConceptMastery,
    ]
    factory = sessionmaker(isolated, expire_on_commit=False)
    with engine.begin() as connection:
        connection.execute(CreateSchema(schema))
    try:
        Base.metadata.create_all(isolated, tables=[model.__table__ for model in tables])
        with factory.begin() as session:
            workspace = Workspace(slug="local")
            concept = Concept(
                id="functions",
                name="Functions",
                category="Programming",
                description="Group callable behavior.",
            )
            session.add_all([workspace, concept])
            session.flush()
            repo = Repository(
                workspace_id=workspace.id,
                source_kind="github",
                source_key="github:example/practice",
                name="practice",
            )
            session.add(repo)
            session.flush()
            from datetime import UTC, datetime

            version = RepositoryVersion(
                repository_id=repo.id,
                commit_sha="a" * 40,
                branch="main",
                published_at=datetime.now(UTC),
            )
            session.add(version)
            session.flush()
            session.add_all(
                [
                    SourceFile(
                        version_id=version.id,
                        path="mathlib.py",
                        language="python",
                        content_hash="b" * 64,
                        text="def add(n, *, step=1):\n    return n + step\n",
                    ),
                    ConceptEvidence(
                        version_id=version.id,
                        concept_id=concept.id,
                        path="mathlib.py",
                        start_line=1,
                        end_line=2,
                        explanation="Function definition.",
                        detection_method="static",
                        confidence="verified",
                    ),
                ]
            )
            version_id = version.id
        monkeypatch.setattr("app.assessments.routes.get_session_factory", lambda: factory)
        app = FastAPI()
        app.include_router(router)
        yield app, version_id, factory
    finally:
        with engine.begin() as connection:
            connection.execute(DropSchema(schema, cascade=True))


@pytest.mark.skipif(not os.getenv("UNDERSTOOD_TEST_DATABASE"), reason="Requires PostgreSQL.")
def test_assessment_lifecycle_is_grounded_versioned_and_idempotent(practice) -> None:
    app, version_id, factory = practice

    async def scenario() -> None:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://localhost"
        ) as client:
            await _exercise(client, version_id)

    asyncio.run(scenario())
    with factory.begin() as session:
        version = session.get(RepositoryVersion, version_id)
        repo = session.get(Repository, version.repository_id)
        remove_repository_history(session, repo)
        assert session.get(ConceptMastery, (repo.workspace_id, "functions")) is None


@pytest.mark.skipif(not os.getenv("UNDERSTOOD_TEST_DATABASE"), reason="Requires PostgreSQL.")
def test_module_quiz_excludes_every_dependency_across_large_graphs(practice) -> None:
    _, version_id, factory = practice
    dependencies = {f"dep{i}": f"lib/{i}.py" for i in range(201)}
    sources = {"main": "main.py", "worker": "worker.py"}
    paths = {**dependencies, **sources, "x": "x.py", "y": "y.py"}
    with factory.begin() as session:
        session.add_all(
            GraphNode(
                version_id=version_id,
                id=key,
                kind="module",
                label=key,
                path=path,
                provenance="static",
            )
            for key, path in paths.items()
        )
        session.flush()
        session.add_all(
            GraphEdge(
                version_id=version_id,
                id=f"{src}-{target}",
                source=src,
                target=target,
                kind=("imports", "calls", "reexports")[line % 3],
                path=path,
                start_line=line,
                end_line=line,
                provenance="static",
            )
            for src, path in sources.items()
            for line, target in enumerate(dependencies, 1)
        )

    for path in (None, *sources.values()):
        request = AssessmentRequest(
            version_id=version_id, category="explain", concept_id="modules", path=path
        )
        with factory() as session:
            question = create_assessment(request, session)
        source = question.evidence[0].path
        assert source in sources.values() and (path is None or source == path)
        labels = {choice.label for choice in question.choices}
        assert len(labels.intersection(dependencies.values())) == 1
        assert labels.difference(dependencies.values()) == {*sources.values(), "x.py", "y.py"} - {
            source
        }


async def _exercise(client, version_id) -> None:
    for category in ("explain", "debug", "defend"):
        result = await client.post(
            "/api/v1/assessments",
            json={
                "version_id": str(version_id),
                "category": category,
                "path": "mathlib.py",
                "concept_id": "functions",
            },
        )
        assert result.status_code == 201, result.text
        assert result.json()["concept_ids"] == ["functions"]

    created = await client.post(
        "/api/v1/assessments",
        json={
            "version_id": str(version_id),
            "category": "predict",
            "concept_id": "functions",
        },
    )
    assert created.status_code == 201, created.text
    assessment = created.json()
    assert {"answer", "rubric", "hints", "explanation"}.isdisjoint(assessment)
    assert assessment["evidence"] == [{"path": "mathlib.py", "start_line": 2, "end_line": 2}]
    path = f"/api/v1/assessments/{assessment['id']}"
    hint = await client.post(f"{path}/hints")
    assert hint.json()["index"] == 1
    choice = next(option for option in assessment["choices"] if option["label"] == "5")
    answer = {"answer": choice["id"], "idempotency_key": str(uuid4())}
    result = await client.post(f"{path}/attempts", json=answer)
    assert result.status_code == 200, result.text
    evaluation = result.json()
    assert evaluation["correct"] is True
    assert evaluation["hints_used"] == 1
    assert evaluation["evidence"] == assessment["evidence"]
    assert evaluation["expected_answer"] == "5"
    assert (await client.post(f"{path}/attempts", json=answer)).json() == evaluation
    saved = await client.get(f"/api/v1/attempts/{evaluation['attempt_id']}/evaluation")
    assert saved.json() == evaluation
    assert len((await client.get("/api/v1/progress")).json()["items"]) == 1
    review = (await client.get("/api/v1/reviews")).json()["items"][0]
    assert review["concept_id"] == "functions"
    assert review["attempts"] == review["successes"] == 1


def _assert_valid_draft(draft: Draft, text: str) -> None:
    line_count = max(1, len(text.splitlines()))
    assert 1 <= draft.start_line <= draft.end_line <= line_count
    choices, answer = draft.numbered_choices(Random(0))
    assert len(choices) == 4
    assert len({choice["label"] for choice in choices}) == 4
    assert any(choice["id"] == answer and choice["label"] == draft.expected for choice in choices)
    assert draft.explanation.strip()
    assert draft.hints


def test_taxonomy_concepts_are_all_registered_for_assessments() -> None:
    taxonomy_ids = {topic.id for topic in TAXONOMY}
    assert set(CONCEPT_CATEGORIES) == taxonomy_ids
    assert CONCEPT_CATEGORIES["functions"] == {"explain", "defend", "predict", "debug"}
    for concept_id in taxonomy_ids - {"functions"}:
        assert CONCEPT_CATEGORIES[concept_id] == {"explain", "defend"}


def test_python_generates_grounded_explain_and_defend_across_indexed_concepts() -> None:
    text = dedent(
        """
        from pathlib import Path
        from fastapi import Depends, FastAPI

        app = FastAPI()
        count: int = 0


        class BaseWorker:
            def __init__(self, name: str) -> None:
                self.name = name


        class Worker(BaseWorker):
            def run(self):
                return self.name


        def logged(fn):
            return fn


        @logged
        def stream(items: list[int]):
            filtered = [item for item in items if item > 0]
            with open("out.txt") as handle:
                try:
                    for item in filtered:
                        yield item
                except ValueError:
                    return


        def make_adder(offset: int):
            def add(value: int) -> int:
                return value + offset

            return add


        async def fetch_data(client):
            return await client.get()


        def get_db():
            return object()


        @app.get("/items")
        async def list_items(db=Depends(get_db)):
            return db
        """
    ).lstrip()
    source = SourceFile(path="service.py", language="python", text=text)
    expected_concepts = {
        "functions",
        "modules",
        "classes",
        "async",
        "closures",
        "exceptions",
        "type-annotations",
        "inheritance",
        "comprehensions",
        "context-managers",
        "generators",
        "decorators",
        "http-routing",
        "dependency-injection",
    }
    for category in ("explain", "defend"):
        drafts = source_drafts(source, category, "medium")
        found = {draft.concept_id for draft in drafts}
        assert expected_concepts.issubset(found), (category, expected_concepts - found)
        for draft in drafts:
            _assert_valid_draft(draft, text)


def test_js_ts_tsx_generate_grounded_explain_and_defend_across_indexed_concepts() -> None:
    ts_text = dedent(
        """
        import { fetchUser } from "./api";

        export interface User {
          id: string;
        }

        class BaseService {
          constructor(public name: string) {}
        }

        export class UserService extends BaseService {
          async load(id: string): Promise<User> {
            try {
              return await fetchUser(id);
            } catch (err) {
              throw err;
            }
          }
        }

        function* ids() {
          yield 1;
        }

        function makeCounter(step: number) {
          return (value: number) => value + step;
        }

        app.post("/users", (req, res) => res.json({ ok: true }));
        """
    ).lstrip()
    tsx_text = dedent(
        """
        import React, { useEffect, useState } from "react";

        export function Panel() {
          const [open, setOpen] = useState(false);
          useEffect(() => {
            document.title = open ? "Open" : "Closed";
          }, [open]);
          return (
            <Card>
              <ActionButton onClick={() => setOpen(!open)}>Toggle</ActionButton>
            </Card>
          );
        }
        """
    ).lstrip()
    ts_source = SourceFile(path="users.ts", language="typescript", text=ts_text)
    tsx_source = SourceFile(path="Panel.tsx", language="tsx", text=tsx_text)
    expected_ts = {
        "functions",
        "modules",
        "classes",
        "async",
        "closures",
        "exceptions",
        "type-annotations",
        "inheritance",
        "generators",
        "http-routing",
    }
    expected_tsx = {"component-composition", "state-management", "react-effects"}
    for category in ("explain", "defend"):
        ts_drafts = source_drafts(ts_source, category, "medium")
        assert expected_ts.issubset({draft.concept_id for draft in ts_drafts})
        for draft in ts_drafts:
            _assert_valid_draft(draft, ts_text)

        tsx_drafts = source_drafts(tsx_source, category, "medium")
        assert expected_tsx.issubset({draft.concept_id for draft in tsx_drafts})
        for draft in tsx_drafts:
            _assert_valid_draft(draft, tsx_text)


def test_manifest_files_generate_dependency_management_questions() -> None:
    pkg_text = '{\n  "name": "web",\n  "dependencies": {\n    "react": "^19.0.0"\n  }\n}\n'
    pyproject_text = '[project]\nname = "api"\ndependencies = ["fastapi>=0.115"]\n'
    for path, language, text, expected_pkg in (
        ("package.json", "json", pkg_text, "react"),
        ("pyproject.toml", "toml", pyproject_text, "fastapi"),
    ):
        source = SourceFile(path=path, language=language, text=text)
        explained = source_drafts(source, "explain", "easy")
        assert len(explained) == 1
        assert explained[0].concept_id == "dependency-management"
        assert explained[0].expected == expected_pkg
        _assert_valid_draft(explained[0], text)

        defended = source_drafts(source, "defend", "medium")
        assert len(defended) == 1
        assert defended[0].concept_id == "dependency-management"
        _assert_valid_draft(defended[0], text)

        assert source_drafts(source, "predict", "easy") == []
        assert source_drafts(source, "debug", "easy") == []


def test_js_ts_predict_and_debug_handle_safe_arithmetic_and_decline_unsafe() -> None:
    ts_safe = SourceFile(
        path="calc.ts",
        language="typescript",
        text="export function calculate(n: number): number {\n  return 2 * n - 1;\n}\n",
    )
    assert source_drafts(ts_safe, "predict", "easy")[0].expected == "5"
    assert source_drafts(ts_safe, "predict", "medium")[0].expected == "-15"
    assert source_drafts(ts_safe, "predict", "hard")[0].expected == "33"
    debug_draft = source_drafts(ts_safe, "debug", "easy")[0]
    assert debug_draft.expected == "-"
    assert debug_draft.difficulty == "easy"
    _assert_valid_draft(debug_draft, ts_safe.text)

    js_unsafe = SourceFile(
        path="api.js",
        language="javascript",
        text="const load = (id) => fetch(id) + 1;\nconst asyncAdd = async (a, b) => a + b;\n",
    )
    assert source_drafts(js_unsafe, "predict", "easy") == []
    assert source_drafts(js_unsafe, "debug", "easy") == []


def test_graph_comprehension_respects_category_and_never_handles_predict_or_debug() -> None:
    edges = [("src/index.ts", "src/runner.ts", "imports", 1)]
    paths = [
        "src/index.ts",
        "src/runner.ts",
        "src/types.ts",
        "src/errors.ts",
        "src/utils.ts",
    ]

    explain_drafts = graph_comprehension_drafts(edges, paths, "explain", "easy")
    assert len(explain_drafts) == 1
    assert explain_drafts[0][1].difficulty == "easy"
    assert explain_drafts[0][1].concept_id == "modules"

    defend_drafts = graph_comprehension_drafts(edges, paths, "defend", "hard")
    assert len(defend_drafts) == 1
    assert defend_drafts[0][1].difficulty == "hard"
    assert defend_drafts[0][1].concept_id == "modules"

    assert graph_comprehension_drafts(edges, paths, "predict", "easy") == []
    assert graph_comprehension_drafts(edges, paths, "debug", "easy") == []


def test_difficulty_ordering_prioritizes_requested_difficulty() -> None:
    text = dedent(
        """
        def noop():
            pass


        def greet(name, *, excited=False):
            return name
        """
    ).lstrip()
    source = SourceFile(path="diff.py", language="python", text=text)
    easy_first = source_drafts(source, "explain", "easy")[0]
    medium_first = source_drafts(source, "explain", "medium")[0]
    assert easy_first.difficulty == "easy"
    assert medium_first.difficulty == "medium"


class _FakeResult:
    def __init__(self, rows):
        self._rows = list(rows)

    def __iter__(self):
        return iter(self._rows)

    def one_or_none(self):
        return self._rows[0] if self._rows else None

    def all(self):
        return list(self._rows)


class _FakeSession:
    def __init__(self, version_id, sources, evidence=(), graph_nodes=(), graph_edges=()):
        self.version_id = version_id
        self.workspace_id = uuid4()
        self.sources = list(sources)
        self.evidence = list(evidence)
        self.graph_nodes = list(graph_nodes)
        self.graph_edges = list(graph_edges)
        self.added = []
        self.concepts = {
            topic.id: Concept(
                id=topic.id,
                name=topic.name,
                category=topic.category,
                description=topic.description,
            )
            for topic in TAXONOMY
        }

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def begin(self):
        return nullcontext()

    def add(self, obj):
        self.added.append(obj)

    def flush(self):
        return None

    def get(self, model, key):
        if model is Concept:
            return self.concepts.get(key)
        return None

    def execute(self, stmt):
        entities = [col.get("entity") for col in stmt.column_descriptions]
        if RepositoryVersion in entities:
            return _FakeResult([(RepositoryVersion(id=self.version_id), self.workspace_id)])
        if GraphNode in entities:
            return _FakeResult(self.graph_nodes)
        if GraphEdge in entities:
            return _FakeResult(self.graph_edges)
        return _FakeResult([])

    def scalars(self, stmt):
        entity = stmt.column_descriptions[0].get("entity")
        if entity is SourceFile:
            matched = list(self.sources)
            params = stmt.compile().params
            manifest_values = {
                "package.json",
                "/package.json",
                "pyproject.toml",
                "/pyproject.toml",
            }
            path_param = next(
                (
                    v
                    for k, v in params.items()
                    if k.startswith("path") and isinstance(v, str) and v not in manifest_values
                ),
                None,
            )
            if path_param is not None:
                matched = [s for s in matched if s.path == path_param]
            concept_param = next(
                (v for k, v in params.items() if k.startswith("concept_id")),
                None,
            )
            if concept_param is not None:
                ev_paths = {p for cid, p in self.evidence if cid == concept_param}
                matched = [s for s in matched if s.path in ev_paths]
            matched = [
                s
                for s in matched
                if s.language in {"python", "javascript", "typescript", "jsx", "tsx"}
                or s.path.endswith("package.json")
                or s.path.endswith("pyproject.toml")
            ]
            return _FakeResult(matched)
        if entity is ConceptMastery:
            return _FakeResult([])
        return _FakeResult([])

    def scalar(self, stmt):
        entity = stmt.column_descriptions[0].get("entity")
        params = stmt.compile().params
        if entity is SourceFile:
            path_param = next(
                (v for k, v in params.items() if k.startswith("path") and isinstance(v, str)),
                None,
            )
            return next((s for s in self.sources if s.path == path_param), None)
        if "concept_evidence" in str(stmt):
            cid = next((v for k, v in params.items() if k.startswith("concept_id")), None)
            path_param = next(
                (v for k, v in params.items() if k.startswith("path") and isinstance(v, str)),
                None,
            )
            for ev_cid, ev_path in self.evidence:
                if ev_cid == cid and (path_param is None or ev_path == path_param):
                    return uuid4()
            return None
        return None


def test_routes_no_predict_debug_fallback_and_report_unsupported(monkeypatch) -> None:
    version_id = uuid4()
    sources = [
        SourceFile(
            path="src/index.ts",
            language="typescript",
            text="import { run } from './runner';\nexport const go = () => run();\n",
        ),
        SourceFile(path="README.md", language="markdown", text="# Demo\n"),
        SourceFile(
            path="package.json",
            language="json",
            text='{\n  "dependencies": {\n    "react": "^19.0.0"\n  }\n}\n',
        ),
    ]
    evidence = [
        ("modules", "src/index.ts"),
        ("dependency-management", "package.json"),
    ]
    graph_nodes = [
        ("n1", "src/index.ts"),
        ("n2", "src/runner.ts"),
        ("n3", "src/types.ts"),
        ("n4", "src/errors.ts"),
    ]
    graph_edges = [("n1", "n2", "imports", 1)]

    monkeypatch.setattr(
        "app.assessments.routes.get_session_factory",
        lambda: lambda: _FakeSession(version_id, sources, evidence, graph_nodes, graph_edges),
    )
    app = FastAPI()
    app.include_router(router)

    async def scenario() -> None:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://localhost"
        ) as client:
            span = {
                "version_id": str(version_id),
                "category": "explain",
                "path": "package.json",
                "start_line": 1,
                "end_line": 5,
            }
            res = await client.post("/api/v1/assessments", json=span)
            assert res.status_code == 201, res.text
            assert res.json()["evidence"][0]["path"] == span["path"]
            for invalid in (
                {"start_line": 6},
                {"path": None},
                {"end_line": None},
                {"start_line": 50, "end_line": 51},
                {"path": "src/index.ts", "start_line": 50, "end_line": 51},
            ):
                res = await client.post("/api/v1/assessments", json=span | invalid)
                assert res.status_code == 422, res.text

            # 1. Unsupported predict/debug must NOT silently fall back to modules.
            for category in ("predict", "debug"):
                res = await client.post(
                    "/api/v1/assessments",
                    json={"version_id": str(version_id), "category": category},
                )
                assert res.status_code == 422, res.text
                detail = res.json()["detail"]
                assert category in detail
                assert "explain" in detail and "defend" in detail

            # 2. Unsupported (category, concept_id) reports supported categories clearly.
            res = await client.post(
                "/api/v1/assessments",
                json={
                    "version_id": str(version_id),
                    "category": "predict",
                    "concept_id": "exceptions",
                },
            )
            assert res.status_code == 422
            assert "not supported for concept 'exceptions'" in res.json()["detail"]
            assert "defend, explain" in res.json()["detail"]

            # 3. Unsupported language path reports language accurately.
            res = await client.post(
                "/api/v1/assessments",
                json={
                    "version_id": str(version_id),
                    "category": "explain",
                    "path": "README.md",
                },
            )
            assert res.status_code == 422
            assert "Language 'markdown' in 'README.md' is not supported" in res.json()["detail"]

            # 4. Missing path reports path not found.
            res = await client.post(
                "/api/v1/assessments",
                json={
                    "version_id": str(version_id),
                    "category": "explain",
                    "path": "missing.py",
                },
            )
            assert res.status_code == 422
            assert "Path 'missing.py' was not found" in res.json()["detail"]

            # 5. Manifest file supports dependency-management assessments and stores
            # actual draft difficulty rather than echoing an unmatched requested difficulty.
            res = await client.post(
                "/api/v1/assessments",
                json={
                    "version_id": str(version_id),
                    "category": "explain",
                    "difficulty": "hard",
                    "concept_id": "dependency-management",
                },
            )
            assert res.status_code == 201, res.text
            assert res.json()["concept_ids"] == ["dependency-management"]
            assert res.json()["evidence"][0]["path"] == "package.json"
            assert res.json()["difficulty"] == "easy"

    asyncio.run(scenario())


def test_http_routing_rejects_http_clients_and_mock_patch() -> None:
    js_client = SourceFile(
        path="client.ts",
        language="typescript",
        text=(
            "axios.get('/api/users');\n"
            "client.post('/api/users', { name: 'a' });\n"
            "apiClient.delete('/api/users/1', { headers: {} });\n"
        ),
    )
    assert source_drafts(js_client, "explain", "easy", concept_id="http-routing") == []
    assert source_drafts(js_client, "defend", "medium", concept_id="http-routing") == []

    py_mock = SourceFile(
        path="test_db.py",
        language="python",
        text=(
            "from unittest import mock\n"
            "@mock.patch('app.db.connect')\n"
            "def test_connect(patched):\n"
            "    return patched\n"
        ),
    )
    assert source_drafts(py_mock, "explain", "easy", concept_id="http-routing") == []
    assert source_drafts(py_mock, "defend", "medium", concept_id="http-routing") == []


def test_closures_exclude_python_super_class_and_js_block_shadowing() -> None:
    py_super = SourceFile(
        path="sub.py",
        language="python",
        text=(
            "class Base:\n"
            "    def run(self):\n"
            "        return 1\n"
            "class Child(Base):\n"
            "    def run(self):\n"
            "        return super().run()\n"
        ),
    )
    assert source_drafts(py_super, "explain", "medium", concept_id="closures") == []
    assert source_drafts(py_super, "defend", "hard", concept_id="closures") == []

    js_shadow = SourceFile(
        path="shadow.js",
        language="javascript",
        text=(
            "function outer(x) {\n"
            "  return () => {\n"
            "    if (true) {\n"
            "      const x = 1;\n"
            "      return x;\n"
            "    }\n"
            "  };\n"
            "}\n"
        ),
    )
    assert source_drafts(js_shadow, "explain", "medium", concept_id="closures") == []
    assert source_drafts(js_shadow, "defend", "hard", concept_id="closures") == []


def test_try_finally_without_handler_and_exception_tuples() -> None:
    py_finally = SourceFile(
        path="cleanup.py",
        language="python",
        text="def f():\n    try:\n        work()\n    finally:\n        cleanup()\n",
    )
    py_defend = source_drafts(py_finally, "defend", "medium", concept_id="exceptions")
    assert len(py_defend) == 1
    assert "finally" in py_defend[0].prompt
    assert "broad exception handler" not in py_defend[0].prompt

    js_finally = SourceFile(
        path="cleanup.js",
        language="javascript",
        text="function f() {\n  try {\n    work();\n  } finally {\n    cleanup();\n  }\n}\n",
    )
    js_defend = source_drafts(js_finally, "defend", "medium", concept_id="exceptions")
    assert len(js_defend) == 1
    assert "finally" in js_defend[0].prompt
    assert "catching errors" not in js_defend[0].prompt

    py_tuple_broad = SourceFile(
        path="broad.py",
        language="python",
        text="try:\n    work()\nexcept (ValueError, Exception):\n    pass\n",
    )
    broad_draft = source_drafts(py_tuple_broad, "defend", "hard", concept_id="exceptions")
    assert len(broad_draft) == 1
    assert "broad exception handler" in broad_draft[0].prompt

    py_trystar = SourceFile(
        path="group.py",
        language="python",
        text="try:\n    work()\nexcept* ValueError:\n    pass\n",
    )
    assert source_drafts(py_trystar, "explain", "easy", concept_id="exceptions") == []


def test_concept_filter_prevents_per_file_cap_starvation() -> None:
    filler = "\n".join(
        f"import mod{i}\nclass C{i}(Base):\n    x: int = {i}\n"
        f"def fn{i}(a: int) -> int:\n    return a\n"
        for i in range(15)
    )
    tail = "\ndef outer(secret):\n    def inner():\n        return secret\n    return inner\n"
    source = SourceFile(path="big.py", language="python", text=filler + tail)
    drafts = source_drafts(source, "explain", "medium", concept_id="closures")
    assert len(drafts) == 1
    assert drafts[0].concept_id == "closures"
    assert "secret" in drafts[0].prompt


def test_debug_arithmetic_precedence_unambiguous_and_typed_strings() -> None:
    py_prec = SourceFile(
        path="prec.py",
        language="python",
        text="def f(a, b):\n    return a - b + 0\n",
    )
    assert source_drafts(py_prec, "debug", "easy") == []

    py_ambig = SourceFile(
        path="ambig.py",
        language="python",
        text="def g(n):\n    return n * 1\n",
    )
    assert source_drafts(py_ambig, "debug", "easy") == []

    js_prec = SourceFile(
        path="prec.js",
        language="javascript",
        text="const f = (a, b) => a - b + 0;\n",
    )
    assert source_drafts(js_prec, "debug", "easy") == []

    ts_string = SourceFile(
        path="concat.ts",
        language="typescript",
        text="export function concat(a: string, b: string): string {\n  return a + b;\n}\n",
    )
    assert source_drafts(ts_string, "predict", "easy") == []
    assert source_drafts(ts_string, "debug", "easy") == []


def test_manifest_recursion_error_and_exact_dependency_line() -> None:
    deep_json = SourceFile(path="package.json", language="json", text="[" * 2000 + "]" * 2000)
    assert source_drafts(deep_json, "explain", "easy") == []

    pkg = SourceFile(
        path="package.json",
        language="json",
        text=(
            "{\n"
            '  "name": "react-app",\n'
            '  "version": "1.0.0",\n'
            '  "dependencies": {\n'
            '    "react": "^19.0.0"\n'
            "  }\n"
            "}\n"
        ),
    )
    drafts = source_drafts(pkg, "explain", "easy")
    assert len(drafts) == 1
    assert drafts[0].start_line == 5


def test_grounded_edge_cases_across_languages() -> None:
    # Dotted import binds top-level package `os`.
    dotted = SourceFile(path="paths.py", language="python", text="import os.path\n")
    mod_draft = source_drafts(dotted, "explain", "easy", concept_id="modules")[0]
    assert "`os`" in mod_draft.expected
    assert "`os.path`" not in mod_draft.expected

    # TS abstract class & anonymous class expression avoid false `new` phrasing.
    ts_abs = SourceFile(
        path="abs.ts",
        language="typescript",
        text="export abstract class Base {\n  constructor() {}\n}\n",
    )
    abs_draft = source_drafts(ts_abs, "explain", "medium", concept_id="classes")[0]
    assert "cannot be instantiated directly" in abs_draft.expected
    assert "new Base" not in abs_draft.prompt

    js_anon = SourceFile(
        path="anon.js",
        language="javascript",
        text="export default class {\n  constructor() {}\n};\n",
    )
    anon_draft = source_drafts(js_anon, "explain", "easy", concept_id="classes")[0]
    assert "new this class" not in anon_draft.prompt

    # useEffect with identifier dependency array does not falsely claim missing deps.
    eff = SourceFile(
        path="eff.tsx",
        language="tsx",
        text="useEffect(() => { run(); }, myDeps);\n",
    )
    assert source_drafts(eff, "explain", "medium", concept_id="react-effects") == []

    # Async generator describes AsyncGenerator / for await...of.
    agen = SourceFile(
        path="agen.ts",
        language="typescript",
        text="async function* stream() {\n  yield 1;\n}\n",
    )
    agen_draft = source_drafts(agen, "explain", "medium", concept_id="generators")[0]
    assert "for await...of" in agen_draft.expected

    # Pure intrinsic HTML JSX is not treated as custom component composition.
    intrinsic = SourceFile(
        path="div.tsx",
        language="tsx",
        text="export const Box = () => <div><span>hi</span></div>;\n",
    )
    assert source_drafts(intrinsic, "explain", "easy", concept_id="component-composition") == []

    # Empty Depends() does not fabricate Depends(the declared provider).
    empty_di = SourceFile(
        path="di.py",
        language="python",
        text="def route(svc: Service = Depends()):\n    return svc\n",
    )
    di_draft = source_drafts(empty_di, "explain", "medium", concept_id="dependency-injection")[0]
    assert "`Depends()`" in di_draft.prompt
    assert "Depends(the declared provider)" not in di_draft.prompt

    # Annotated function with return statement still emits type-annotations.
    annotated = SourceFile(
        path="typed.py",
        language="python",
        text="def echo(x: int) -> int:\n    return x\n",
    )
    type_drafts = source_drafts(annotated, "explain", "easy", concept_id="type-annotations")
    assert len(type_drafts) >= 1

    # Overly long interpolated snippet is declined.
    long_type = "dict[str, tuple[int, str, float, bool, list[bytes], set[str]]]"
    long_src = SourceFile(
        path="long.py",
        language="python",
        text=f"def huge() -> {long_type}:\n    return {{}}\n",
    )
    assert source_drafts(long_src, "explain", "easy", concept_id="type-annotations") == []


def test_python_arithmetic_rejects_non_int_annotations_and_accepts_int() -> None:
    py_str = SourceFile(
        path="strings.py",
        language="python",
        text="def concat(a: str, b: str) -> str:\n    return a + b\n",
    )
    assert source_drafts(py_str, "predict", "easy") == []
    assert source_drafts(py_str, "debug", "easy") == []

    py_float = SourceFile(
        path="floats.py",
        language="python",
        text="def scale(x: float) -> float:\n    return x * 2\n",
    )
    assert source_drafts(py_float, "predict", "easy") == []
    assert source_drafts(py_float, "debug", "easy") == []

    py_int = SourceFile(
        path="ints.py",
        language="python",
        text="def calc(n: int) -> int:\n    return 2 * n - 1\n",
    )
    assert source_drafts(py_int, "predict", "easy")[0].expected == "5"
    assert source_drafts(py_int, "debug", "easy")[0].expected == "-"


def test_js_closure_excludes_destructuring_shadowing_and_python_synthetic_scopes() -> None:
    js_destruct = SourceFile(
        path="destruct.js",
        language="javascript",
        text=(
            "function outer(x, y) {\n"
            "  const f1 = (obj) => { const { x } = obj; return x; };\n"
            "  const f2 = (obj) => { const { a: y } = obj; return y; };\n"
            "  const f3 = ({ x }) => x;\n"
            "  return [f1, f2, f3];\n"
            "}\n"
        ),
    )
    assert source_drafts(js_destruct, "explain", "medium", concept_id="closures") == []
    assert source_drafts(js_destruct, "defend", "hard", concept_id="closures") == []

    py_synth = SourceFile(
        path="synth.py",
        language="python",
        text=(
            "def outer(offset, items):\n"
            "    gen = (item + offset for item in items)\n"
            "    fn = lambda v: v + offset\n"
            "    return gen, fn\n"
        ),
    )
    assert source_drafts(py_synth, "explain", "medium", concept_id="closures") == []
    assert source_drafts(py_synth, "defend", "hard", concept_id="closures") == []


def test_router_aliases_long_decorators_and_single_line_manifest() -> None:
    js_routes = SourceFile(
        path="routes.ts",
        language="typescript",
        text=(
            "usersRouter.get('/users', listUsers);\n"
            "server.get('/health', healthCheck);\n"
            "app.get('/items', controller.list);\n"
        ),
    )
    js_drafts = source_drafts(js_routes, "explain", "easy", concept_id="http-routing")
    assert len(js_drafts) == 3

    py_routes = SourceFile(
        path="api.py",
        language="python",
        text=(
            "@users_api.get('/users')\n"
            "def list_users():\n"
            "    return []\n\n"
            "@v1_routes.post(\n"
            "    '/assessments',\n"
            "    status_code=status.HTTP_201_CREATED,\n"
            "    response_model=PublicAssessment,\n"
            ")\n"
            "def create_item():\n"
            "    return {}\n"
        ),
    )
    py_drafts = source_drafts(py_routes, "explain", "easy", concept_id="http-routing")
    assert len(py_drafts) == 2

    single_line_pkg = SourceFile(
        path="package.json",
        language="json",
        text=('{\n  "name": "react-app",\n  "dependencies": { "react": "^19.0.0" }\n}\n'),
    )
    pkg_drafts = source_drafts(single_line_pkg, "explain", "easy")
    assert len(pkg_drafts) == 1
    assert pkg_drafts[0].start_line == 3


@pytest.mark.skipif(not os.getenv("UNDERSTOOD_TEST_DATABASE"), reason="Requires PostgreSQL.")
def test_module_quiz_filters_before_sampling_and_excludes_every_linked_path(practice):
    _, version_id, factory = practice
    with factory.begin() as db:
        for name in ("busy", "chosen", "a", "b", "c", "d", "e"):
            db.add(
                GraphNode(
                    version_id=version_id,
                    id=name,
                    kind="file",
                    path=name + ".py",
                    label=name,
                    provenance="parser",
                )
            )
        db.flush()
        pairs = [("busy", "a")] * 201 + [("chosen", "a"), ("chosen", "b")]
        for i, (src, dst) in enumerate(pairs):
            db.add(
                GraphEdge(
                    version_id=version_id,
                    id=str(i),
                    source=src,
                    target=dst,
                    kind="imports",
                    path=src + ".py",
                    start_line=1,
                    end_line=1,
                    provenance="parser",
                )
            )
    with factory() as db:
        result = create_assessment(
            AssessmentRequest(
                version_id=version_id,
                concept_id="modules",
                category="explain",
                difficulty="easy",
                path="chosen.py",
            ),
            db,
        )
        assert result.evidence[0].path == "chosen.py"
        choices = {choice.label for choice in result.choices}
        assert len(choices) == 4
        assert len(choices & {"a.py", "b.py"}) == 1


@pytest.mark.parametrize(
    ("language", "text", "expected"),
    [
        ("python", "def valid(n):\n    return n <= 6", "True"),
        ("python", "def valid(n):\n    return n < 6", "False"),
        ("typescript", "const allowed = (u: User) => u.role === 'admin';", "True"),
        ("javascript", "function deny(u) { return u.role !== 'staff'; }", "False"),
        ("typescript", "const valid = (n: number) => n >= 0;", "True"),
        ("python", "def deny(u):\n    return u.role != 'staff'", "False"),
        ("python", "def unsafe(x):\n    return x < lookup()", None),
        ("javascript", "const valid = n => n < dynamic();", None),
        ("javascript", "const clean = x => x.trim();", "'Ab'"),
        ("python", "def normalize(x):\n    return x.lower()", "' ab '"),
        ("python", "def normalize(x):\n    return x.strip('x')", None),
    ],
)
def test_predict_only_static_comparisons(language, text, expected):
    drafts = source_drafts(
        SourceFile(path="example", language=language, text=text), "predict", "medium"
    )
    if expected is None:
        assert drafts == []
    else:
        assert drafts[0].expected == expected
        comparison = drafts[0].comparison
        if expected in {"True", "False"}:
            assert comparison is not None
            assert comparison.operand in {"u.role", "n"}
            assert comparison.target in {"admin", "staff", 6, 0}
            assert comparison.operator in text
        else:
            assert comparison is None
        _assert_valid_draft(drafts[0], text)


@pytest.mark.parametrize(
    ("language", "text", "replacement", "expected"),
    [
        ("python", "def ok(n):\n    return n < 3", "n <= 3", "3"),
        ("typescript", "const ok = (n: number) => n >= 0;", "n > 0", "0"),
        (
            "javascript",
            "const ok = u => u.role !== 'staff';",
            "u.role !== 'staff_changed'",
            "'staff'",
        ),
        ("python", "if u.role == 'admin': pass", "u.role == 'admin_changed'", "'admin'"),
        ("python", "if n > limit(): pass", None, None),
        ("javascript", "const clean = s => s.trim();", None, None),
    ],
)
def test_debug_changed_guard(language, text, replacement, expected):
    drafts = source_drafts(
        SourceFile(path="guard", language=language, text=text), "debug", "medium"
    )
    if expected is None:
        assert not drafts
        return
    (draft,) = drafts
    _assert_valid_draft(draft, text)
    assert replacement in draft.prompt
    assert draft.expected == expected
    assert "True" in draft.explanation and "False" in draft.explanation
    assert draft.comparison is None


@pytest.mark.parametrize("language", ["python", "typescript"])
def test_citation_span_precedes_draft_limits(language):
    template = "def f{}(n): return n < 6" if language == "python" else "const f{} = n => n < 6;"
    source = SourceFile(
        path="example", language=language, text="\n".join(template.format(i) for i in range(50))
    )
    drafts = source_drafts(source, "predict", "medium", span=(50, 50))
    assert [draft.start_line for draft in drafts] == [50]


@pytest.mark.parametrize(
    ("language", "text", "effect"),
    [
        ("python", "async def load():\n    return await fetch()", "raises the exception"),
        ("typescript", "async function load(){ return await fetch(url); }", "throws the rejection"),
        ("javascript", "function load(){ return fetch(url); }", None),
    ],
)
def test_failure_at_real_await_site(language, text, effect):
    drafts = source_drafts(
        SourceFile(path="source", language=language, text=text), "explain", "medium"
    )
    failures = [item for item in drafts if "at the await site" in item.expected]
    if effect:
        assert effect in failures[0].expected
        _assert_valid_draft(failures[0], text)
    else:
        assert not failures
