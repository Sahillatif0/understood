"""Serve authorized local Git revisions in an isolated, provider-disabled schema."""

import argparse
import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import uvicorn
from app.core.database import Base, get_engine
from app.core.http import session
from app.ingestion.discovery import candidate, discover, validate_path
from app.ingestion.models import DEFAULT_LIMITS, Deadline, Snapshot
from app.ingestion.worker import _prepare
from app.main import app
from app.repositories.models import Repository, RepositoryVersion, SourceFile, Workspace
from sqlalchemy.orm import sessionmaker
from sqlalchemy.schema import CreateSchema, DropSchema


def indexed_files(directory: Path, revision: str):
    def git(*args):
        return subprocess.check_output(
            ["git", "-c", f"safe.directory={directory.as_posix()}", *args],
            cwd=directory,
        )

    sha = git("rev-parse", "--verify", f"{revision}^{{commit}}").decode().strip()
    tree = git("ls-tree", "-r", "-l", "-z", sha)

    def entries():
        for entry in tree.split(b"\0"):
            if not entry:
                continue
            info, raw_path = entry.split(b"\t", 1)
            mode, kind, blob, size = info.decode().split()
            if kind != "blob" or mode not in {"100644", "100755"}:
                continue
            path = raw_path.decode("utf-8")
            if not candidate(path, int(size), DEFAULT_LIMITS):
                continue
            validate_path(path)
            yield path, git("cat-file", "blob", blob)

    return sha, discover(entries(), DEFAULT_LIMITS, Deadline(180))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=18010)
    parser.add_argument(
        "--repo",
        nargs=3,
        action="append",
        required=True,
        metavar=("NAME", "PATH", "REV"),
    )
    args = parser.parse_args()
    os.environ["UNDERSTOOD_ALLOW_SOURCE_SHARING"] = "false"
    os.environ["UNDERSTOOD_ALLOW_CHATGPT_SOURCE_SHARING"] = "false"
    engine = get_engine()
    schema = f"v4_real_{uuid4().hex}"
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
            workspace = Workspace(slug="local")
            db.add(workspace)
            db.flush()
            for name, path, revision in args.repo:
                sha, files = indexed_files(Path(path).resolve(strict=True), revision)
                key = f"offline-evaluation:{name}"
                repo = Repository(
                    workspace_id=workspace.id,
                    source_kind="local",
                    source_key=key,
                    name=name,
                )
                db.add(repo)
                db.flush()
                version = RepositoryVersion(
                    repository_id=repo.id,
                    commit_sha=sha,
                    published_at=datetime.now(UTC),
                )
                db.add(version)
                db.flush()
                db.add_all(
                    SourceFile(
                        version_id=version.id,
                        path=file.path,
                        language=file.language,
                        text=file.text,
                        content_hash=file.content_hash,
                    )
                    for file in files
                )
                db.flush()
                _prepare(Snapshot(key, name, None, sha, files))(db, version.id)
                print(f"{name}: {sha} / {len(files)} indexed files", flush=True)
        uvicorn.run(app, host="127.0.0.1", port=args.port)
    finally:
        with engine.begin() as connection:
            connection.execute(DropSchema(schema, cascade=True))


if __name__ == "__main__":
    main()
