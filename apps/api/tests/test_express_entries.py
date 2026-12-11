from textwrap import dedent
from uuid import UUID

from app.ingestion.models import Language
from app.intelligence.express_entries import express_entries


def test_esm_routes_keep_local_paths_and_skip_dynamic_receivers():
    source = dedent("""
        import express, { Router as makeRouter } from 'express'
        const app = express()
        export const api = makeRouter()
        const other = createOther()
        api.get('/notes/:id', readNote)
        app.post('/notes', createNote)
        app.get('setting')
        api.get(config.route, readNote)
        other.get('/unrelated', readNote)
        function nested(api: Other) { api.get('/shadowed', readNote) }
        app.use('/v1', api)
    """)
    entries = express_entries(UUID(int=1), "service.ts", source, Language.TYPESCRIPT)
    assert [(entry["label"], entry["line"]) for entry in entries] == [
        ("GET /notes/:id", 6),
        ("POST /notes", 7),
    ]


def test_commonjs_creation_and_literal_route():
    source = """
    const express = require("express");
    const api = express.Router();
    api.patch("/profile", (req, res) => res.send("saved"));
    """
    entries = express_entries(UUID(int=1), "service.cjs", source, Language.JAVASCRIPT)
    assert [entry["label"] for entry in entries] == ["PATCH /profile"]
