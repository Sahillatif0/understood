from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.repositories.models import SourceFile
from app.retrieval.screen_evidence import screen_evidence


@pytest.fixture
def project():
    engine = create_engine("sqlite://")
    SourceFile.__table__.create(engine)
    version = uuid4()
    with Session(engine) as db:

        def add(path, source, revision=version):
            db.add(
                SourceFile(
                    version_id=revision,
                    path=path,
                    text=source,
                    language="json" if path.endswith(".json") else "tsx",
                    content_hash="0" * 64,
                )
            )

        add("package.json", '{"dependencies":{"next":"15"}}')
        add("src/app/layout.tsx", "const items = [{label:'Find a Ride', href:'/dashboard/rides'}];")
        add(
            "src/app/(private)/dashboard/rides/page.tsx",
            "export default function RideList() { fetch('/api/rides'); return <List/>; }",
        )
        add(
            "src/Header.tsx",
            "import Go from 'next/link'; export function Header() "
            "{return <Go href='/rides'>Find a Ride</Go>}",
        )
        add("src/app/rides/page.tsx", "export default function Public() {return <RideList/>;}")
        add("src/app/other/page.tsx", "export default function Unrelated() {return null;}")
        add("old.tsx", "const items = [{label:'Find a Ride', href:'/old'}];", uuid4())
        db.flush()
        yield db, version


@pytest.mark.parametrize("label", ["“Find a Ride”", '"Find a Ride"', "find a ride"])
def test_open_screen_follows_both_literal_destinations(project, label):
    results = screen_evidence(*project, f"What happens when I open {label}?")
    assert {item.path for item in results} == {
        "src/app/layout.tsx",
        "src/app/(private)/dashboard/rides/page.tsx",
        "src/Header.tsx",
        "src/app/rides/page.tsx",
    }
    assert all(item.start_line == item.end_line == 1 for item in results)


def test_screen_question_respects_scope_and_ignores_unrelated_queries(project):
    question = "What happens when I open “Find a Ride”?"
    results = screen_evidence(*project, question, path_prefix="src/app/layout.tsx")
    assert [item.path for item in results] == ["src/app/layout.tsx"]
    assert not screen_evidence(*project, question, language="python")
    assert not screen_evidence(*project, "What happens when I open “Find”?")
    assert not screen_evidence(*project, "How do rides work?")


def test_local_screen_answer_skips_all_providers(project, monkeypatch):
    from types import SimpleNamespace

    from app.retrieval import routes

    db, version = project

    def unexpected(*args, **kwargs):
        pytest.fail("Local questions must not consult providers")

    for name in ("configured_v3_generator", "configured_embedder", "resolved_provider_settings"):
        monkeypatch.setattr(routes, name, unexpected)
    monkeypatch.setattr(routes, "get_version", lambda *args: None)
    monkeypatch.setattr(routes, "record_generation_usage", lambda *args, **kwargs: None)
    monkeypatch.setattr(routes, "cited_calls", lambda *args: [])
    monkeypatch.setattr(routes, "option_evidence", lambda *args, **kwargs: [])
    monkeypatch.setattr(
        routes,
        "search",
        lambda *args, **kwargs: SimpleNamespace(results=[], mode="keyword", semantic_coverage=None),
    )
    answer = routes.ask_source(
        db,
        uuid4(),
        version,
        routes.QuestionRequest(question="What happens when I open Find a Ride?", local_only=True),
    )
    assert "/dashboard/rides" in answer.answer and "to /rides." in answer.answer
    assert len(answer.citations) == 4
    assert answer.answer.count("Page export") == 2
    assert answer.answer.count("Navigation link") == 2
    assert answer.answer.count("contains fetch calls at lines 1") == 1
    assert "unconfirmed" in answer.answer
    scoped = routes.ask_source(
        db,
        uuid4(),
        version,
        routes.QuestionRequest(
            question="What happens when I open Find a Ride?",
            local_only=True,
            path_prefix="src/Header.tsx",
        ),
    )
    assert "destination page could not be confirmed" in scoped.answer
    assert "/dashboard" not in scoped.answer
    assert not answer.generation_error and answer.evidence_status == "partial"
