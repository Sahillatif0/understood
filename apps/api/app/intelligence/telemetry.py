"""Best-effort structured telemetry recording for AI generation calls."""

from __future__ import annotations

import logging
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.intelligence.models import GenerationUsage

logger = logging.getLogger(__name__)


def record_generation_usage(
    db: Session,
    *,
    task_type: str,
    provider: str,
    model: str,
    status: str,
    repository_id: UUID | None = None,
    version_id: UUID | None = None,
    cache_hit: bool = False,
    usage: dict | None = None,
    repair_attempts: int = 0,
    error_code: str | None = None,
) -> bool:
    """Persist metadata-only generation metrics without breaking the caller on failure."""
    metrics = usage or {}
    row = GenerationUsage(
        repository_id=repository_id,
        version_id=version_id,
        task_type=task_type[:64],
        provider=provider[:64],
        model=model[:128],
        cache_hit=bool(cache_hit),
        status=status[:32],
        input_tokens=_opt_int(metrics.get("input_tokens")),
        output_tokens=_opt_int(metrics.get("output_tokens")),
        reasoning_tokens=_opt_int(metrics.get("reasoning_tokens")),
        total_tokens=_opt_int(metrics.get("total_tokens")),
        latency_ms=_opt_int(metrics.get("latency_ms")),
        repair_attempts=max(0, int(repair_attempts)),
        retry_count=max(0, _opt_int(metrics.get("retry_count")) or 0),
        error_code=error_code[:64] if isinstance(error_code, str) and error_code else None,
    )
    try:
        with db.begin_nested():
            db.add(row)
            db.flush()
        return True
    except SQLAlchemyError as exc:
        logger.debug("Telemetry write skipped (%s)", type(exc).__name__)
        return False


def _opt_int(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    return value if isinstance(value, int) and value >= 0 else None
