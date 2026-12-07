from copy import deepcopy
from types import SimpleNamespace
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.intelligence.development import (
    _concept_rank,
    _groups,
    _validate_schema,
    _validated_annotations,
    change_schema,
)
from app.intelligence.teaching import filter_lesson
from app.learning import routes as learning_routes
from app.learning.routes import TeachingRequest, TeachingSelection, validate_teaching_selection


def test_mock_teaching_selection_can_only_select_catalog_id():
    _validate_schema(TeachingSelection.model_json_schema())
    assert validate_teaching_selection({"experience": "queue"}) == ({"experience": "queue"}, False)
    for raw in ({"experience": "run_script"}, {"experience": "filter", "states": ["fake"]}):
        with pytest.raises(ValidationError):
            validate_teaching_selection(raw)


def test_teacher_planner_passes_only_selected_indexed_source_to_shared_generation(monkeypatch):
    project, version = uuid4(), uuid4()
    source = "export function pick() {\n  return 'ready'\n}"
    checked = []
    db = SimpleNamespace(scalar=lambda statement: source)
    monkeypatch.setattr(
        learning_routes, "get_version", lambda _, repo, revision: checked.append((repo, revision))
    )

    def mock_generation(_, revision, task, prompt, payload, schema, validate, *, request):
        assert revision == version
        assert request and task == "teaching-selection"
        assert payload["evidence"]["text"] == source
        assert payload["depth"] == "technical"
        assert "does not establish repository behavior" in prompt
        _validate_schema(schema)
        data, partial = validate({"experience": "request"})
        assert not partial
        return {"data": data}

    monkeypatch.setattr(learning_routes, "structured_learning", mock_generation)
    request = TeachingRequest(
        path="src/pick.ts", line=2, subject="pick", intent="request flow", depth="technical"
    )
    assert learning_routes.teaching_plan(project, version, request, db) == {
        "data": {"experience": "request"}
    }
    assert checked == [(project, version)]


def test_filter_lesson_requires_a_reversal_and_exact_revision_evidence():
    start = "def notes(items):\n    return [item for item in items if item['archived']]"
    end = start.replace("if item", "if not item")
    repo, before, after = uuid4(), uuid4(), uuid4()
    group = {
        "id": "change",
        "diffs": {"notes.py": {"truncated": False}},
        "evidence": [
            {
                "id": side,
                "side": side,
                "version_id": str(revision),
                "path": "notes.py",
                "start_line": 1,
                "end_line": 2,
                "content": source,
                "partial": False,
            }
            for side, revision, source in (("before", before, start), ("after", after, end))
        ],
    }
    old = {"notes.py": SimpleNamespace(text=start)}
    new = {"notes.py": SimpleNamespace(text=end)}
    lesson = filter_lesson(repo, before, after, group, old, new)
    assert lesson is not None
    assert lesson["experience"]["before"]["keep_true"] is True
    assert lesson["experience"]["after"]["keep_true"] is False
    assert lesson["experience"]["after"]["line"] == 2
    assert lesson == filter_lesson(repo, before, after, group, old, new)
    assert filter_lesson(repo, before, after, group, old, old) is None
    group["evidence"][1]["version_id"] = str(before)
    assert filter_lesson(repo, before, after, group, old, new) is None


def test_concept_links_prefer_the_construct_on_changed_lines():
    edits = (("replace", 85, 86, 85, 96),)
    added_comprehension = _concept_rank("after", 91, 95, edits)
    adjacent_comprehension = _concept_rank("after", 97, 100, edits)
    assert added_comprehension < adjacent_comprehension
    assert _concept_rank("after", 91, 95, edits) < _concept_rank("before", 86, 86, edits)


def test_change_groups_follow_capability_and_keep_tests_separate():
    inventory = {
        "files": {
            "added": ["web/notes.ts", "notes_test.py"],
            "modified": ["api.py", "store.py"],
            "removed": [],
            "renamed": [],
        },
        "routes": {"added": [["api.py", "POST", "/notes"]], "removed": [], "modified": []},
        "symbols": {"modified": [["store.py", "write_note"]]},
        "dependencies": {},
        "potentially_affected": {
            "before": {"capabilities": []},
            "after": {
                "capabilities": [
                    {
                        "id": "cap-notes",
                        "responsibility": "Notes",
                        "paths": ["api.py", "store.py", "web/notes.ts", "notes_test.py"],
                    }
                ],
            },
        },
    }
    from types import SimpleNamespace

    files = {path: SimpleNamespace(content_hash=path) for path in inventory["files"]["added"]}
    groups = {group["kind"]: group for group in _groups(inventory, {}, files)}
    assert set(groups["new"]["paths"]) == {"api.py", "store.py", "web/notes.ts"}
    assert set(groups["tests"]["paths"]) == {"notes_test.py"}
    assert groups["new"]["capabilities"][0]["id"] == "cap-notes"
    assert list(_groups(deepcopy(inventory), {}, files)) == list(_groups(inventory, {}, files))


def test_annotations_validate_group_membership_sides_and_missing_evidence():
    _validate_schema(change_schema())
    payload = {
        "groups": [
            {"id": "C1", "evidence": [{"id": "A", "side": "before"}, {"id": "B", "side": "after"}]},
            {"id": "C2", "evidence": [{"id": "X", "side": "after"}]},
        ],
    }
    valid = {
        "group_id": "C1",
        "what_changed": "Handler changed.",
        "before": "Returns an ID.",
        "after": "Returns a record.",
        "implementation": "Changes the return value.",
        "significance": "Callers can read the body.",
        "uncertainty": "",
        "before_ids": ["A"],
        "after_ids": ["B"],
    }
    omission = {
        **valid,
        "group_id": "C2",
        "before": "",
        "uncertainty": "Earlier code is missing.",
        "before_ids": [],
        "after_ids": ["X"],
    }
    assert _validated_annotations({"explanations": [valid, omission]}, payload) == (
        {"C1": valid, "C2": omission},
        False,
    )
    broken = {**valid, "before_ids": ["B"]}
    assert _validated_annotations({"explanations": [broken, omission]}, payload) == (
        {"C2": omission},
        True,
    )
    assert _validated_annotations({"explanations": [valid, valid]}, payload) == ({}, True)
