import argparse
import logging
from collections.abc import Callable
from time import monotonic, sleep
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.architecture.analysis_cache import cached_analyses
from app.architecture.indexing import persist_projection, prepare_snapshot
from app.architecture.models import GraphNode
from app.core.database import get_session_factory
from app.ingestion.demo import DEMO_KEY, load_demo_snapshot
from app.ingestion.github import load_github_snapshot
from app.ingestion.jobs import Claim, advance_stage, claim_next, fail_job, publish_snapshot
from app.ingestion.local import load_worktree_snapshot
from app.ingestion.local_authorization import authorized_local_root
from app.ingestion.models import IngestionError, Language, Snapshot
from app.ingestion.models import SourceFile as SnapshotFile
from app.intelligence.providers import (
    OpenAICompatible,
    configured_embedder,
    remote_source_allowed,
    remote_source_repository,
    source_sharing_permitted,
)
from app.learning.indexing import extract_concepts, persist_concepts
from app.learning.models import ConceptEvidence
from app.repositories.models import RepositoryVersion, SourceFile
from app.retrieval.index import (
    PUBLICATION_LIMIT,
    embed_snapshot,
    embedding_lock,
    index_snapshot,
    record_embedding_run,
)
from app.retrieval.models import CodeChunk

logger = logging.getLogger(__name__)

type ProjectionWriter = Callable[[Session, UUID], None]
INDEX_REVISION = 6


def run_once(
    factory: sessionmaker,
    *,
    prepare_projection: Callable[[Snapshot], ProjectionWriter] | None = None,
    index_revision: int = 0,
) -> bool:
    """Return whether a claim was processed."""
    with factory.begin() as session:
        claim = claim_next(session)
    if claim is None:
        return False

    started = monotonic()
    indexing_metrics = None
    try:
        if claim.source_key.startswith("local:"):
            if not claim.local_path:
                raise IngestionError("The local repository authorization is unavailable.")
            root = authorized_local_root(claim.local_path)
            snapshot = load_worktree_snapshot(root, expected_root=root)
            if snapshot.source_key != claim.source_key:
                raise IngestionError("The local repository no longer matches its authorization.")
        elif claim.source_key == DEMO_KEY:
            snapshot = load_demo_snapshot(claim.branch)
        else:
            snapshot = load_github_snapshot(claim.url, branch=claim.branch)
            if snapshot.source_key != claim.source_key:
                raise IngestionError("The fetched snapshot did not match the requested repository.")
        writer = None
        if prepare_projection is not None:
            with factory.begin() as session:
                if not advance_stage(session, claim, "parsing"):
                    return True
            uses_analysis_cache = claim.source_key.startswith("local:") or (
                claim.source_key.startswith("github:") and prepare_projection is _prepare
            )
            if uses_analysis_cache:
                with factory.begin() as session:
                    analyses, reused = cached_analyses(session, claim.repository_id, snapshot)
                projection = prepare_snapshot(snapshot, analyses=analyses)
                evidence = extract_concepts(snapshot, projection)

                def writer(session, version_id):
                    persist_projection(session, version_id, projection)
                    index_snapshot(session, version_id)
                    persist_concepts(session, version_id, evidence)

                indexing_metrics = {
                    "files": len(snapshot.files),
                    "parsed": len(snapshot.files) - reused,
                    "reused": reused,
                    "prepare_ms": round((monotonic() - started) * 1000),
                }
                source_label = "Local" if claim.source_key.startswith("local:") else "GitHub"
                logger.info(
                    "%s analysis: %s parsed, %s reused, %s ms",
                    source_label,
                    indexing_metrics["parsed"],
                    indexing_metrics["reused"],
                    indexing_metrics["prepare_ms"],
                )
            else:
                writer = prepare_projection(snapshot)
        with factory.begin() as session:
            elapsed = monotonic() - started
            if elapsed > 240:
                logger.warning(
                    "Ingestion job %s took %.1fs before publishing (near 5m lease limit)",
                    claim.id,
                    elapsed,
                )
            if not advance_stage(session, claim, "publishing"):
                return True
        allow_demo_remote = (
            remote_source_allowed.set(False) if claim.source_key == DEMO_KEY else None
        )
        try:
            with factory.begin() as session:
                published_id = publish_snapshot(
                    session,
                    claim,
                    snapshot,
                    writer,
                    index_revision=index_revision,
                    indexing_metrics=indexing_metrics,
                    repair_projection=(
                        lambda db, version: _repair(db, version, snapshot, prepare_projection)
                    )
                    if prepare_projection is not None and index_revision
                    else None,
                )
            if published_id is not None and claim.source_key != DEMO_KEY:
                _embed_publication(factory, claim, published_id)
        finally:
            if allow_demo_remote is not None:
                remote_source_allowed.reset(allow_demo_remote)
    except IngestionError as exc:
        with factory.begin() as session:
            fail_job(session, claim, str(exc))
    except Exception as exc:
        logger.error("Ingestion job %s failed (%s)", claim.id, type(exc).__name__)
        with factory.begin() as session:
            fail_job(session, claim, "Indexing failed. Retry the repository import.")
    return True


def _embed_publication(factory: sessionmaker, claim: Claim, version_id: UUID) -> None:
    # GitHub is public. Only local worktrees require a repository-specific opt-in.
    local_id = str(claim.repository_id) if claim.source_key.startswith("local:") else None
    token = remote_source_repository.set(local_id)
    embedder = None
    try:
        embedder = configured_embedder()
        if embedder is None or not source_sharing_permitted():
            return
        with factory.begin() as session:
            if not embedding_lock(session, version_id):
                return
            count = embed_snapshot(session, version_id, embedder)
            record_embedding_run(session, version_id, embedder.key, count, PUBLICATION_LIMIT)
            if count:
                logger.info("Embedded %s chunks for version %s", count, version_id)
    except Exception as exc:
        logger.warning("Background embedding skipped for %s (%s)", version_id, type(exc).__name__)
    finally:
        remote_source_repository.reset(token)
        if isinstance(embedder, OpenAICompatible):
            embedder.close()


def main() -> None:
    import signal

    parser = argparse.ArgumentParser(description="Process queued repository imports.")
    parser.add_argument("--once", action="store_true", help="Process at most one queued job.")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    stopping = False

    def _stop(_signum, _frame) -> None:
        nonlocal stopping
        stopping = True
        logger.info("Shutdown signal received; stopping after current job.")

    signal.signal(signal.SIGTERM, _stop)
    factory = get_session_factory()
    try:
        while not stopping:
            try:
                processed = run_once(
                    factory, prepare_projection=_prepare, index_revision=INDEX_REVISION
                )
            except SQLAlchemyError as exc:
                logger.error("Worker database operation failed (%s)", type(exc).__name__)
                if args.once:
                    raise SystemExit(1) from None
                sleep(3)
                continue
            if args.once:
                return
            if not processed and not stopping:
                sleep(1)
    except KeyboardInterrupt:
        return


def _prepare(snapshot: Snapshot) -> ProjectionWriter:
    projection = prepare_snapshot(snapshot)
    evidence = extract_concepts(snapshot, projection)

    def write(session: Session, version_id: UUID) -> None:
        persist_projection(session, version_id, projection)
        index_snapshot(session, version_id)
        persist_concepts(session, version_id, evidence)

    return write


def _repair(
    session: Session,
    version: RepositoryVersion,
    fetched: Snapshot,
    prepare: Callable[[Snapshot], ProjectionWriter],
) -> None:
    files = session.scalars(
        select(SourceFile).where(SourceFile.version_id == version.id).order_by(SourceFile.path)
    )
    snapshot = Snapshot(
        fetched.source_key,
        fetched.name,
        version.branch,
        version.commit_sha,
        tuple(
            SnapshotFile(file.path, Language(file.language), file.text, file.content_hash)
            for file in files
        ),
    )
    write = prepare(snapshot)
    # Node removal cascades to stale edges and symbol-linked evidence. Delete
    # all concept evidence for this version too so unlinked stale rows cannot
    # survive insert-on-conflict-do-nothing when ranking/selection changes.
    session.execute(delete(ConceptEvidence).where(ConceptEvidence.version_id == version.id))
    session.execute(delete(GraphNode).where(GraphNode.version_id == version.id))
    # Rebuild changed boundaries and labels even when file/start-line keys match.
    file_ids = select(SourceFile.id).where(SourceFile.version_id == version.id)
    session.execute(delete(CodeChunk).where(CodeChunk.file_id.in_(file_ids)))
    write(session, version.id)


if __name__ == "__main__":
    main()
