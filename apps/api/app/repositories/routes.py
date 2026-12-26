from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import aliased

from app.core.config import get_settings
from app.core.http import Database, fail
from app.ingestion.folder_picker import choose_folder
from app.ingestion.jobs import (
    IngestionConflict,
    enqueue_demo,
    enqueue_import,
    enqueue_local_import,
    enqueue_reindex,
    scoped_job,
)
from app.ingestion.local import load_worktree_snapshot, worktree_access_supported
from app.ingestion.local_authorization import (
    approve_selection,
    authorized_local_root,
    revoke_selection,
    selection_token,
)
from app.ingestion.models import IngestionError
from app.intelligence.providers import (
    automatic_generation_allowed,
    remote_source_allowed,
    remote_source_repository,
)
from app.mastery.scheduling import remove_repository_history
from app.repositories.behavior_evidence import (
    EvidenceRange,
    changed_dependencies,
    compare_evidence,
    evidence_range,
)
from app.repositories.models import (
    IngestionJob,
    Repository,
    RepositoryVersion,
    SourceFile,
    Workspace,
)

router = APIRouter(prefix="/api/v1", tags=["repositories"])
Limit = Annotated[int, Query(ge=1, le=200)]


class ImportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str = Field(max_length=256)
    branch: str | None = Field(default=None, min_length=1, max_length=255)


class ReindexRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ref: str | None = Field(default=None, min_length=1, max_length=255)


class LocalImportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    path: str = Field(min_length=1, max_length=1024)
    authorized: bool
    selection: str | None = Field(default=None, max_length=256)


class LocalPreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    path: str | None = Field(default=None, min_length=1, max_length=1024)
    fingerprint_only: bool = False


class LocalSharingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool
    authorized: bool


class JobHandle(BaseModel):
    repository_id: UUID
    job_id: UUID


class JobStatus(BaseModel):
    id: UUID
    repository_id: UUID
    version_id: UUID | None
    status: str
    stage: str
    error_message: str | None
    indexing_metrics: dict | None = None
    branch: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class Version(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    commit_sha: str
    branch: str | None
    published_at: datetime
    snapshot_hash: str | None = None
    worktree_changes: list | None = None
    change_inventory: dict | None = None
    indexing_metrics: dict | None = None


class RepositorySummary(BaseModel):
    id: UUID
    name: str
    source_key: str
    latest_version: Version | None
    latest_job: JobStatus | None
    source_kind: str
    local_path: str | None
    allow_remote_source: bool


def _version_summary(version: RepositoryVersion, comparison: dict | None = None) -> Version:
    result = Version.model_validate(version)
    if comparison is not None:
        result.change_inventory = comparison
    if result.change_inventory:
        result.change_inventory = {
            key: value
            for key, value in result.change_inventory.items()
            if key not in {"source_diffs", "git_patches"}
        }
    return result


class FileInfo(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    path: str
    language: str


class FileSlice(FileInfo):
    start_line: int
    end_line: int
    total_lines: int
    text: str


def _repositories():
    return select(Repository).join(Workspace).where(Workspace.slug == "local")


def get_repository(db: Database, repository_id: UUID) -> Repository:
    repository = db.scalar(_repositories().where(Repository.id == repository_id))
    if repository is None:
        raise fail(404, "repository_not_found", "Repository was not found.")
    return repository


def _versions(repository_id: UUID):
    return select(RepositoryVersion).where(
        RepositoryVersion.repository_id == repository_id,
        RepositoryVersion.published_at.is_not(None),
    )


def get_version(db: Database, repository_id: UUID, version_id: UUID) -> RepositoryVersion:
    repository = get_repository(db, repository_id)
    remote_source_allowed.set(
        repository.source_kind == "github"
        or (repository.source_kind == "local" and repository.allow_remote_source)
    )
    remote_source_repository.set(str(repository_id) if repository.source_kind == "local" else None)
    automatic_generation_allowed.set(repository.source_kind == "github")
    version = db.scalar(_versions(repository_id).where(RepositoryVersion.id == version_id))
    if version is None:
        raise fail(404, "version_not_found", "Published repository version was not found.")
    return version


def _summaries(db: Database, query) -> list[RepositorySummary]:
    # Each lookup is scoped to the outer repository, including on a page with
    # pending or failed jobs after the last successful publication.
    def job_id(order, *, succeeded=False):
        jobs = select(IngestionJob.id).where(IngestionJob.repository_id == Repository.id)
        if succeeded:
            jobs = jobs.where(IngestionJob.status == "succeeded")
        return (
            jobs.order_by(order.desc(), IngestionJob.id.desc())
            .limit(1)
            .correlate(Repository)
            .scalar_subquery()
        )

    latest_job = aliased(IngestionJob)
    published_job = aliased(IngestionJob)
    fallback = (
        _versions(Repository.id)
        .with_only_columns(RepositoryVersion.id)
        .order_by(RepositoryVersion.published_at.desc(), RepositoryVersion.id.desc())
        .limit(1)
        .correlate(Repository)
        .scalar_subquery()
    )
    rows = db.execute(
        query.add_columns(latest_job, RepositoryVersion, published_job.comparison)
        .outerjoin(latest_job, latest_job.id == job_id(IngestionJob.created_at))
        .outerjoin(
            published_job, published_job.id == job_id(IngestionJob.updated_at, succeeded=True)
        )
        .outerjoin(
            RepositoryVersion,
            (RepositoryVersion.id == func.coalesce(published_job.version_id, fallback))
            & (RepositoryVersion.repository_id == Repository.id)
            & RepositoryVersion.published_at.is_not(None),
        )
    )
    return [_summary(*row) for row in rows]


def _summary(
    repository: Repository,
    latest_job: IngestionJob | None,
    latest: RepositoryVersion | None,
    comparison: dict | None,
) -> RepositorySummary:
    return RepositorySummary(
        id=repository.id,
        name=repository.name,
        source_key=repository.source_key,
        latest_version=_version_summary(latest, comparison) if latest else None,
        latest_job=JobStatus.model_validate(latest_job, from_attributes=True)
        if latest_job
        else None,
        source_kind=repository.source_kind,
        local_path=repository.local_path,
        allow_remote_source=repository.allow_remote_source,
    )


@router.post("/repositories", status_code=202)
def import_repository(body: ImportRequest, db: Database) -> JobHandle:
    try:
        job = enqueue_import(db, body.url, branch=body.branch)
    except IngestionConflict as exc:
        raise fail(409, "ingestion_in_progress", str(exc)) from exc
    except IngestionError as exc:
        raise fail(422, "invalid_repository", str(exc)) from exc
    return JobHandle(repository_id=job.repository_id, job_id=job.id)


@router.post("/repositories/demo", status_code=202)
def import_demo_repository(db: Database) -> JobHandle:
    try:
        job = enqueue_demo(db)
    except IngestionConflict as exc:
        raise fail(409, "ingestion_in_progress", str(exc)) from exc
    return JobHandle(repository_id=job.repository_id, job_id=job.id)


@router.post("/local-repository-access/preview")
def preview_local_folder(body: LocalPreviewRequest) -> dict | None:
    try:
        root = authorized_local_root(body.path) if body.path else choose_folder()
        if root is None:
            return None
        token = None if body.path else selection_token(root)
        excluded = []
        snapshot = load_worktree_snapshot(root, expected_root=root, excluded=excluded)
        if body.fingerprint_only:
            return {"hash": snapshot.snapshot_hash}
        return {
            "path": str(root),
            "selection": token,
            "git": (root / ".git").exists(),
            "files": [file.path for file in snapshot.files],
            "excluded": excluded,
        }
    except IngestionError as exc:
        raise fail(422, "invalid_repository", str(exc)) from exc
    except OSError as exc:
        raise fail(422, "unreadable_folder", "Check the folder and its read permissions.") from exc


@router.post("/repositories/local", status_code=202)
def import_local_repository(body: LocalImportRequest, db: Database) -> JobHandle:
    if not body.authorized:
        raise fail(
            403, "local_authorization_required", "Explicit local access authorization is required."
        )
    try:
        if body.selection is not None:
            approve_selection(body.path, body.selection)
        job = enqueue_local_import(db, body.path)
    except IngestionConflict as exc:
        raise fail(409, "ingestion_in_progress", str(exc)) from exc
    except IngestionError as exc:
        raise fail(422, "invalid_repository", str(exc)) from exc
    return JobHandle(repository_id=job.repository_id, job_id=job.id)


@router.get("/local-repository-access")
def local_repository_access() -> dict:
    supported = worktree_access_supported()
    return {
        "supported": supported,
        "approved_roots": list(get_settings().local_repository_roots) if supported else [],
    }


@router.put("/repositories/{repository_id}/source-sharing")
def set_local_source_sharing(repository_id: UUID, body: LocalSharingRequest, db: Database) -> dict:
    repository = get_repository(db, repository_id)
    if repository.source_kind != "local":
        raise fail(400, "invalid_repository", "This permission applies only to local repositories.")
    if body.enabled and not body.authorized:
        raise fail(
            403,
            "source_authorization_required",
            "Explicit source-sharing authorization is required.",
        )
    repository.allow_remote_source = body.enabled
    return {"allow_remote_source": repository.allow_remote_source}


@router.get("/repositories")
def repositories(
    db: Database, limit: Limit = 50, after: UUID | None = None
) -> list[RepositorySummary]:
    query = _repositories().order_by(Repository.id).limit(limit)
    if after is not None:
        query = query.where(Repository.id > after)
    return _summaries(db, query)


@router.get("/repositories/{repository_id}")
def repository(repository_id: UUID, db: Database) -> RepositorySummary:
    rows = _summaries(db, _repositories().where(Repository.id == repository_id))
    if not rows:
        raise fail(404, "repository_not_found", "Repository was not found.")
    return rows[0]


@router.delete("/repositories/{repository_id}", status_code=204)
def delete_repository(repository_id: UUID, db: Database) -> None:
    project = get_repository(db, repository_id)
    remove_repository_history(db, project)
    if project.source_kind == "local" and project.local_path:
        try:
            revoke_selection(project.local_path)
        except OSError as exc:
            raise fail(409, "folder_access", "Could not remove folder access.") from exc


@router.post("/repositories/{repository_id}/reindex", status_code=202)
def reindex(
    repository_id: UUID,
    db: Database,
    body: ReindexRequest | None = None,
) -> JobHandle:
    try:
        job = enqueue_reindex(db, repository_id, ref=body.ref if body else None)
    except IngestionConflict as exc:
        raise fail(409, "ingestion_in_progress", str(exc)) from exc
    except IngestionError as exc:
        raise fail(422, "invalid_ref", str(exc)) from exc
    if job is None:
        raise fail(404, "repository_not_found", "Repository was not found.")
    return JobHandle(repository_id=job.repository_id, job_id=job.id)


@router.get("/ingestion-jobs/{job_id}")
def ingestion_job(job_id: UUID, db: Database) -> JobStatus:
    job = scoped_job(db, job_id)
    if job is None:
        raise fail(404, "job_not_found", "Ingestion job was not found.")
    return JobStatus.model_validate(job, from_attributes=True)


@router.get("/repositories/{repository_id}/versions")
def versions(
    repository_id: UUID, db: Database, limit: Limit = 50, after: UUID | None = None
) -> list[Version]:
    get_repository(db, repository_id)
    query = _versions(repository_id).order_by(RepositoryVersion.id).limit(limit)
    if after is not None:
        query = query.where(RepositoryVersion.id > after)
    return [_version_summary(version) for version in db.scalars(query)]


VERSION_PATH = "/repositories/{repository_id}/versions/{version_id}"


class EvidenceComparisonRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    baseline_version_id: UUID
    path: str = Field(min_length=1, max_length=1024)
    start_line: int = Field(ge=1)
    end_line: int = Field(ge=1)


class EvidenceComparison(BaseModel):
    state: str
    baseline: EvidenceRange
    target: EvidenceRange | None = None
    target_context: EvidenceRange | None = None
    changed_dependencies: list[str]
    dependencies_truncated: bool


@router.post(VERSION_PATH + "/compare-behavior-evidence")
def compare_behavior_evidence(
    repository_id: UUID, version_id: UUID, payload: EvidenceComparisonRequest, db: Database
) -> EvidenceComparison:
    get_version(db, repository_id, payload.baseline_version_id)
    get_version(db, repository_id, version_id)
    start, end = payload.start_line, payload.end_line
    if not 0 <= end - start < 100:
        raise fail(422, "invalid_range", "Choose between 1 and 100 source lines.")

    def indexed_lines(snapshot_id: UUID) -> list[str] | None:
        content = db.scalar(
            select(SourceFile.text).where(
                SourceFile.version_id == snapshot_id, SourceFile.path == payload.path
            )
        )
        return content.splitlines() if content is not None else None

    original = indexed_lines(payload.baseline_version_id)
    baseline = evidence_range(original or [], start, end)
    if baseline is None or not baseline.text.strip():
        raise fail(
            422, "baseline_unavailable", "The original evidence range is unavailable or empty."
        )
    target_lines = indexed_lines(version_id)
    state, target = compare_evidence(baseline, target_lines)
    context = None
    if target_lines and target is None:
        # Do not pass off same-numbered lines as corresponding evidence.
        hint = min(start, len(target_lines))
        context = evidence_range(target_lines, max(1, hint - 5), min(len(target_lines), hint + 12))
    paths, truncated = changed_dependencies(
        db, payload.baseline_version_id, version_id, payload.path
    )
    return EvidenceComparison(
        state=state,
        baseline=baseline,
        target=target,
        target_context=context,
        changed_dependencies=paths,
        dependencies_truncated=truncated,
    )


@router.get(VERSION_PATH + "/file-at")
def file_at(
    repository_id: UUID,
    version_id: UUID,
    db: Database,
    path: Annotated[str, Query(min_length=1, max_length=1024)],
) -> FileInfo:
    get_version(db, repository_id, version_id)
    file = db.scalar(
        select(SourceFile).where(SourceFile.version_id == version_id, SourceFile.path == path)
    )
    if file is None:
        raise fail(404, "file_not_found", "Source file was not found.")
    return FileInfo.model_validate(file)


@router.get(VERSION_PATH + "/files")
def files(
    repository_id: UUID,
    version_id: UUID,
    db: Database,
    prefix: Annotated[str, Query(max_length=1024)] = "",
    limit: Limit = 100,
    after: Annotated[str | None, Query(max_length=1024)] = None,
) -> list[FileInfo]:
    get_version(db, repository_id, version_id)
    query = (
        select(SourceFile.id, SourceFile.path, SourceFile.language)
        .where(SourceFile.version_id == version_id)
        .order_by(SourceFile.path)
        .limit(limit)
    )
    if prefix:
        query = query.where(SourceFile.path.startswith(prefix, autoescape=True))
    if after is not None:
        query = query.where(SourceFile.path > after)
    return [FileInfo.model_validate(row) for row in db.execute(query)]


@router.get(VERSION_PATH + "/files/{file_id}")
def source(
    repository_id: UUID,
    version_id: UUID,
    file_id: UUID,
    db: Database,
    start: Annotated[int, Query(ge=1)] = 1,
    lines: Annotated[int, Query(ge=1, le=400)] = 200,
) -> FileSlice:
    get_version(db, repository_id, version_id)
    file = db.scalar(
        select(SourceFile).where(SourceFile.id == file_id, SourceFile.version_id == version_id)
    )
    if file is None:
        raise fail(404, "file_not_found", "Source file was not found.")
    content = file.text.splitlines()
    if not content:
        return FileSlice(
            id=file.id,
            path=file.path,
            language=file.language,
            start_line=1,
            end_line=1,
            total_lines=0,
            text="",
        )
    if start > len(content):
        raise fail(422, "invalid_line", "Start line exceeds the file length.")
    return FileSlice(
        id=file.id,
        path=file.path,
        language=file.language,
        start_line=start,
        end_line=min(len(content), start + lines - 1),
        total_lines=len(content),
        text="\n".join(content[start - 1 : start + lines - 1]),
    )
