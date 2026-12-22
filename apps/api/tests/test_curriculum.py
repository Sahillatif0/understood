from types import SimpleNamespace

from app.learning.curriculum import build_curriculum


def test_curriculum_prioritizes_direct_symbol_evidence_within_application_code():
    topic = concept("functions", "Functions", [])
    topic.evidence = [
        SimpleNamespace(path="app/a.py", start_line=1, confidence="inferred", symbol_id="a"),
        SimpleNamespace(path="app/b.py", start_line=2, confidence="direct", symbol_id=None),
        SimpleNamespace(
            path="app/z.py",
            start_line=3,
            confidence="direct",
            symbol_id="z",
            explanation="Defines a function.",
        ),
        SimpleNamespace(path="tests/test_a.py", start_line=1, confidence="direct", symbol_id="t"),
    ]
    result = build_curriculum([topic], {})
    lesson = result["tracks"][0]["topics"][0]
    assert lesson["source"] == {"path": "app/z.py", "line": 3}
    assert lesson["examples"][0]["explanation"] == "Defines a function."
    assert [item["path"] for item in lesson["examples"]] == ["app/z.py", "app/b.py", "app/a.py"]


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


def test_cross_track_prerequisites_are_listed_before_dependents():
    result = build_curriculum(
        [
            concept("ui", "Components", ["frontend/view.tsx"], ("functions",)),
            concept("functions", "Functions", ["backend/app.py"]),
        ],
        {},
    )
    assert [track["id"] for track in result["tracks"]] == ["backend", "frontend"]


def test_cross_track_cycles_still_show_every_track():
    result = build_curriculum(
        [
            concept("a", "A", ["frontend/a.tsx"], ("b",)),
            concept("b", "B", ["backend/b.py"], ("a",)),
        ],
        {},
    )
    assert {track["id"] for track in result["tracks"]} == {"frontend", "backend"}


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
    assert result["facts"] == []


def test_project_curriculum_resolves_unique_component_endpoints_only(monkeypatch):
    from app.intelligence import project_knowledge as module
    from app.learning import routes

    monkeypatch.setattr(routes, "get_version", lambda *_: object())
    monkeypatch.setattr(
        module,
        "project_knowledge",
        lambda *_: {
            "data": {
                "project": None,
                "features": [],
                "architecture": {
                    "components": [
                        {
                            "id": "C_web",
                            "responsibility": "Web interface",
                            "member_files": ["web/page.tsx"],
                            "relationship_ids": ["R_ok", "R_unresolved"],
                        },
                        {
                            "id": "C_api",
                            "responsibility": "HTTP interface",
                            "member_files": ["api/routes.py", "shared/service.py"],
                            "relationship_ids": ["R_ok", "R_ambig"],
                        },
                        {
                            "id": "C_data",
                            "responsibility": "Data access",
                            "member_files": ["shared/service.py"],
                            "relationship_ids": ["R_ambig"],
                        },
                    ],
                    "relationships": [
                        {
                            "id": "R_ok",
                            "kind": "http_match",
                            "source_id": "F_req",
                            "target_id": "F_route",
                            "status": "inferred",
                            "evidence_ids": ["E_web", "E_api"],
                            "detail": "GET /items matches GET /items",
                        },
                        {
                            "id": "R_unresolved",
                            "kind": "http_match",
                            "source_id": "F_req",
                            "target_id": None,
                            "status": "unresolved",
                            "evidence_ids": ["E_web"],
                            "detail": "Dynamic path",
                        },
                        {
                            "id": "R_ambig",
                            "kind": "calls",
                            "source_id": "F_route",
                            "target_id": "F_shared",
                            "status": "resolved",
                            "evidence_ids": ["E_api", "E_shared"],
                            "detail": "Calls shared service",
                        },
                    ],
                    "limitations": ["Dynamic path"],
                },
            },
            "fact_layer": {
                "facts": [
                    {
                        "id": "F_req",
                        "path": "web/page.tsx",
                        "kind": "client_request",
                        "label": None,
                    },
                    {
                        "id": "F_route",
                        "path": "api/routes.py",
                        "kind": "route",
                        "label": "list_items",
                    },
                    {
                        "id": "F_shared",
                        "path": "shared/service.py",
                        "kind": "symbol",
                        "label": "save_item",
                    },
                ]
            },
            "evidence": [{"id": "E_web", "path": "web/page.tsx", "start_line": 4}],
            "limitations": [],
            "status": "deterministic",
        },
    )
    result = routes.curriculum_project("repo", "version", object())
    rels = {r["id"]: r for r in result["architecture"]["relationships"]}
    assert rels["R_ok"]["source_component_id"] == "C_web"
    assert rels["R_ok"]["target_component_id"] == "C_api"
    assert rels["R_unresolved"]["source_component_id"] == "C_web"
    assert rels["R_unresolved"]["target_component_id"] is None
    assert rels["R_ambig"]["source_component_id"] == "C_api"
    assert rels["R_ambig"]["target_component_id"] is None
    assert {f["id"]: f["path"] for f in result["facts"]} == {
        "F_req": "web/page.tsx",
        "F_route": "api/routes.py",
        "F_shared": "shared/service.py",
    }


def test_curriculum_example_tiers_do_not_guess_difficulty():
    topic = concept("functions", "Functions", [])
    topic.evidence = [
        SimpleNamespace(path="app/z.py", start_line=10, confidence="direct", symbol_id="sym:z"),
        SimpleNamespace(path="app/a.py", start_line=1, confidence="inferred", symbol_id=None),
        SimpleNamespace(path="tests/test_x.py", start_line=2, confidence="direct", symbol_id="t"),
    ]
    forward = build_curriculum([topic], {})["tracks"][0]["topics"][0]
    topic.evidence = list(reversed(topic.evidence))
    backward = build_curriculum([topic], {})["tracks"][0]["topics"][0]

    assert forward == backward
    assert forward["example_tiers"]["simple"] is None
    assert forward["example_tiers"]["advanced"] is None
    assert forward["example_tiers"]["project"]["path"] == "app/z.py"
    assert [e["role"] for e in forward["examples"]] == ["project", "project", "secondary"]
    assert all(e["difficulty"] == "unknown" for e in forward["examples"])
    assert [e["symbol_linked"] for e in forward["examples"]] == [True, False, True]
    assert [e["confidence"] for e in forward["examples"]] == ["direct", "inferred", "direct"]


def test_curriculum_example_tiers_marks_project_unavailable_for_boilerplate_only():
    topic = concept("functions", "Functions", ["tests/test_a.py", "migrations/0001_init.py"])
    lesson = build_curriculum([topic], {})["tracks"][0]["topics"][0]
    assert lesson["example_tiers"] == {"simple": None, "project": None, "advanced": None}
    assert all(e["role"] == "secondary" for e in lesson["examples"])
    assert all(e["difficulty"] == "unknown" for e in lesson["examples"])
    assert all(e["confidence"] == "unknown" for e in lesson["examples"])
