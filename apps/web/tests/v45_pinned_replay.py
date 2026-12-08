"""Reopen the existing three-repository offline index and the saved compact mock."""

import argparse
import json
import os
import re
from pathlib import Path
from uuid import UUID


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=18016)
    parser.add_argument("--recordings", type=Path, default=Path("test-results/v4/real-world"))
    args = parser.parse_args()
    os.environ["UNDERSTOOD_ALLOW_SOURCE_SHARING"] = "false"
    os.environ["UNDERSTOOD_ALLOW_CHATGPT_SOURCE_SHARING"] = "false"

    import uvicorn
    from fastapi.responses import JSONResponse
    from sqlalchemy import inspect, select
    from sqlalchemy.orm import sessionmaker

    from app.core.database import get_engine
    from app.core.http import fail, session
    from app.experience.models import Briefing
    from app.intelligence import providers
    from app.main import app
    from app.repositories.models import Repository, RepositoryVersion
    from app.retrieval import proposal_lessons, routes
    from app.retrieval.answers import Answer

    historical = json.loads((args.recordings / "final-live/live-1.json").read_text("utf-8"))
    parts = historical["path"].split("/")
    repo_id, version_id, proposal_id = UUID(parts[4]), UUID(parts[6]), parts[-1]
    mock = json.loads(
        (args.recordings / "compact-teaching-experiment/mock.json").read_text("utf-8")
    )["response"]
    engine = get_engine()
    matches = []
    for schema in inspect(engine).get_schema_names():
        if re.fullmatch(r"v4_real_[a-f0-9]{32}", schema):
            candidate = engine.execution_options(schema_translate_map={None: schema})
            with candidate.connect() as connection:
                if repo_id in connection.scalars(select(Repository.id)).all():
                    matches.append(candidate)
    if len(matches) != 1:
        parser.error("The original pinned offline database schema is unavailable.")
    factory = sessionmaker(matches[0], expire_on_commit=False)
    with factory() as db:
        expected = json.loads((args.recordings / "indexed.json").read_text("utf-8"))
        rows = list(db.execute(select(Repository, RepositoryVersion).join(
            RepositoryVersion, Repository.id == RepositoryVersion.repository_id
        )))
        assert {repo.name: ver.commit_sha for repo, ver in rows} == {
            name: spec["ref"] for name, spec in expected.items()
        }
        assert all(repo.source_kind == "local" and not repo.allow_remote_source for repo, _ in rows)
        cached = [
            document for document in db.scalars(
                select(Briefing.document).where(
                    Briefing.version_id == version_id,
                    Briefing.key.startswith("proposal-lesson-compact:"),
                )
            )
            if document.get("answer") == mock["answer"] and document.get("citations") == mock["citations"]
        ]
        if len(cached) != 1:
            parser.error("The locally saved, previously validated compact mock is unavailable.")
        answer = Answer.model_validate(cached[0])
        assert answer.lesson_status == "generated" and answer.claims
        answer.cached = True
        answer.diagnostics = {"generation_attempts": 0, "cache": "hit", "fixture": "compact mock"}

    def session_override():
        with factory.begin() as db:
            yield db

    def saved_mock(db, repository, revision, proposal, **kwargs):
        if (repository, revision, proposal) != (repo_id, version_id, proposal_id):
            raise fail(404, "fixture_unavailable", "No reviewed mock is available.")
        return answer

    @app.middleware("http")
    async def read_only_browser_fixture(request, call_next):
        if request.method != "GET" and (
            request.method != "POST" or request.url.path != historical["path"]
        ):
            return JSONResponse({"message": "This replay is offline and read-only."}, status_code=405)
        return await call_next(request)

    routes.configured_embedder = lambda: None
    routes.configured_v3_generator = lambda: None
    proposal_lessons.configured_v3_generator = lambda: None
    routes.teach_proposal = saved_mock
    assert not providers.provider_settings().allow_source_sharing
    app.dependency_overrides[session] = session_override
    uvicorn.run(app, host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
