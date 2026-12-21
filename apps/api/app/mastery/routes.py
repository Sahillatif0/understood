from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query

from app.core.http import Database
from app.mastery.evidence import (
    DEFAULT_POLICY,
    concept_progress_for_version,
    policy_payload,
    snapshot_boundary,
)
from app.repositories.routes import VERSION_PATH, get_version

router = APIRouter(prefix="/api/v1", tags=["mastery"])


@router.get(VERSION_PATH + "/mastery-evidence")
def mastery_evidence(
    repository_id: UUID,
    version_id: UUID,
    db: Database,
    concept_id: Annotated[str | None, Query(min_length=1, max_length=64)] = None,
) -> dict:
    """Read-only endpoint exposing mastery-criteria evidence for a snapshot."""
    version = get_version(db, repository_id, version_id)
    is_historical, _ = snapshot_boundary(db, version)
    reports = concept_progress_for_version(
        db,
        version,
        concept_ids=[concept_id] if concept_id is not None else None,
        policy=DEFAULT_POLICY,
    )
    return {
        "repository_id": str(repository_id),
        "version_id": str(version_id),
        "is_historical_snapshot": is_historical,
        "criteria_policy": policy_payload(DEFAULT_POLICY),
        "items": [report.to_dict() for report in reports],
    }
