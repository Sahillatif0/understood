from uuid import uuid4

from app.experience.changes import _signals, _span
from app.experience.routes import File, _intro, _scan, _walkthrough
from app.intelligence import providers


def test_failed_generation_does_not_cache_and_previous_fallback_is_replaced(monkeypatch):
    from app.experience import routes

    class Database:
        def __init__(self):
            self.saved = routes.Briefing(
                document={
                    "overview": "old",
                    "mode": "source",
                    "introduction": None,
                    "features": [],
                    "parts": [],
                    "connections": [],
                }
            )
            self.writes = []

        def get(self, *_args):
            return self.saved

        def execute(self, statement):
            self.writes.append(statement)

    monkeypatch.setattr(routes, "_mode", lambda: "provider")
    db = Database()

    def failed():
        routes._generation_error.set("temporary failure")
        return routes.Project(
            overview="fallback", introduction=None, features=[], parts=[], connections=[]
        )

    result = routes._document(db, uuid4(), "project", routes.Project, failed)
    assert result.generation_error == "temporary failure"
    assert not db.writes
    result = routes._document(
        db,
        uuid4(),
        "project",
        routes.Project,
        lambda: routes.Project(
            overview="generated",
            mode="generated",
            introduction=None,
            features=[],
            parts=[],
            connections=[],
        ),
    )
    assert result.mode == "generated"
    assert len(db.writes) == 1


def test_change_signals_point_to_new_source_and_filter_sensitive_patches():
    patch = "@@ -6,2 +6,3 @@\n context\n-def old():\n+def save():\n+    return True"
    assert _span(patch) == 7
    assert _signals("notes.py", patch) == [
        "Removed declaration for `old`",
        "Added declaration for `save`",
    ]
    assert not _signals(".env", patch)
    assert not _signals("notes.py", patch + "\n+-----BEGIN PRIVATE KEY-----")


def test_project_uses_readme_and_real_route_evidence(monkeypatch):
    monkeypatch.setenv("UNDERSTOOD_ALLOW_SOURCE_SHARING", "false")
    providers.provider_settings.cache_clear()
    files = {
        "README.md": File(
            "README.md",
            [
                "# Notes",
                "Create and read notes from a local application and",
                "search your saved notes.",
            ],
        ),
        "main.py": File(
            "main.py",
            [
                "from fastapi import FastAPI",
                "app = FastAPI()",
                '@app.post("/notes")',
                "def create():",
                "    return save()",
            ],
        ),
        "tests/test_api.py": File("tests/test_api.py", ['@app.post("/made-up")']),
    }
    try:
        summary, evidence = _intro(files)
        assert summary.startswith("Create and read notes")
        assert summary.endswith("search your saved notes.")
        assert evidence and evidence.start == 2
        features, parts, _ = _scan(files)
        assert [feature.title for feature in features] == ["Submit notes"]
        assert parts["HTTP API"].evidence.path == "main.py"

        class EmptyGraph:
            def scalars(self, _statement):
                return []

        walk = _walkthrough(EmptyGraph(), uuid4(), features[0], files)
        assert walk.mode == "source"
        assert walk.steps[0].evidence.start == 3
        assert "def create()" in walk.steps[0].evidence.code
    finally:
        providers.provider_settings.cache_clear()
