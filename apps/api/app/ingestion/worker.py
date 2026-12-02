import argparse
import logging
from collections.abc import Callable
from time import sleep
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.architecture.indexing import persist_projection, prepare_snapshot
from app.core.database import get_session_factory
from app.ingestion.github import load_github_snapshot
from app.ingestion.jobs import advance_stage, claim_next, fail_job, publish_snapshot
from app.ingestion.models import IngestionError, Snapshot
from app.learning.indexing import extract_concepts, persist_concepts
from app.retrieval.index import index_snapshot

logger = logging.getLogger(__name__)

type ProjectionWriter = Callable[[Session, UUID], None]


def run_once(
    factory: sessionmaker,
    *,
    prepare_projection: Callable[[Snapshot], ProjectionWriter] | None = None,
) -> bool:
    """Return whether a claim was processed."""
    with factory.begin() as session:
        claim = claim_next(session)
    if claim is None:
        return False

    try:
        snapshot = load_github_snapshot(claim.url, branch=claim.branch)
        writer = None
        if prepare_projection is not None:
            with factory.begin() as session:
                if not advance_stage(session, claim, "parsing"):
                    return True
            writer = prepare_projection(snapshot)
        with factory.begin() as session:
            if not advance_stage(session, claim, "publishing"):
                return True
        with factory.begin() as session:
            publish_snapshot(session, claim, snapshot, writer)
    except IngestionError as exc:
        with factory.begin() as session:
            fail_job(session, claim, str(exc))
    except Exception as exc:
        logger.error("Ingestion job %s failed (%s)", claim.id, type(exc).__name__)
        with factory.begin() as session:
            fail_job(session, claim, "Indexing failed. Retry the repository import.")
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description="Process queued GitHub repository imports.")
    parser.add_argument("--once", action="store_true", help="Process at most one queued job.")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    factory = get_session_factory()
    try:
        while True:
            try:
                processed = run_once(factory, prepare_projection=_prepare)
            except SQLAlchemyError as exc:
                logger.error("Worker database operation failed (%s)", type(exc).__name__)
                if args.once:
                    raise SystemExit(1) from None
                sleep(3)
                continue
            if args.once:
                return
            if not processed:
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


if __name__ == "__main__":
    main()
