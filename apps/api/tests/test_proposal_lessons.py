from datetime import UTC, datetime
from hashlib import sha256
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.architecture.models import GraphEdge, GraphNode
from app.intelligence.context_compiler import compile_context
from app.intelligence.project_proposals import proposal_groups
from app.intelligence.source_bindings import module_bindings
from app.repositories.models import RepositoryVersion, SourceFile


def test_proposal_question_preserves_frozen_mode_and_directs_beginner_journey():
    from app.retrieval.proposal_lessons import proposal_question

    name = "Open a report"
    expected = (
        "Teach a beginner the proposed feature named 'Open a report'. Treat the name "
        "as an unverified topic. Start with what someone can do, then use an everyday "
        "example and show how the actual inputs, decisions and outputs connect. "
        "Offer technical detail and flag what this source does not establish."
    )
    assert proposal_question(name) == expected
    directed = proposal_question(name, director=True)
    assert directed.startswith(expected)
    assert "required information and setup" in directed
    assert "Do not assume that a screen, user role" in directed


def test_lesson_lookup_uses_requested_discovery_batch(monkeypatch):
    from app.retrieval import proposal_lessons

    version = uuid4()
    calls = []

    def knowledge(*_, path_prefix):
        return {"revision": version, "scope": path_prefix}

    monkeypatch.setattr(proposal_lessons, "project_knowledge", knowledge)

    def proposals(_db, selected_version, artifact, *, batch):
        calls.append((selected_version, artifact["revision"], artifact["scope"], batch))
        return {"data": {"proposals": []}}

    monkeypatch.setattr(proposal_lessons, "project_proposals", proposals)
    with pytest.raises(HTTPException) as error:
        proposal_lessons.teach_proposal(
            None, uuid4(), version, "unknown", batch=3, scope="ui/staff"
        )
    assert error.value.status_code == 404
    assert calls == [(version, version, "ui/staff", 3)]
    with pytest.raises(HTTPException) as error:
        proposal_lessons.teach_proposal(None, uuid4(), version, "unknown", scope="../private")
    assert error.value.status_code == 422


def test_exact_scope_keeps_the_data_input_and_filter_in_each_revision():
    engine = create_engine("sqlite://")
    for table in [RepositoryVersion, SourceFile, GraphNode, GraphEdge]:
        table.__table__.create(engine)
    repository = uuid4()
    with Session(engine) as db:
        for name in ("April", "May"):
            version = uuid4()
            source = (
                f'const rows = [{name!r}];\nconst footer = "unused";\n'
                "export function List() {\n  return rows.filter(Boolean);\n}\n"
            )
            db.add_all(
                [
                    RepositoryVersion(
                        id=version,
                        repository_id=repository,
                        commit_sha=sha256(name.encode()).hexdigest()[:40],
                        published_at=datetime.now(UTC),
                    ),
                    SourceFile(
                        id=uuid4(),
                        version_id=version,
                        path="list.ts",
                        language="typescript",
                        text=source,
                        content_hash=sha256(source.encode()).hexdigest(),
                    ),
                    GraphNode(
                        version_id=version,
                        id="list",
                        kind="function",
                        label="List",
                        path="list.ts",
                        start_line=3,
                        end_line=5,
                        provenance="static",
                    ),
                ]
            )
            db.flush()
            first = compile_context(db, repository, version, "repository_question", "List")
            second = compile_context(db, repository, version, "repository_question", "List")
            assert first.evidence == second.evidence
            assert [(item.start_line, item.end_line) for item in first.evidence] == [(3, 5), (1, 1)]
            assert name in first.evidence[1].content
            assert all(item.version_id == version for item in first.evidence)
            bounded = compile_context(
                db, repository, version, "repository_question", "List", {"max_items": 1}
            )
            assert len(bounded.evidence) == 1
            assert "Selection limit excluded declaration of rows." in bounded.diagnostics["omitted"]


def test_module_lookup_skips_shadowed_properties_comments_and_oversized_declarations():
    source = (
        'const rows = ["outer"];\nconst shown = ["outer"];\n'
        'const prose = ["outer"];\nconst large = "' + "x" * 1650 + '";\n'
        "function View({ rows }) {\n  // prose\n"
        '  return { shown: rows.shown, text: "prose", large };\n}\n'
    )
    assert module_bindings(source, "typescript", 5, 8, "View") == []


def test_grouping_requires_shared_subject_and_conditional_link_evidence():
    proposals = [
        {"id": "projects", "name": "Explore projects", "evidence_ids": ["E1"]},
        {"id": "featured", "name": "Follow featured project links", "evidence_ids": ["E2"]},
        {"id": "request", "name": "Request a project", "evidence_ids": ["E3"]},
        {"id": "support", "name": "Open support links", "evidence_ids": ["E4"]},
    ]
    evidence = {
        "E1": {
            "content": (
                "<div>{projects.map(project => project.href && <a href={project.href}/>)}</div>"
            )
        },
        "E2": {"content": "<div>{project && <a href={project.url}/>}</div>"},
        "E3": {"content": "<form onSubmit={requestProject}><button>Send</button></form>"},
        "E4": {"content": "<div>{support && <a href={support.url}/>}</div>"},
    }
    assert proposal_groups(proposals, evidence) == [
        {"proposal_id": "projects", "behaviors": ["featured"]},
        {"proposal_id": "request", "behaviors": []},
        {"proposal_id": "support", "behaviors": []},
    ]
