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
