from types import SimpleNamespace

import pytest

from app.intelligence.form_actions import form_actions
from app.intelligence.generation import _validate_schema
from app.intelligence.project_proposals import (
    _diverse_evidence,
    _evidence_batches,
    proposal_schema,
    validate_proposals,
)


def files(client, server):
    return {
        "app/editor/view.tsx": SimpleNamespace(
            path="app/editor/view.tsx",
            language="tsx",
            text=client,
        ),
        "app/editor/actions.ts": SimpleNamespace(
            path="app/editor/actions.ts",
            language="typescript",
            text=server,
        ),
    }


CLIENT = """"use client";
import { writeDraft as persist } from "./actions";
export function DraftEditor() {
  return <form onSubmit={(event) => {
    startTransition(async () => { await persist(new FormData(event.currentTarget)); });
  }} />;
}
"""
SERVER = """"use server";
export async function writeDraft(data: FormData) { return data.get("draft"); }
"""


@pytest.mark.parametrize("case", ["positive", "ordinary", "comment", "shadow", "type", "button"])
def test_form_action_requires_bound_call_inside_inline_form(case):
    client, server = CLIENT, SERVER
    if case == "ordinary":
        server = server.replace('"use server";', "")
    if case == "comment":
        client = client.replace(
            "await persist(new FormData(event.currentTarget));", "/* await persist() */"
        )
    if case == "shadow":
        client = client.replace("async () =>", "async (persist) =>")
    if case == "type":
        client = client.replace("import {", "import type {")
    if case == "button":
        client = client.replace("<form onSubmit", "<button onClick")
    assert list(form_actions(files(client, server))) == (
        [("app/editor/view.tsx", 2, 4, 5, "app/editor/actions.ts", "writeDraft", 2)]
        if case == "positive"
        else []
    )


def test_model_proposal_references_must_be_implementation_bound():
    _validate_schema(proposal_schema())
    item = {
        "name": "Save a draft",
        "workflow": "Try saving through the form.",
        "teaching_subject": "form to action",
        "limitation": "Storage behavior is unverified.",
        "evidence_ids": ["E1"],
        "symbol_ids": ["S1"],
    }
    raw = {"purpose": "", "purpose_evidence_ids": [], "proposals": [item]}
    state, _ = validate_proposals(raw, {"E1", "E2"}, {"S1": {"E1"}})
    assert state["provenance"] == "model_proposed"
    for ref in ("E2", "foreign"):
        raw["proposals"] = [item | {"evidence_ids": [ref]}]
        with pytest.raises(ValueError):
            validate_proposals(raw, {"E1", "E2"}, {"S1": {"E1"}})


def test_project_evidence_samples_distinct_files_before_repeating():
    rows = [
        {"id": "one", "path": "screen.tsx", "content": "form"},
        {"id": "two", "path": "screen.tsx", "content": "button"},
        {"id": "three", "path": "worker.py", "content": "worker"},
    ]
    assert list(_diverse_evidence(rows, item_limit=2)) == ["one", "three"]
    assert list(_diverse_evidence(rows, item_limit=3)) == ["one", "three", "two"]
    assert not _diverse_evidence(rows, byte_limit=1)


def test_project_evidence_samples_directories_before_repeating_one_area():
    rows = [
        {"id": "one", "path": "ui/citizen/a.tsx", "content": "one"},
        {"id": "two", "path": "ui/citizen/b.tsx", "content": "two"},
        {"id": "three", "path": "ui/staff/a.tsx", "content": "three"},
    ]
    assert list(_diverse_evidence(rows, item_limit=2)) == ["one", "three"]


def test_project_discovery_batches_are_bounded_and_do_not_repeat_evidence():
    rows = [
        {"id": f"E{i}", "path": f"area{i}/screen.tsx", "content": "x" * 1000} for i in range(20)
    ]
    batches = _evidence_batches(rows)
    assert len(batches) > 1
    identifiers = [identity for batch in batches for identity in batch]
    assert len(identifiers) == len(set(identifiers)) == len(rows)
    assert all(len(batch) <= 12 for batch in batches)
    assert all(
        sum(len(item["content"].encode()) + len(item["path"]) + 150 for item in batch.values())
        <= 7000
        for batch in batches
    )


def test_project_discovery_batch_keeps_proposals_tied_to_selected_evidence(monkeypatch):
    from uuid import uuid4

    from app.intelligence import project_proposals as module

    evidence = [
        {
            "id": f"E{i}",
            "path": f"area{i}/view.tsx",
            "content": "x" * 1000,
            "evidence_type": "source",
            "partial": True,
        }
        for i in range(10)
    ]
    facts = [
        {
            "id": f"F{i}",
            "kind": "symbol",
            "symbol_id": f"S{i}",
            "label": f"View{i}",
            "evidence_ids": [f"E{i}"],
        }
        for i in range(10)
    ]
    artifact = {
        "data": {"project": {"repository_summary": {"file_count": 10}}},
        "evidence": evidence,
        "fact_layer": {"facts": facts, "relationships": []},
        "artifact": {},
    }
    calls = []

    def fake(db, version, task, prompt, payload, schema, validate, **kwargs):
        calls.append(kwargs["request"])
        item = {
            "name": "Open a view",
            "workflow": "Open the view.",
            "teaching_subject": "view",
            "limitation": "Behavior not established.",
            "evidence_ids": [payload["evidence"][0]["id"]],
            "symbol_ids": [payload["symbols"][0]["id"]],
        }
        data, _ = validate({"purpose": "", "purpose_evidence_ids": [], "proposals": [item]})
        return {"status": "generated", "data": data}

    monkeypatch.setattr(module, "structured_learning", fake)
    version = uuid4()
    first = module.project_proposals(None, version, artifact, batch=0)
    second = module.project_proposals(None, version, artifact, batch=1)
    assert calls == [False, False]
    assert first["coverage"]["batches"] == 2
    assert set(first["coverage"]["paths"]).isdisjoint(second["coverage"]["paths"])
    assert first["data"]["proposals"][0]["id"] != second["data"]["proposals"][0]["id"]
    scoped = module.project_proposals(None, version, artifact | {"scope": "area0"}, batch=0)
    assert scoped["data"]["proposals"][0]["id"] != first["data"]["proposals"][0]["id"]
    assert module.project_proposals(None, version, artifact, batch=2)["status"] == "unavailable"
