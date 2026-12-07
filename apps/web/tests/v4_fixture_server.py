"""Serve two real Git revisions indexed through the existing writer, with sharing off."""

import argparse
import os
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import uvicorn
from sqlalchemy.orm import sessionmaker
from sqlalchemy.schema import CreateSchema, DropSchema

from app.core.database import Base, get_engine
from app.core.http import session
from app.ingestion.discovery import discover
from app.ingestion.models import DEFAULT_LIMITS, Deadline, Snapshot
from app.ingestion.worker import _prepare
from app.main import app
from app.repositories.models import Repository, RepositoryVersion, SourceFile, Workspace


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=18006)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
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
        uvicorn.run(app, host="127.0.0.1", port=args.port)
    finally:
        with engine.begin() as connection:
            connection.execute(DropSchema(schema, cascade=True))


if __name__ == "__main__":
    main()
