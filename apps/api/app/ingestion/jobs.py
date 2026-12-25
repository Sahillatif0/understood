import os
from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from hashlib import sha256
from uuid import UUID, uuid4

from sqlalchemy import func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.ingestion.demo import DEMO_AFTER, DEMO_BEFORE, DEMO_KEY, DEMO_NAME
from app.ingestion.github import SHA_PATTERN, is_valid_branch, parse_github_url
from app.ingestion.local_authorization import authorized_local_root
from app.ingestion.models import IngestionError, Snapshot, WorkingTreeSnapshot
from app.repositories.models import (
    IngestionJob,
    Repository,
    RepositoryVersion,
    SourceFile,
    Workspace,
)

LOCAL_WORKSPACE = "local"
ACTIVE_STATUSES = ("queued", "running")
MAX_ATTEMPTS = 3
LEASE_DURATION = timedelta(minutes=5)


class IngestionConflict(IngestionError):
    """An active ingestion already targets another branch."""


@dataclass(frozen=True, slots=True)
class Claim:
    id: UUID
    token: UUID
    repository_id: UUID
    source_key: str
    branch: str | None
    local_path: str | None = None

    @property
    def url(self) -> str:
        slug = self.source_key.removeprefix("github:")
        return f"https://github.com/{slug}.git"


def enqueue_import(session: Session, url: str, branch: str | None = None) -> IngestionJob:
    origin = parse_github_url(url)
    if branch is not None and not is_valid_branch(branch):
        raise IngestionError("Use a valid GitHub branch name.")

    session.execute(insert(Workspace).values(slug=LOCAL_WORKSPACE).on_conflict_do_nothing())
    workspace_id = session.scalar(select(Workspace.id).where(Workspace.slug == LOCAL_WORKSPACE))
    source_key = f"github:{origin.slug}"
    repository_id = session.execute(
        insert(Repository)
        .values(
            workspace_id=workspace_id,
            source_kind="github",
            source_key=source_key,
            name=origin.name,
        )
        .on_conflict_do_update(
            constraint="uq_repository_source",
            set_={"source_key": source_key, "name": origin.name},
        )
        .returning(Repository.id)
    ).scalar_one()
    return _enqueue(session, repository_id, branch)


def enqueue_demo(session: Session) -> IngestionJob:
    session.execute(insert(Workspace).values(slug=LOCAL_WORKSPACE).on_conflict_do_nothing())
    workspace_id = session.scalar(select(Workspace.id).where(Workspace.slug == LOCAL_WORKSPACE))
    repository_id = session.execute(
        insert(Repository)
        .values(workspace_id=workspace_id, source_kind="demo", source_key=DEMO_KEY, name=DEMO_NAME)
        .on_conflict_do_update(constraint="uq_repository_source", set_={"source_key": DEMO_KEY})
        .returning(Repository.id)
    ).scalar_one()
    latest = _latest_job(session, repository_id)
    if latest is not None and latest.status != "failed":
        return latest
    return _enqueue(session, repository_id, latest.branch if latest else DEMO_BEFORE)


def _latest_job(session: Session, repository_id: UUID) -> IngestionJob | None:
    return session.scalar(
        select(IngestionJob)
        .where(IngestionJob.repository_id == repository_id)
        .order_by(IngestionJob.created_at.desc(), IngestionJob.id.desc())
        .limit(1)
    )


def enqueue_local_import(session: Session, path: str) -> IngestionJob:
    root = authorized_local_root(path)
    source_key = "local:" + sha256(os.path.normcase(str(root)).encode("utf-8")).hexdigest()
    session.execute(insert(Workspace).values(slug=LOCAL_WORKSPACE).on_conflict_do_nothing())
    workspace_id = session.scalar(select(Workspace.id).where(Workspace.slug == LOCAL_WORKSPACE))
    repository_id = session.execute(
        insert(Repository)
        .values(
            workspace_id=workspace_id,
            source_kind="local",
            source_key=source_key,
            local_path=str(root),
            name=root.name,
        )
        .on_conflict_do_update(
            constraint="uq_repository_source",
            set_={"source_key": source_key, "local_path": str(root), "name": root.name},
        )
        .returning(Repository.id)
    ).scalar_one()
    return _enqueue(session, repository_id, None)


def enqueue_reindex(
    session: Session, repository_id: UUID, *, ref: str | None = None
) -> IngestionJob | None:
    if ref is not None:
        normalized = ref.strip()
        if not (SHA_PATTERN.fullmatch(normalized) or is_valid_branch(normalized)):
            raise IngestionError("Use a valid GitHub branch name or commit SHA.")
        ref = normalized
    repository = session.scalar(
        select(Repository)
        .join(Workspace, Repository.workspace_id == Workspace.id)
        .where(
            Repository.id == repository_id,
            Repository.source_kind.in_(("github", "local", "demo")),
            Workspace.slug == LOCAL_WORKSPACE,
        )
        .with_for_update(of=Repository)
    )
    if repository is None:
        return None
    if ref is not None:
        if repository.source_kind != "github":
            raise IngestionError("Commit selection is available for GitHub repositories.")
        return _enqueue(session, repository.id, ref)
    latest = _latest_job(session, repository.id)
    if repository.source_key == DEMO_KEY:
        if latest and latest.status in ACTIVE_STATUSES:
            return latest
        if latest and latest.status == "succeeded" and latest.branch == DEMO_AFTER:
            return latest
        branch = (
            DEMO_AFTER
            if latest and latest.status == "succeeded"
            else (latest.branch if latest else DEMO_BEFORE)
        )
        return _enqueue(session, repository.id, branch)
    default_ref = (
        None
        if latest is None or (latest.branch and SHA_PATTERN.fullmatch(latest.branch))
        else latest.branch
    )
    return _enqueue(session, repository.id, default_ref)


def _enqueue(session: Session, repository_id: UUID, branch: str | None) -> IngestionJob:
    active = session.scalar(
        select(IngestionJob).where(
            IngestionJob.repository_id == repository_id,
            IngestionJob.status.in_(ACTIVE_STATUSES),
        )
    )
    if active is not None:
        if active.branch != branch:
            raise IngestionConflict("A job for a different branch is already queued or running.")
        return active

    now = session.execute(select(func.clock_timestamp())).scalar_one()
    job = IngestionJob(repository_id=repository_id, branch=branch, created_at=now, updated_at=now)
    session.add(job)
    session.flush()
    return job


def scoped_job(session: Session, job_id: UUID) -> IngestionJob | None:
    return session.scalar(
        select(IngestionJob)
        .join(Repository, IngestionJob.repository_id == Repository.id)
        .join(Workspace, Repository.workspace_id == Workspace.id)
        .where(IngestionJob.id == job_id, Workspace.slug == LOCAL_WORKSPACE)
    )


def claim_next(session: Session) -> Claim | None:
    expired = (IngestionJob.status == "running") & (
        IngestionJob.lease_expires_at <= func.clock_timestamp()
    )
    exhausted = (
        select(IngestionJob.id)
        .join(Repository, IngestionJob.repository_id == Repository.id)
        .join(Workspace, Repository.workspace_id == Workspace.id)
        .where(expired, IngestionJob.attempt >= MAX_ATTEMPTS, Workspace.slug == LOCAL_WORKSPACE)
        .with_for_update(of=IngestionJob, skip_locked=True)
    )
    session.execute(
        update(IngestionJob)
        .where(IngestionJob.id.in_(exhausted))
        .values(
            status="failed",
            stage="failed",
            error_message="Indexing worker stopped repeatedly. Retry to start a new job.",
            claim_token=None,
            lease_expires_at=None,
            updated_at=func.clock_timestamp(),
        )
    )
    candidate = session.execute(
        select(IngestionJob, Repository.source_key, Repository.local_path)
        .join(Repository, IngestionJob.repository_id == Repository.id)
        .join(Workspace, Repository.workspace_id == Workspace.id)
        .where(
            Workspace.slug == LOCAL_WORKSPACE,
            Repository.source_kind.in_(("github", "local", "demo")),
            or_(IngestionJob.status == "queued", expired),
            IngestionJob.attempt < MAX_ATTEMPTS,
        )
        .order_by(IngestionJob.created_at, IngestionJob.id)
        .limit(1)
        .with_for_update(of=IngestionJob, skip_locked=True)
    ).one_or_none()
    if candidate is None:
        return None

    job, source_key, local_path = candidate
    now = session.execute(select(func.clock_timestamp())).scalar_one()
    token = uuid4()
    job.status = "running"
    job.stage = "fetching"
    job.attempt += 1
    job.claim_token = token
    job.updated_at = now
    job.lease_expires_at = now + LEASE_DURATION
    return Claim(job.id, token, job.repository_id, source_key, job.branch, local_path)


def _owned_job(session: Session, claim: Claim) -> IngestionJob | None:
    return session.scalar(
        select(IngestionJob)
        .where(
            IngestionJob.id == claim.id,
            IngestionJob.repository_id == claim.repository_id,
            IngestionJob.status == "running",
            IngestionJob.claim_token == claim.token,
            IngestionJob.lease_expires_at > func.clock_timestamp(),
        )
        .with_for_update()
    )


def advance_stage(session: Session, claim: Claim, stage: str) -> bool:
    job = _owned_job(session, claim)
    if job is None:
        return False
    now = session.execute(select(func.clock_timestamp())).scalar_one()
    job.stage = stage
    job.updated_at = now
    job.lease_expires_at = now + LEASE_DURATION
    return True


def _finish(job: IngestionJob, status: str, stage: str) -> None:
    job.status = status
    job.stage = stage
    job.claim_token = None
    job.lease_expires_at = None
    job.updated_at = func.clock_timestamp()


def fail_job(session: Session, claim: Claim, message: str) -> bool:
    job = _owned_job(session, claim)
    if job is None:
        return False
    _finish(job, "failed", "failed")
    job.error_message = message
    return True


def publish_snapshot(
    session: Session,
    claim: Claim,
    snapshot: Snapshot | WorkingTreeSnapshot,
    persist_projection: Callable[[Session, UUID], None] | None = None,
    *,
    index_revision: int = 0,
    repair_projection: Callable[[Session, RepositoryVersion], None] | None = None,
    indexing_metrics: dict | None = None,
) -> UUID | None:
    """Return the published or reused version ID, or None for a lost claim."""
    # Acquire locks in the same order as cascading repository deletion.
    repository = session.scalar(
        select(Repository).where(Repository.id == claim.repository_id).with_for_update()
    )
    if repository is None:
        return None
    job = _owned_job(session, claim)
    if job is None:
        return None
    if repository.source_key != claim.source_key or snapshot.source_key != claim.source_key:
        raise IngestionError("The fetched snapshot did not match the requested repository.")

    working = isinstance(snapshot, WorkingTreeSnapshot)
    head = snapshot.head_sha if working else snapshot.commit_sha
    previous_id = (
        session.scalar(
            select(IngestionJob.version_id)
            .where(
                IngestionJob.repository_id == repository.id,
                IngestionJob.status == "succeeded",
                IngestionJob.version_id.is_not(None),
            )
            .order_by(IngestionJob.updated_at.desc(), IngestionJob.id.desc())
            .limit(1)
        )
        if working
        else None
    )
    version = session.scalar(
        select(RepositoryVersion).where(
            RepositoryVersion.repository_id == repository.id,
            RepositoryVersion.snapshot_hash == snapshot.snapshot_hash
            if working
            else (RepositoryVersion.commit_sha == head)
            & (RepositoryVersion.snapshot_hash.is_(None)),
        )
    )
    if version is None:
        version = RepositoryVersion(
            repository_id=repository.id,
            commit_sha=head,
            branch=snapshot.branch,
            snapshot_hash=snapshot.snapshot_hash if working else None,
            worktree_changes=list(snapshot.changes) if working else None,
        )
        session.add(version)
        session.flush()

    reused = version.published_at is not None
    if not reused:
        if snapshot.files:
            session.execute(
                insert(SourceFile),
                [
                    {
                        "version_id": version.id,
                        "path": file.path,
                        "language": file.language,
                        "content_hash": file.content_hash,
                        "text": file.text,
                    }
                    for file in snapshot.files
                ],
            )
        if persist_projection is not None:
            persist_projection(session, version.id)
            version.index_revision = index_revision
        version.published_at = func.clock_timestamp()
        if working:
            from app.ingestion.inventory import snapshot_inventory

            session.flush()
            version.change_inventory = snapshot_inventory(
                session, previous_id, version.id, snapshot.changes, snapshot.git_patches
            )
            version.indexing_metrics = indexing_metrics
    elif repair_projection is not None and version.index_revision < index_revision:
        repair_projection(session, version)
        version.index_revision = index_revision

    if working and reused and previous_id is not None:
        # A -> B -> A reuses A's immutable source. Its original inventory
        # describes a different transition, so store this delta on the job.
        if previous_id == version.id:
            job.comparison = {
                "previous_version_id": str(previous_id),
                "files": {"added": [], "modified": [], "removed": [], "renamed": []},
            }
        else:
            from app.ingestion.inventory import snapshot_inventory

            inventory = snapshot_inventory(session, previous_id, version.id, snapshot.changes)
            job.comparison = {
                key: value
                for key, value in inventory.items()
                if key not in {"source_diffs", "git_patches"}
            }

    job.version_id = version.id
    job.indexing_metrics = indexing_metrics
    _finish(job, "succeeded", "complete")
    return version.id
