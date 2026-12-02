import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import sessionmaker
from sqlalchemy.schema import CreateSchema, DropSchema

from app.core.database import Base, get_engine
from app.ingestion.jobs import (
    MAX_ATTEMPTS,
    Claim,
    claim_next,
    enqueue_import,
    enqueue_reindex,
    fail_job,
    publish_snapshot,
    scoped_job,
)
from app.ingestion.models import IngestionError, Language, Snapshot, SourceFile
from app.ingestion.worker import run_once
from app.repositories import models

pytestmark = pytest.mark.skipif(
    not os.getenv("UNDERSTOOD_TEST_DATABASE"), reason="Requires a PostgreSQL integration database."
)

URL = "https://github.com/example/job-fixture"
SNAPSHOT = Snapshot(
    "github:example/job-fixture",
    "job-fixture",
    "main",
    "a" * 40,
    (SourceFile("hello.py", Language.PYTHON, "hello = 1", "b" * 64),),
)


@pytest.fixture
def factory():
    engine = get_engine()
    schema = f"test_jobs_{uuid4().hex}"
    isolated = engine.execution_options(schema_translate_map={None: schema})
    with engine.begin() as connection:
        connection.execute(CreateSchema(schema))
    try:
        Base.metadata.create_all(isolated)
        yield sessionmaker(isolated, expire_on_commit=False)
    finally:
        with engine.begin() as connection:
            connection.execute(DropSchema(schema, cascade=True))


def _claim(factory: sessionmaker) -> Claim:
    with factory.begin() as session:
        claim = claim_next(session)
    assert claim is not None
    return claim


def _expire(factory: sessionmaker, claim: Claim) -> None:
    with factory.begin() as session:
        session.execute(
            update(models.IngestionJob)
            .where(models.IngestionJob.id == claim.id)
            .values(lease_expires_at=datetime.now(UTC) - timedelta(minutes=1))
        )


def test_distinct_claims_skip_locked_jobs(factory: sessionmaker) -> None:
    with factory.begin() as session:
        first = enqueue_import(session, URL)
        assert enqueue_import(session, URL).id == first.id
        second = enqueue_import(session, "https://github.com/example/second-job-fixture")
    with factory.begin() as worker_one:
        claim_one = claim_next(worker_one)
        assert claim_one is not None
        with factory.begin() as worker_two:
            claim_two = claim_next(worker_two)
            assert claim_two is not None
        assert {claim_one.id, claim_two.id} == {first.id, second.id}


def test_expired_claim_is_fenced_and_eventually_fails(factory: sessionmaker) -> None:
    with factory.begin() as session:
        job = enqueue_import(session, URL)
    first = _claim(factory)
    _expire(factory, first)
    claim = _claim(factory)
    assert first.id == claim.id
    assert first.token != claim.token
    with factory.begin() as session:
        assert not fail_job(session, first, "Superseded error")
        assert not publish_snapshot(session, first, SNAPSHOT)
    for _ in range(MAX_ATTEMPTS - 2):
        _expire(factory, claim)
        claim = _claim(factory)
    _expire(factory, claim)
    with factory.begin() as session:
        assert claim_next(session) is None
        failed = scoped_job(session, job.id)
        assert failed is not None
        assert failed.status == "failed"
        assert failed.attempt == MAX_ATTEMPTS
        assert failed.claim_token is None


def test_repeat_sha_reuses_version_and_keeps_previous_publication(factory: sessionmaker) -> None:
    with factory.begin() as session:
        first = enqueue_import(session, URL)
    claim = _claim(factory)
    with factory.begin() as session:
        assert publish_snapshot(session, claim, SNAPSHOT)
    with factory.begin() as session:
        successful = scoped_job(session, first.id)
        assert successful is not None
        version_id = successful.version_id
        assert version_id is not None
        assert enqueue_reindex(session, first.repository_id) is not None
        assert session.get(models.RepositoryVersion, version_id).published_at is not None
    retry = _claim(factory)
    with factory.begin() as session:
        assert publish_snapshot(session, retry, SNAPSHOT)
    with factory.begin() as session:
        repeated = scoped_job(session, retry.id)
        assert repeated is not None
        assert repeated.version_id == version_id
        assert session.scalar(select(func.count()).select_from(models.SourceFile)) == 1
        assert session.scalar(select(func.count()).select_from(models.RepositoryVersion)) == 1


def test_worker_reports_safe_error_and_retry_copies_branch(
    factory: sessionmaker, monkeypatch: pytest.MonkeyPatch
) -> None:
    branch = "team/test"

    def unavailable(url, *, branch):
        raise IngestionError("GitHub could not find this public repository or branch.")

    monkeypatch.setattr("app.ingestion.worker.load_github_snapshot", unavailable)
    with factory.begin() as session:
        job = enqueue_import(session, URL, branch=branch)
    assert run_once(factory)
    with factory.begin() as session:
        failed = scoped_job(session, job.id)
        assert failed is not None
        assert failed.error_message == "GitHub could not find this public repository or branch."
        retry = enqueue_reindex(session, failed.repository_id)
        assert retry is not None
        assert retry.branch == branch


def test_projection_failure_rolls_back_all_snapshot_rows(
    factory: sessionmaker, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.ingestion.worker.load_github_snapshot", lambda *a, **kw: SNAPSHOT)
    with factory.begin() as session:
        job = enqueue_import(session, URL)

    def write_projection(session, version_id):
        assert session.get(models.RepositoryVersion, version_id) is not None
        raise ValueError("source or credentials in an internal failure")

    assert run_once(factory, prepare_projection=lambda snapshot: write_projection)
    with factory.begin() as session:
        failed = scoped_job(session, job.id)
        assert failed is not None
        assert failed.status == "failed"
        assert failed.error_message == "Indexing failed. Retry the repository import."
        assert session.scalar(select(func.count()).select_from(models.SourceFile)) == 0
        assert session.scalar(select(func.count()).select_from(models.RepositoryVersion)) == 0


def test_deleted_job_cannot_publish(factory: sessionmaker) -> None:
    with factory.begin() as session:
        job = enqueue_import(session, URL)
    claim = _claim(factory)
    with factory.begin() as session:
        session.execute(delete(models.Repository).where(models.Repository.id == job.repository_id))
    with factory.begin() as session:
        assert scoped_job(session, job.id) is None
        assert not publish_snapshot(session, claim, SNAPSHOT)
