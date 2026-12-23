"""Shared advisory lock and daily generation budget ledger helpers."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.database import get_session_factory
from app.experience.models import Briefing

GENERATION_LOCK_KEY = 0x554E445633
USAGE_KEY_PREFIX = "v3-usage:"


def try_acquire_advisory_lock(db: Session) -> bool:
    """Acquire the Postgres transaction-scoped generation lock when on PostgreSQL."""
    if db.get_bind().dialect.name != "postgresql":
        return True
    return bool(
        db.scalar(text("SELECT pg_try_advisory_xact_lock(:key)"), {"key": GENERATION_LOCK_KEY})
    )


def reserve_daily_budget(
    db: Session,
    *,
    version_id: UUID,
    estimate: int,
    daily_requests: int,
    daily_tokens: int,
    today: str | None = None,
) -> bool:
    """Check and reserve daily generation budget. Returns False when limit is reached."""
    day = today or datetime.now(UTC).date().isoformat()
    # Count all matching usage rows for today without silently truncating at 10,000.
    rows = db.scalars(select(Briefing.document).where(Briefing.key.like(f"{USAGE_KEY_PREFIX}%")))
    daily = [row for row in rows if isinstance(row, dict) and row.get("date") == day]
    if len(daily) >= daily_requests or (
        sum(row.get("reserved_tokens", 0) for row in daily) + estimate > daily_tokens
    ):
        return False
    ledger = Briefing(
        version_id=version_id,
        key=f"{USAGE_KEY_PREFIX}{day}:{uuid4()}",
        document={"date": day, "reserved_tokens": estimate},
    )
    if db.get_bind().dialect.name == "postgresql":
        with get_session_factory().begin() as tracker:
            tracker.add(ledger)
    else:
        db.add(ledger)
        db.flush()
    return True
