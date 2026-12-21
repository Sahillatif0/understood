from types import SimpleNamespace

from app.learning.curriculum import build_curriculum


def concept(identifier, name, paths, prerequisites=()):
    return SimpleNamespace(
        id=identifier,
        name=name,
        description=name,
        prerequisites=prerequisites,
        evidence=[
            SimpleNamespace(path=path, start_line=index + 1) for index, path in enumerate(paths)
        ],
    )


def test_curriculum_orders_prerequisites_and_prefers_diverse_application_examples():
    result = build_curriculum(
        [
            concept(
                "advanced",
                "Advanced",
                [
                    "frontend/tests/a.py",
                    "frontend/src/app.py",
                    "frontend/src/app.py",
                    "frontend/src/view.py",
                ],
                ("basic",),
            ),
            concept("basic", "Basics", ["frontend/src/app.py"]),
            concept("empty", "Empty", []),
        ],
        {"basic": "practiced"},
    )
    topics = result["tracks"][0]["topics"]
    assert [topic["id"] for topic in topics] == ["basic", "advanced"]
    assert topics[0]["state"] == "practiced"
    assert topics[1]["source"]["path"] == "frontend/src/app.py"
    assert [e["path"] for e in topics[1]["examples"]] == [
        "frontend/src/app.py",
        "frontend/src/view.py",
        "frontend/tests/a.py",
    ]


def test_prerequisite_cycles_do_not_drop_topics():
    result = build_curriculum(
        [
            concept("a", "A", ["backend/a.py"], ("b",)),
            concept("b", "B", ["backend/b.py"], ("a",)),
        ],
        {},
    )
    assert [topic["id"] for topic in result["tracks"][0]["topics"]] == ["a", "b"]


def test_project_sections_preserve_source_and_do_not_invent_entries():
    from app.learning.curriculum import project_sections

    sections = project_sections(
        {
            "entries": {
                "api": [
                    {
                        "id": "route-1",
                        "label": "GET /users",
                        "path": "backend/routes.py",
                        "line": 17,
                        "description": "",
                    }
                ]
            }
        }
    )
    assert len(sections) == 1
    assert sections[0]["entries"][0]["source"] == {"path": "backend/routes.py", "line": 17}
    assert sections[0]["entries"][0]["id"] == "route-1"


def test_frontend_routes_are_not_misclassified_as_backend():
    from app.learning.curriculum import track_for

    assert track_for("frontend/src/routes/profile.tsx", "functions") == "frontend"
    assert track_for("src/routes/profile.tsx", "functions") == "architecture"


def test_project_curriculum_exposes_grounded_journey_and_limits(monkeypatch):
    from app.intelligence import project_knowledge as module
    from app.learning import routes

    monkeypatch.setattr(routes, "get_version", lambda *_: object())
    monkeypatch.setattr(
        module,
        "project_knowledge",
        lambda *_: {
            "data": {
                "project": {
                    "documented_journey": {
                        "steps": ["First", "Second"],
                        "evidence": {"path": "README.md", "start": 2},
                    }
                },
                "features": [{"id": "feature-1", "evidence_ids": ["source-1"]}],
                "architecture": {"components": []},
            },
            "evidence": [{"id": "source-1", "path": "src/app.py", "start_line": 1}],
            "limitations": ["Execution is not verified"],
            "status": "partial",
        },
    )
    result = routes.curriculum_project("repo", "version", object())
    assert result["project"]["documented_journey"]["evidence"]["path"] == "README.md"
    assert result["features"][0]["evidence_ids"] == ["source-1"]
    assert result["limitations"] == ["Execution is not verified"]
