import os
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import sessionmaker
from sqlalchemy.schema import CreateSchema, DropSchema

from app.architecture.models import FileAnalysisCache
from app.core.database import Base, get_engine
from app.experience.models import Briefing  # noqa: F401
from app.ingestion.jobs import (
    MAX_ATTEMPTS,
    Claim,
    claim_next,
    enqueue_import,
    enqueue_local_import,
    enqueue_reindex,
    fail_job,
    publish_snapshot,
    scoped_job,
)
from app.ingestion.models import IngestionError, Language, Snapshot, SourceFile, WorkingTreeSnapshot
from app.ingestion.worker import INDEX_REVISION, _prepare, run_once
from app.learning.models import ConceptEvidence, LearningEvent
from app.repositories import models
from app.retrieval.models import CodeChunk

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


def test_development_generation_is_explicit_and_shared(factory, monkeypatch):
    from copy import deepcopy

    from app.intelligence import development

    monkeypatch.setattr("app.intelligence.generation_budget.get_session_factory", lambda: factory)
    with factory.begin() as db:
        job = enqueue_import(db, URL)
        version = models.RepositoryVersion(repository_id=job.repository_id, commit_sha="a" * 40)
        db.add(version)
        db.flush()

    comparison = {
        "baseline_id": "example",
        "groups": [
            {
                "id": "change",
                "title": "Returns records",
                "kind": "modified",
                "routes": {},
                "symbols": {},
                "limitations": [],
                "evidence": [
                    {"id": "before", "side": "before", "content": "return item.id"},
                    {"id": "after", "side": "after", "content": "return item"},
                ],
            }
        ],
    }

    class OfflineModel:
        calls = 0

        def generate_json_schema(self, *_args, **_kwargs):
            self.calls += 1
            return {
                "explanations": [
                    {
                        "group_id": "change",
                        "what_changed": "Return shape changed.",
                        "before": "Returns the ID.",
                        "after": "Returns the object.",
                        "implementation": "The return expression now evaluates the object.",
                        "significance": "Callers can receive more than the identifier.",
                        "uncertainty": "",
                        "before_ids": ["before"],
                        "after_ids": ["after"],
                    }
                ]
            }

    model = OfflineModel()
    with factory.begin() as db:
        preview = development.explain_changes(db, version, deepcopy(comparison), generator=model)
        assert preview["generation"]["usage"]["requests"] == model.calls == 0
        generated = development.explain_changes(
            db,
            version,
            deepcopy(comparison),
            generate=True,
            generator=model,
        )
        assert generated["generation"]["status"] == "generated"
    with factory.begin() as db:
        reopened = development.explain_changes(
            db,
            version,
            deepcopy(comparison),
            generate=True,
            generator=model,
        )
        assert reopened["generation"]["status"] == "cached"
        assert reopened["generation"]["usage"]["requests"] == 0 and model.calls == 1


def test_contextual_practice_persists_and_detects_changed_evidence(factory, monkeypatch):
    from app.learning import contextual, grounded
    from app.learning.models import LearningEvent
    from app.learning.routes import ActivityAction, ReflectionAttempt, contextual_activity

    class Model:
        calls = 0

        def generate_json_schema(self, _prompt, payload, _schema, **_kwargs):
            self.calls += 1
            citation = payload["evidence"][0]["id"]
            if "answer" in payload:
                return {
                    "results": [
                        {"id": key, "status": "met", "explanation": "Identifies the filter."}
                        for key in payload["criteria"]
                    ],
                    "feedback": "Explains which elements are kept.",
                    "next_step": "Compare the result without its filter.",
                    "evidence_ids": [citation],
                }
            return {
                "meaning": "A comprehension builds a collection from iteration.",
                "why": "Express a filter without a separate accumulator.",
                "tradeoffs": ["Complex expressions can be hard to read."],
                "misconceptions": ["A list comprehension does not mutate the input sequence."],
                "example": "Filtering [1, 2] for even numbers produces [2].",
                "observations": [
                    {"text": "The function filters its inputs.", "evidence_ids": [citation]}
                ],
                "walkthrough": [
                    {
                        "text": "Each item passes through the condition before inclusion.",
                        "evidence_ids": [citation],
                    }
                ],
                "alternatives": ["An explicit loop can be clearer when steps are complex."],
                "what_if": "What might change if the comparison operator were inverted?",
                "exercise": "What does the filter keep and what changes if it is removed?",
                "hint": "Inspect the condition after if.",
                "criteria": [
                    "Identify what the condition keeps.",
                    "Explain removal of the filter.",
                ],
                "limitations": [],
            }

    model = Model()
    monkeypatch.setattr("app.intelligence.generation_budget.get_session_factory", lambda: factory)
    monkeypatch.setattr(grounded, "configured_v3_generator", lambda: model)
    with factory.begin() as db:
        job = enqueue_import(db, URL)
        repo_id = job.repository_id

        def add_version(index, op, published_at):
            source = f"def keep(values):\n    return [n for n in values if n {op} 0]\n"
            file = SourceFile(
                "filter.py", Language.PYTHON, source, sha256(source.encode()).hexdigest()
            )
            version = models.RepositoryVersion(
                repository_id=repo_id,
                commit_sha=str(index) * 40,
                published_at=published_at,
            )
            db.add(version)
            db.flush()
            db.add(
                models.SourceFile(
                    version_id=version.id,
                    path=file.path,
                    language=file.language,
                    content_hash=file.content_hash,
                    text=file.text,
                )
            )
            db.flush()
            _prepare(
                Snapshot(SNAPSHOT.source_key, SNAPSHOT.name, "main", version.commit_sha, (file,))
            )(
                db,
                version.id,
            )
            return version

        old = add_version(1, ">", datetime.now(UTC) - timedelta(minutes=10))
    with factory.begin() as db:
        lesson = contextual.lesson_view(db, old, "comprehensions", "filter.py", 2)
        assert model.calls == 0 and lesson["evidence"][0]["version_id"] == str(old.id)
        for _ in range(2):
            state = contextual_activity(
                repo_id, old.id, "comprehensions", ActivityAction(action="explored"), db
            )
        assert state["states"]["comprehensions"] == "explored"
        assert len(list(db.scalars(select(LearningEvent)))) == 1
        lesson = contextual.lesson_view(db, old, "comprehensions", "filter.py", 2, generate=True)
        assert "criteria" not in lesson["generation"]["data"]
    with factory.begin() as db:
        lesson = contextual.lesson_view(db, old, "comprehensions")
        assert lesson["generation"]["cached"] and model.calls == 1
        attempt = ReflectionAttempt(
            attempt_id=uuid4(),
            exercise_id=lesson["exercise"]["id"],
            answer="Keeps positive numbers. Without it all inputs are returned.",
            evaluate=True,
        )
        result = contextual.submit_reflection(db, old, "comprehensions", attempt)
        assert result["details"]["evaluation"]["data"]["outcome"] == "correct"
    with factory.begin() as db:
        new = add_version(2, "<", datetime.now(UTC))
        repeated = contextual.submit_reflection(db, old, "comprehensions", attempt)
        assert repeated["details"]["evaluation"]["usage"]["requests"] == 0 and model.calls == 2
        state = contextual.knowledge_activity(db, new)
        assert state["states"]["comprehensions"] == "demonstrated"
        assert state["reviews"][0]["reason"] == "source_changed"
        after = contextual_activity(
            repo_id, new.id, "comprehensions", ActivityAction(action="postponed"), db
        )
        assert not after["reviews"]


def test_contextual_review_does_not_treat_missing_details_as_misconceptions():
    from app.learning.contextual import validate_feedback

    criteria = {"1": "Describe iteration.", "2": "Describe the filter."}
    evidence = [{"id": "E1"}]
    raw = {
        "feedback": "Describe what the source does.",
        "next_step": "Read the return expression.",
        "evidence_ids": ["E1"],
        "results": [
            {"id": key, "status": "missing", "explanation": "The answer does not address this."}
            for key in criteria
        ],
    }
    validated, _ = validate_feedback(raw, criteria, evidence)
    assert validated["outcome"] == "insufficient_information"
    raw["results"][0]["status"] = "contradicted"
    assert validate_feedback(raw, criteria, evidence)[0]["outcome"] == "incorrect"
    raw["evidence_ids"] = ["other-version"]
    with pytest.raises(ValueError, match="criterion or citation"):
        validate_feedback(raw, criteria, evidence)


def test_local_worker_publishes_distinct_snapshots_and_reuses_unchanged(
    factory: sessionmaker, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    root = tmp_path.resolve()
    monkeypatch.setattr("app.ingestion.jobs.authorized_local_root", lambda _: root)
    monkeypatch.setattr("app.ingestion.worker.authorized_local_root", lambda _: root)
    with factory.begin() as db:
        first = enqueue_local_import(db, str(root))
        assert enqueue_local_import(db, str(root)).id == first.id
        repository = db.get(models.Repository, first.repository_id)
        key = repository.source_key

    def snapshot(text, digest):
        return WorkingTreeSnapshot(
            key,
            root.name,
            str(root),
            "main",
            "a" * 40,
            digest * 64,
            (SourceFile("app.py", Language.PYTHON, text, sha256(text.encode()).hexdigest()),),
            ((" M", "app.py", None),),
            git_patches={"staged": [], "unstaged": [{"path": "app.py", "text": text}]},
        )

    current = [snapshot("def value():\n    return 1\n", "b")]
    monkeypatch.setattr("app.ingestion.worker.load_worktree_snapshot", lambda *a, **kw: current[0])
    assert run_once(factory, prepare_projection=_prepare, index_revision=1)
    # A fresh interpreter verifies that reuse does not rely on process memory.
    import subprocess
    import sys

    schema = factory.kw["bind"].get_execution_options()["schema_translate_map"][None]
    script = """
import sys
from hashlib import sha256
from uuid import UUID
from sqlalchemy.orm import Session
from app.architecture.analysis_cache import cached_analyses
from app.core.database import get_engine
from app.ingestion.models import Language, Snapshot, SourceFile
engine = get_engine().execution_options(schema_translate_map={None: sys.argv[1]})
text = 'def value():\\n    return 1\\n'
source = SourceFile('app.py', Language.PYTHON, text, sha256(text.encode()).hexdigest())
snapshot = Snapshot('local:test', 'test', 'main', 'a' * 40, (source,))
with Session(engine) as db:
    _, reused = cached_analyses(db, UUID(sys.argv[2]), snapshot)
    print(reused)
"""
    process = subprocess.run(
        [sys.executable, "-c", script, schema, str(first.repository_id)],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    assert process.stdout.strip() == "1"
    with factory.begin() as db:
        first_version = scoped_job(db, first.id).version_id
        second = enqueue_reindex(db, first.repository_id)
    assert run_once(factory, prepare_projection=_prepare, index_revision=1)
    with factory.begin() as db:
        assert scoped_job(db, second.id).version_id == first_version
        assert scoped_job(db, second.id).indexing_metrics["reused"] == 1
        unchanged = scoped_job(db, second.id).comparison
        assert unchanged["previous_version_id"] == str(first_version)
        assert unchanged["files"]["modified"] == []
        assert db.scalar(select(func.count()).select_from(FileAnalysisCache)) == 1
        third = enqueue_reindex(db, first.repository_id)
    current[0] = snapshot(
        "def value():\n    return 2\n\n@router.get('/items')\ndef items():\n    return []\n", "c"
    )
    assert run_once(factory, prepare_projection=_prepare, index_revision=1)
    with factory.begin() as db:
        third_version = scoped_job(db, third.id).version_id
        assert third_version != first_version
        assert db.get(models.RepositoryVersion, first_version).commit_sha == "a" * 40
        assert db.get(models.RepositoryVersion, third_version).snapshot_hash == "c" * 64
        current_version = db.get(models.RepositoryVersion, third_version)
        assert current_version.indexing_metrics["parsed"] == 1
        assert current_version.change_inventory["files"]["modified"] == ["app.py"]
        assert current_version.change_inventory["symbols"]["modified"] == [["app.py", "value"]]
        assert current_version.change_inventory["symbols"]["added"] == [["app.py", "items"]]
        assert current_version.change_inventory["routes"]["added"] == [["app.py", "GET", "/items"]]
        assert "-    return 1" in current_version.change_inventory["source_diffs"]["app.py"]["text"]
        assert current_version.change_inventory["git_patches"] == current[0].git_patches
        assert "after" in current_version.change_inventory["potentially_affected"]
        assert db.scalar(select(func.count()).select_from(models.SourceFile)) == 2
        assert db.scalar(select(func.count()).select_from(FileAnalysisCache)) == 2
        old_source = db.scalar(
            select(models.SourceFile).where(models.SourceFile.version_id == first_version)
        )
        assert old_source.text == "def value():\n    return 1\n"
        enqueue_reindex(db, first.repository_id)
    assert run_once(factory, prepare_projection=_prepare, index_revision=1)
    with factory.begin() as db:
        from app.experience import routes

        monkeypatch.setattr(routes, "explain_changes", lambda db, target, result, **kw: result)
        changes = routes._development(db, first.repository_id, third_version, None, generate=False)
        assert changes["baseline_id"] == str(first_version)
        revert = enqueue_reindex(db, first.repository_id)

    current[0] = snapshot("def value():\n    return 1\n", "b")
    assert run_once(factory, prepare_projection=_prepare, index_revision=1)
    with factory.begin() as db:
        reverted = scoped_job(db, revert.id)
        assert reverted.version_id == first_version
        assert reverted.comparison["previous_version_id"] == str(third_version)
        assert reverted.comparison["files"]["modified"] == ["app.py"]
        assert "source_diffs" not in reverted.comparison
        assert "git_patches" not in reverted.comparison
        original = db.get(models.RepositoryVersion, first_version)
        assert original.change_inventory["previous_version_id"] is None

        from app.experience import routes
        from app.repositories.routes import repository

        summary = repository(first.repository_id, db)
        assert summary.latest_version.change_inventory == reverted.comparison
        monkeypatch.setattr(routes, "explain_changes", lambda db, target, result, **kw: result)
        changes = routes._development(db, first.repository_id, first_version, None, generate=False)
        assert changes["baseline_id"] == str(third_version)
        assert changes["target_id"] == str(first_version)
        enqueue_reindex(db, first.repository_id)
    assert run_once(factory, prepare_projection=_prepare, index_revision=1)
    with factory.begin() as db:
        changes = routes._development(db, first.repository_id, first_version, None, generate=False)
        assert changes["baseline_id"] == str(third_version)
        fourth = enqueue_reindex(db, first.repository_id)

    def fail_fetch(*args, **kwargs):
        raise IngestionError("Local snapshot is unavailable.")

    monkeypatch.setattr("app.ingestion.worker.load_worktree_snapshot", fail_fetch)
    assert run_once(factory, prepare_projection=_prepare, index_revision=1)
    with factory.begin() as db:
        assert scoped_job(db, fourth.id).status == "failed"
        assert db.get(models.RepositoryVersion, third_version).published_at is not None
        assert db.scalar(select(func.count()).select_from(models.RepositoryVersion)) == 2


def test_concurrent_local_requests_share_one_active_job(factory, monkeypatch, tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    root = tmp_path.resolve()
    monkeypatch.setattr("app.ingestion.jobs.authorized_local_root", lambda _: root)
    barrier = Barrier(2)

    def enqueue():
        with factory.begin() as db:
            barrier.wait(timeout=10)
            return enqueue_local_import(db, str(root)).id

    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = list(pool.map(lambda _: enqueue(), range(2)))
    assert jobs[0] == jobs[1]


def test_unrelated_worktree_change_reuses_source_validated_walkthrough(
    factory, monkeypatch, tmp_path
):
    from app.intelligence.generation import trace_feature

    root = tmp_path.resolve()
    monkeypatch.setattr("app.ingestion.jobs.authorized_local_root", lambda _: root)
    monkeypatch.setattr("app.ingestion.worker.authorized_local_root", lambda _: root)
    monkeypatch.setattr("app.intelligence.generation_budget.get_session_factory", lambda: factory)
    with factory.begin() as db:
        job = enqueue_local_import(db, str(root))
        key = db.get(models.Repository, job.repository_id).source_key

    def src(path, text):
        return SourceFile(path, Language.PYTHON, text, sha256(text.encode()).hexdigest())

    def snapshot(value, digest, stable_value=1):
        return WorkingTreeSnapshot(
            key,
            root.name,
            str(root),
            "main",
            "a" * 40,
            digest * 64,
            (
                src("stable.py", f"def stable():\n    return {stable_value}\n"),
                src("other.py", f"def other():\n    return {value}\n"),
            ),
            (),
        )

    current = [snapshot(1, "b")]
    monkeypatch.setattr("app.ingestion.worker.load_worktree_snapshot", lambda *a, **kw: current[0])
    assert run_once(factory, prepare_projection=_prepare, index_revision=1)
    with factory.begin() as db:
        first_version = scoped_job(db, job.id).version_id
        second = enqueue_reindex(db, job.repository_id)
    current[0] = snapshot(2, "c")
    assert run_once(factory, prepare_projection=_prepare, index_revision=1)
    with factory.begin() as db:
        second_version = scoped_job(db, second.id).version_id

    class Generator:
        calls = 0

        def generate_json_schema(self, system, payload, schema, **kwargs):
            self.calls += 1
            evidence = payload["evidence"][0]["id"]
            aspects = payload["aspects"]
            return {
                "title": "Stable",
                "summary": {"text": "Returns 1.", "evidence_ids": [evidence], "support": "direct"},
                "steps": [
                    {
                        "id": "s",
                        "title": "Return",
                        "simple_explanation": "Returns 1.",
                        "technical_explanation": "Returns 1.",
                        "why_it_matters": "The value is returned.",
                        "evidence_ids": [evidence],
                        "aspect_ids": [a["id"] for a in aspects],
                        "concepts": [],
                        "support": "direct",
                    }
                ],
                "success_paths": [],
                "failure_paths": [],
                "engineering_decisions": [],
                "concepts": [],
                "coverage": [
                    {
                        "aspect_id": a["id"],
                        "status": "covered",
                        "evidence_ids": a["evidence_ids"],
                        "explanation": "Returns 1.",
                    }
                    for a in aspects
                ],
                "limitations": [],
            }

    generator = Generator()
    with factory.begin() as db:
        first = trace_feature(db, job.repository_id, first_version, "stable", generator)
        assert first["data"] and generator.calls == 1
    with factory.begin() as db:
        second_result = trace_feature(
            db, job.repository_id, second_version, "stable", generator, generate=False
        )
        assert second_result["cache_hit"] and second_result["usage"]["requests"] == 0
        assert second_result["evidence"][0]["version_id"] == str(second_version)
        assert generator.calls == 1
        third = enqueue_reindex(db, job.repository_id)
    current[0] = snapshot(2, "d", stable_value=3)
    assert run_once(factory, prepare_projection=_prepare, index_revision=1)
    with factory.begin() as db:
        third_version = scoped_job(db, third.id).version_id
        stale = trace_feature(
            db, job.repository_id, third_version, "stable", generator, generate=False
        )
        assert stale["status"] == "not_generated" and not stale["cache_hit"]
        assert generator.calls == 1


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


def test_reindex_repairs_stale_unlinked_concept_evidence_and_preserves_history(
    factory: sessionmaker, monkeypatch: pytest.MonkeyPatch
) -> None:
    from dataclasses import replace

    app_text = "def run():\n    return 1\n"
    test_text = "def test_old():\n    return 0\n"
    snapshot = Snapshot(
        "github:example/job-fixture",
        "job-fixture",
        "main",
        "a" * 40,
        (
            SourceFile("app.py", Language.PYTHON, app_text, sha256(app_text.encode()).hexdigest()),
            SourceFile(
                "tests/test_old.py",
                Language.PYTHON,
                test_text,
                sha256(test_text.encode()).hexdigest(),
            ),
        ),
    )
    monkeypatch.setattr("app.ingestion.worker.load_github_snapshot", lambda *a, **kw: snapshot)

    # A sibling revision with identical files must retain its original chunks.
    sibling = replace(snapshot, commit_sha="b" * 40)
    with factory.begin() as session:
        enqueue_import(session, URL)
    claim = _claim(factory)
    chunk_ids = select(CodeChunk.id).join(models.SourceFile)
    with factory.begin() as session:
        sibling_id = publish_snapshot(session, claim, sibling, _prepare(sibling))
        sibling_chunks = chunk_ids.where(models.SourceFile.version_id == sibling_id)
        original_ids = set(session.scalars(sibling_chunks))
        assert original_ids

    with factory.begin() as session:
        first = enqueue_import(session, URL)
    # Revision 5 could mark a repair complete while retaining stale chunks.
    assert run_once(factory, prepare_projection=_prepare, index_revision=5)

    with factory.begin() as session:
        version_id = scoped_job(session, first.id).version_id
        assert version_id is not None
        assert session.get(models.RepositoryVersion, version_id).index_revision == 5
        session.execute(
            update(CodeChunk)
            .where(
                CodeChunk.file_id.in_(
                    select(models.SourceFile.id).where(models.SourceFile.version_id == version_id)
                )
            )
            .values(symbol="obsolete")
        )
        # This boundary no longer exists, so replacing colliding rows alone is insufficient.
        obsolete = CodeChunk(
            file_id=session.scalar(
                select(models.SourceFile.id).where(
                    models.SourceFile.version_id == version_id, models.SourceFile.path == "app.py"
                )
            ),
            start_line=2,
            end_line=2,
            text="    return 1",
            content_hash=sha256(b"    return 1").hexdigest(),
            search_text="return 1",
        )
        session.add(obsolete)
        # Simulate stale unlinked evidence left by an older ranking/revision.
        stale = ConceptEvidence(
            version_id=version_id,
            concept_id="modules",
            path="tests/stale_unlinked.py",
            start_line=1,
            end_line=1,
            explanation="Stale unlinked evidence.",
            detection_method="static_analysis",
            confidence="direct",
            symbol_id=None,
        )
        event = LearningEvent(
            version_id=version_id,
            concept_id="functions",
            kind="explored",
            details={"focus": "run"},
        )
        session.add_all([stale, event])
        session.flush()
        stale_id = stale.id
        event_id = event.id
        enqueue_reindex(session, first.repository_id)

    assert run_once(factory, prepare_projection=_prepare, index_revision=INDEX_REVISION)

    with factory.begin() as session:
        repaired = session.get(models.RepositoryVersion, version_id)
        assert repaired is not None and repaired.index_revision == INDEX_REVISION
        assert session.get(CodeChunk, obsolete.id) is None
        assert set(session.scalars(sibling_chunks)) == original_ids
        assert session.get(ConceptEvidence, stale_id) is None
        labels = session.scalars(
            select(CodeChunk.symbol)
            .join(models.SourceFile)
            .where(models.SourceFile.version_id == version_id)
        ).all()
        assert "run" in labels and "obsolete" not in labels
        assert session.get(LearningEvent, event_id) is not None
        function_paths = list(
            session.scalars(
                select(ConceptEvidence.path).where(
                    ConceptEvidence.version_id == version_id,
                    ConceptEvidence.concept_id == "functions",
                )
            )
        )
        assert "app.py" in function_paths


def test_github_worker_reuses_same_repo_analysis_cache_without_cross_repo_leakage(
    factory: sessionmaker, monkeypatch: pytest.MonkeyPatch
) -> None:
    stable = "def stable():\n    return 1\n"
    changed_v1 = "def helper():\n    return 10\n"
    changed_v2 = "def helper():\n    return 20\n"

    def src(path: str, text: str) -> SourceFile:
        return SourceFile(path, Language.PYTHON, text, sha256(text.encode()).hexdigest())

    v1 = Snapshot(
        "github:example/job-fixture",
        "job-fixture",
        "main",
        "1" * 40,
        (src("stable.py", stable), src("helper.py", changed_v1)),
    )
    v2 = Snapshot(
        "github:example/job-fixture",
        "job-fixture",
        "main",
        "2" * 40,
        (src("stable.py", stable), src("helper.py", changed_v2)),
    )
    other_url = "https://github.com/example/other-job-fixture"
    other = Snapshot(
        "github:example/other-job-fixture",
        "other-job-fixture",
        "main",
        "3" * 40,
        (src("stable.py", stable),),
    )

    current = [v1]
    monkeypatch.setattr("app.ingestion.worker.load_github_snapshot", lambda *a, **kw: current[0])

    with factory.begin() as session:
        first = enqueue_import(session, URL)
    assert run_once(factory, prepare_projection=_prepare, index_revision=INDEX_REVISION)
    with factory.begin() as session:
        job_one = scoped_job(session, first.id)
        assert job_one.indexing_metrics["files"] == 2
        assert job_one.indexing_metrics["parsed"] == 2
        assert job_one.indexing_metrics["reused"] == 0
        assert session.scalar(select(func.count()).select_from(FileAnalysisCache)) == 2
        second = enqueue_reindex(session, first.repository_id)

    current[0] = v2
    assert run_once(factory, prepare_projection=_prepare, index_revision=INDEX_REVISION)
    with factory.begin() as session:
        job_two = scoped_job(session, second.id)
        assert job_two.indexing_metrics["files"] == 2
        assert job_two.indexing_metrics["parsed"] == 1
        assert job_two.indexing_metrics["reused"] == 1
        assert session.scalar(select(func.count()).select_from(FileAnalysisCache)) == 3
        other_job = enqueue_import(session, other_url)

    current[0] = other
    assert run_once(factory, prepare_projection=_prepare, index_revision=INDEX_REVISION)
    with factory.begin() as session:
        job_other = scoped_job(session, other_job.id)
        assert job_other.indexing_metrics["files"] == 1
        assert job_other.indexing_metrics["parsed"] == 1
        assert job_other.indexing_metrics["reused"] == 0
        assert session.scalar(select(func.count()).select_from(FileAnalysisCache)) == 4
        mismatched = enqueue_reindex(session, other_job.repository_id)

    # Return a snapshot belonging to the first repository while processing the second.
    current[0] = v1
    assert run_once(factory, prepare_projection=_prepare, index_revision=INDEX_REVISION)
    with factory.begin() as session:
        failed = scoped_job(session, mismatched.id)
        assert failed.status == "failed"
        assert (
            failed.error_message == "The fetched snapshot did not match the requested repository."
        )
        assert session.scalar(select(func.count()).select_from(FileAnalysisCache)) == 4


def test_embedding_follows_claim_even_when_reusing_an_older_commit(factory, monkeypatch):
    from dataclasses import replace

    from app.ingestion import worker
    from app.intelligence.providers import remote_source_repository

    embedded = []
    monkeypatch.setattr(worker, "configured_embedder", lambda: SimpleNamespace(key="test"))
    monkeypatch.setattr(worker, "record_embedding_run", lambda *args: None)
    monkeypatch.setattr(
        worker,
        "embed_snapshot",
        lambda db, version, embedder: embedded.append((version, remote_source_repository.get())),
    )
    versions = []
    for sha in "aba":
        snapshot = replace(SNAPSHOT, commit_sha=sha * 40)
        monkeypatch.setattr(
            worker, "load_github_snapshot", lambda *a, snapshot=snapshot, **kw: snapshot
        )
        with factory.begin() as db:
            job = enqueue_import(db, URL)
        assert run_once(factory)
        with factory.begin() as db:
            versions.append(scoped_job(db, job.id).version_id)
    assert versions[0] == versions[2] != versions[1]
    assert embedded == [(version, None) for version in versions]

    def expire_before_publish(db, claim, *args, **kwargs):
        _expire(factory, claim)
        return publish_snapshot(db, claim, *args, **kwargs)

    with factory.begin() as db:
        expired = enqueue_import(db, URL)
    monkeypatch.setattr(worker, "publish_snapshot", expire_before_publish)
    monkeypatch.setattr(worker, "configured_embedder", lambda: pytest.fail("lost claim"))
    assert run_once(factory)
    assert len(embedded) == 3
    with factory.begin() as db:
        job = scoped_job(db, expired.id)
        assert job.status == "running" and job.version_id is None
        assert job.lease_expires_at < db.scalar(select(func.clock_timestamp()))


def test_demo_never_configures_an_embedder(factory, monkeypatch):
    from app.ingestion.jobs import enqueue_demo

    with factory.begin() as db:
        demo = enqueue_demo(db)
    monkeypatch.setattr("app.ingestion.worker.configured_embedder", lambda: pytest.fail("demo"))
    assert run_once(factory, prepare_projection=_prepare, index_revision=INDEX_REVISION)
    with factory.begin() as db:
        assert scoped_job(db, demo.id).status == "succeeded"


def test_local_embeddings_recheck_consent_and_restore_context(factory, monkeypatch):
    from app.ingestion import worker
    from app.intelligence import providers

    claim = Claim(uuid4(), uuid4(), uuid4(), "local:sample", None)
    version = uuid4()
    embedded = []
    monkeypatch.setattr(worker, "configured_embedder", lambda: SimpleNamespace(key="test"))
    monkeypatch.setattr(worker, "record_embedding_run", lambda *args: None)
    monkeypatch.setattr(
        worker,
        "embed_snapshot",
        lambda *a: embedded.append(providers.remote_source_repository.get()),
    )
    monkeypatch.setattr(providers, "_repository_remote_permission", lambda repo: False)
    worker._embed_publication(factory, claim, version)
    assert embedded == []
    monkeypatch.setattr(providers, "_repository_remote_permission", lambda repo: True)
    worker._embed_publication(factory, claim, version)
    assert embedded == [str(claim.repository_id)]
    assert providers.remote_source_repository.get() is None


def test_manual_embedding_resume_checks_coverage_consent_and_provider(factory, monkeypatch):
    from fastapi import HTTPException

    from app.experience import routes
    from app.intelligence.providers import ProviderUnavailable

    class Fake:
        key = "b" * 64
        sent = []
        offline = False

        def embed(self, texts):
            if self.offline:
                raise ProviderUnavailable("offline")
            self.sent.extend(texts)
            return [[1.0] for _ in texts]

    fake = Fake()
    monkeypatch.setattr(routes, "configured_embedder", lambda: fake)
    with factory.begin() as db:
        repo = enqueue_import(db, URL).repository_id
        version = models.RepositoryVersion(
            repository_id=repo, commit_sha="a" * 40, published_at=datetime.now(UTC)
        )
        db.add(version)
        db.flush()
        source = models.SourceFile(
            version_id=version.id, path="main.py", language="python", content_hash="c" * 64, text=""
        )
        db.add(source)
        db.flush()
        db.add_all(
            CodeChunk(
                file_id=source.id,
                start_line=i,
                end_line=i,
                text=str(i),
                search_text=str(i),
                content_hash=sha256(str(i).encode()).hexdigest(),
            )
            for i in range(1, 514)
        )
        db.flush()
        from app.ingestion import worker

        monkeypatch.setattr(worker, "configured_embedder", lambda: fake)
        claim = Claim(uuid4(), repo, uuid4(), "github:example/job-fixture", None)
    worker._embed_publication(factory, claim, version.id)
    with factory.begin() as db:
        assert len(fake.sent) == 512
        assert routes.embeddings(repo, version.id, db)["reason"] == "limit"
        body = routes.ResumeEmbeddings(provider_key=fake.key, confirm=True)
        assert routes.embeddings(repo, version.id, db)["ready"] == 512
        fake.offline = True
        assert routes.resume_embeddings(repo, version.id, body, db)["embedded"] == 0
        assert routes.embeddings(repo, version.id, db)["reason"] == "provider"
        fake.offline = False
        with monkeypatch.context() as blocked:
            blocked.setattr(routes, "source_sharing_permitted", lambda: False)
            with pytest.raises(HTTPException) as denied:
                routes.resume_embeddings(repo, version.id, body, db)
            assert denied.value.status_code == 409
        with pytest.raises(HTTPException):
            routes.resume_embeddings(
                repo, version.id, body.model_copy(update={"provider_key": "d" * 64}), db
            )
        assert len(fake.sent) == 512
        assert routes.resume_embeddings(repo, version.id, body, db)["embedded"] == 1
        assert routes.resume_embeddings(repo, version.id, body, db)["embedded"] == 0
        assert routes.embeddings(repo, version.id, db)["ready"] == 513
        assert len(set(fake.sent)) == len(fake.sent) == 513
        assert db.scalar(select(func.count()).select_from(models.RepositoryVersion)) == 1
