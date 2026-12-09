from types import SimpleNamespace

import pytest

from app.intelligence.form_actions import form_actions
from app.intelligence.generation import _validate_schema
from app.intelligence.project_proposals import (
    _diverse_evidence,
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
