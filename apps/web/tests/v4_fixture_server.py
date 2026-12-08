"""Serve two real Git revisions indexed through the existing writer, with sharing off."""

import argparse
import os
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import uvicorn
from app.core.database import Base, get_engine
from app.core.http import session
from app.ingestion.discovery import discover
from app.ingestion.models import DEFAULT_LIMITS, Deadline, Snapshot
from app.ingestion.worker import _prepare
from app.main import app
from app.repositories.models import Repository, RepositoryVersion, SourceFile, Workspace
from sqlalchemy.orm import sessionmaker
from sqlalchemy.schema import CreateSchema, DropSchema


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=18006)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--lantern", action="store_true")
    parser.add_argument("--director", action="store_true")
    args = parser.parse_args()
    if args.director and not args.lantern:
        parser.error("--director requires --lantern")
    os.environ["UNDERSTOOD_ALLOW_SOURCE_SHARING"] = "false"
    os.environ["UNDERSTOOD_ALLOW_CHATGPT_SOURCE_SHARING"] = "false"
    temp = args.output.resolve() / f"notes-{uuid4().hex[:8]}"
    temp.mkdir(parents=True)

    def git(*args):
        return subprocess.check_output(
            [
                "git",
                "-c",
                "user.name=V4 fixture",
                "-c",
                "user.email=fixture@example.invalid",
                *args,
            ],
            cwd=temp,
        )

    git("init", "-q")
    engine = get_engine()
    schema = f"v4_notes_{uuid4().hex}"
    isolated = engine.execution_options(schema_translate_map={None: schema})
    factory = sessionmaker(isolated, expire_on_commit=False)

    def session_override():
        with factory.begin() as db:
            yield db

    app.dependency_overrides[session] = session_override
    with engine.begin() as connection:
        connection.execute(CreateSchema(schema))
    try:
        Base.metadata.create_all(isolated)
        with factory.begin() as db:
            ws = Workspace(slug="local")
            db.add(ws)
            db.flush()
            repo = Repository(
                workspace_id=ws.id,
                source_kind="local",
                source_key=f"local:{temp}",
                name="Field Notes",
            )
            db.add(repo)
            db.flush()
            for index, predicate in enumerate(("", "not ")):
                path = "notes.py"
                (temp / path).write_text(
                    "from fastapi import FastAPI\n\napp = FastAPI()\n\n"
                    "@app.get('/notes')\ndef notes():\n"
                    "    items = [{'archived': False}, {'archived': True}]\n"
                    f"    return [note for note in items if {predicate}note['archived']]\n",
                    encoding="utf-8",
                )
                (temp / "README.md").write_text(
                    "# Field Notes\n\nAn example service that returns a filtered list of notes.\n",
                    encoding="utf-8",
                )
                git("add", path, "README.md")
                git(
                    "commit",
                    "-qm",
                    "Keep archived notes" if index == 0 else "Keep active notes",
                )
                sha = git("rev-parse", "HEAD").decode().strip()
                files = discover(
                    [
                        (name, git("show", f"HEAD:{name}"))
                        for name in (path, "README.md")
                    ],
                    DEFAULT_LIMITS,
                    Deadline(30),
                )
                version = RepositoryVersion(
                    repository_id=repo.id,
                    commit_sha=sha,
                    published_at=datetime.now(UTC) + timedelta(seconds=index),
                )
                db.add(version)
                db.flush()
                db.add_all(
                    SourceFile(
                        version_id=version.id,
                        path=item.path,
                        language=item.language,
                        text=item.text,
                        content_hash=item.content_hash,
                    )
                    for item in files
                )
                db.flush()
                _prepare(Snapshot(repo.source_key, repo.name, None, sha, files))(
                    db, version.id
                )
                print(f"Indexed {sha[:12]} as {version.id}", flush=True)
            ts = temp / "dispatch"
            ts.mkdir()
            ts_sources = {
                "package.json": '{"name":"dispatch-desk","dependencies":{"express":"^5"}}\n',
                "src/dispatch.ts": """import express from 'express'
import { normalize } from './normalize'
const app = express()
app.get('/dispatch', dispatch)
export function dispatch(request, response) {
  const input = request.query.label
  if (typeof input !== 'string') return response.sendStatus(400)
  return response.json({ label: normalize(input) })
}
""",
                "src/queue.ts": """import express from 'express'
const app = express()
app.get('/queue', queueStatus)
const pending: string[] = []
export function queueStatus(request, response) {
  return response.json({ waiting: pending.length })
}
""",
                "src/cache.ts": """import express from 'express'
import { normalize } from './normalize'
const app = express()
app.get('/cache', cachedLabels)
const labels = new Map<string, string>()
export function cachedLabels(request, response) {
  const input = String(request.query.label)
  const saved = labels.get(input)
  if (saved !== undefined) return response.json({ label: saved })
  const label = normalize(input)
  labels.set(input, label)
  return response.json({ label })
}
""",
                "src/remote.ts": """import express from 'express'
const app = express()
app.get('/remote', remoteStatus)
export async function remoteStatus(request, response) {
  const url = process.env.STATUS_URL
  if (!url) return response.sendStatus(503)
  const remote = await fetch(url)
  return response.sendStatus(remote.status)
}
""",
                "src/normalize.ts": """export function normalize(input: string) {
  return input.trim().toLowerCase()
}
""",
                "README.md": "# Dispatch desk\n\nNormalizes incoming labels.\n",
            }

            def publish(directory, name, sources):
                git("init", "-q", str(directory))
                for path, content in sources.items():
                    file = directory / path
                    file.parent.mkdir(exist_ok=True, parents=True)
                    file.write_text(content, encoding="utf-8")
                git("-C", str(directory), "add", ".")
                git("-C", str(directory), "commit", "-qm", f"Index {name}")
                sha = git("-C", str(directory), "rev-parse", "HEAD").decode().strip()
                repository = Repository(
                    workspace_id=ws.id,
                    source_kind="local",
                    source_key=f"local:{directory}",
                    name=name,
                )
                db.add(repository)
                db.flush()
                revision = RepositoryVersion(
                    repository_id=repository.id,
                    commit_sha=sha,
                    published_at=datetime.now(UTC),
                )
                db.add(revision)
                db.flush()
                indexed = discover(
                    [
                        (path, git("-C", str(directory), "show", f"HEAD:{path}"))
                        for path in sources
                    ],
                    DEFAULT_LIMITS,
                    Deadline(30),
                )
                db.add_all(
                    SourceFile(
                        version_id=revision.id,
                        path=item.path,
                        language=item.language,
                        text=item.text,
                        content_hash=item.content_hash,
                    )
                    for item in indexed
                )
                db.flush()
                _prepare(Snapshot(repository.source_key, name, None, sha, indexed))(
                    db, revision.id
                )
                print(f"Indexed {name} {sha[:12]} as {revision.id}", flush=True)
                return repository

            publish(ts, "Dispatch Desk", ts_sources)
            ledger = temp / "ledger"
            ledger.mkdir()
            publish(
                ledger,
                "Workshop Ledger",
                {
                    "README.md": "# Workshop Ledger\n\nWorkshop Ledger adds supplied material quantities.\n",
                    "workshop/__init__.py": "from .inventory import count_materials\n",
                    "workshop/inventory.py": "def count_materials(quantities):\n    return sum(quantities)\n",
                },
            )
            if args.lantern:
                lantern = temp / "lantern"
                lantern.mkdir()
                lantern_repo = publish(
                    lantern,
                    "Lantern Library",
                    {
                        "README.md": "# Lantern Library\n\nChoose a reading list for a named shelf.\n",
                        "src/shelves.ts": (
                            "import express from 'express';\n"
                            "import { findShelf } from './catalog';\n"
                            "const app = express();\n"
                            "export function showShelf(req, res) {\n"
                            "  const shelf = findShelf(req.params.name);\n"
                            "  if (!shelf) return res.status(404).json({ error: 'Unknown shelf' });\n"
                            "  return res.json({ books: shelf });\n"
                            "}\n"
                            "app.get('/shelves/:name', showShelf);\n"
                        ),
                        "src/catalog.ts": (
                            "const shelves: Record<string, string[]> = {"
                            " moon: ['Night Watch'], shore: ['Found at Sea']"
                            " };\n"
                            "export function findShelf(name: string) {\n"
                            "  return Object.hasOwn(shelves, name) ? shelves[name] : undefined;\n"
                            "}\n"
                        ),
                    },
                )
                if args.director:
                    from v45_director_fixture import enable

                    lantern_repo.allow_remote_source = True
                    enable(factory, lantern_repo.id)
        uvicorn.run(app, host="127.0.0.1", port=args.port)
    finally:
        with engine.begin() as connection:
            connection.execute(DropSchema(schema, cascade=True))


if __name__ == "__main__":
    main()
