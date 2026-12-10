from hashlib import sha256
from textwrap import dedent
from uuid import UUID

from app.intelligence.capability_map import ENTRY_LIMIT, bounded_entries, python_entries

VERSION = UUID(int=1)


def test_mixed_python_surfaces_share_one_contract_without_guessing_runtime():
    source = dedent("""
        from flask import Blueprint as Group
        from celery import Celery
        import argparse

        router = Group('notes', __name__, url_prefix='/notes')
        queue = Celery('notes')

        @router.route('/<slug>', methods=['GET', 'POST'])
        def note(slug):
            return {'slug': slug}

        @queue.task(name='notes.refresh')
        def refresh(record):
            return record.strip()

        def label(value):
            "Print-friendly label."
            return str(value)

        __all__ = ['label']

        def main():
            parser = argparse.ArgumentParser(description='Inspect notes')
            parser.add_argument('--slug')
    """)
    entries = python_entries(VERSION, "notes.py", source)
    assert entries == python_entries(VERSION, "notes.py", source)
    assert {x["id"] for x in entries}.isdisjoint(
        x["id"] for x in python_entries(UUID(int=2), "notes.py", source)
    )
    groups = bounded_entries(entries)
    assert not groups["coverage_partial"]
    items = groups["entries"]
    assert items["screen"] == []
    assert items["api"][0]["label"] == "GET / POST /notes/<slug>"
    assert items["worker"][0]["label"] == "notes.refresh"
    assert items["command"][0]["inputs"] == ["--slug"]
    assert items["function"][0]["label"] == "label"
    assert items["function"][0]["exported"]
    for entry in entries:
        assert entry["status"] == "entry_observed"
        line = source.splitlines()[entry["line"] - 1]
        assert entry["anchor_sha256"] == sha256(line.encode()).hexdigest()


def test_fastapi_alias_and_unknown_receivers_and_paths():
    source = dedent("""
        from fastapi import APIRouter as Router
        live = Router(prefix='/v1')
        unknown = Something()

        @live.patch('/record/{record_id}')
        async def save(record_id):
            return record_id

        @unknown.get('/not-a-known-router')
        def fake():
            pass

        @live.get(PATH)
        def dynamic():
            pass

        live = unrelated()

        @live.get('/shadowed')
        def shadowed():
            pass
    """)
    entries = python_entries(VERSION, "api.py", source)
    assert [item["label"] for item in entries] == ["PATCH /v1/record/{record_id}"]


def test_caps_apply_per_surface_and_do_not_hide_empty_coverage():
    blank = bounded_entries([])
    assert all(not found for found in blank["entries"].values())
    entries = [{"surface": "api", "label": str(num)} for num in range(ENTRY_LIMIT + 2)]
    entries.append({"surface": "command", "label": "go"})
    result = bounded_entries(entries)
    assert result["coverage_partial"]
    assert len(result["entries"]["api"]) == ENTRY_LIMIT
    assert result["entries"]["command"] == [entries[-1]]
