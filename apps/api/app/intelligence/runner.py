"""Shared generation helpers: token estimation, per-key locks, usage extraction, and caching."""

from __future__ import annotations

import json
import os
import threading
from contextlib import contextmanager
from typing import Iterator
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.experience.models import Briefing

_DEFAULT_CONCURRENCY = max(1, min(32, int(os.environ.get("UNDERSTOOD_MAX_CONCURRENT_GENERATIONS", "4"))))
_semaphore = threading.BoundedSemaphore(_DEFAULT_CONCURRENCY)
_key_locks_guard = threading.Lock()
_key_locks: dict[str, tuple[threading.Lock, int]] = {}


def estimate_tokens(*parts: object, completion_reserve: int = 0, overhead: int = 100) -> int:
    """Estimate input + output tokens using a conservative UTF-8 bytes / 3 heuristic."""
    total_bytes = 0
    for part in parts:
        if isinstance(part, str):
            total_bytes += len(part.encode("utf-8"))
        elif isinstance(part, bytes):
            total_bytes += len(part)
        else:
            total_bytes += len(json.dumps(part, ensure_ascii=False).encode("utf-8"))
    return (total_bytes + 2) // 3 + completion_reserve + overhead


@contextmanager
def acquire_key_lock(key: str) -> Iterator[bool]:
    """Non-blocking per-artifact lock so unrelated requests run concurrently."""
    with _key_locks_guard:
        lock, waiters = _key_locks.get(key, (threading.Lock(), 0))
        _key_locks[key] = (lock, waiters + 1)
    acquired = lock.acquire(blocking=False)
    try:
        yield acquired
    finally:
        if acquired:
            lock.release()
        with _key_locks_guard:
            existing = _key_locks.get(key)
            if existing is not None:
                entry_lock, count = existing
                if count <= 1:
                    _key_locks.pop(key, None)
                else:
                    _key_locks[key] = (entry_lock, count - 1)


@contextmanager
def acquire_concurrency_slot() -> Iterator[bool]:
    """Non-blocking global concurrency cap across distinct generation keys."""
    acquired = _semaphore.acquire(blocking=False)
    try:
        yield acquired
    finally:
        if acquired:
            _semaphore.release()


def extract_usage(generator, *, latency_ms: int) -> dict:
    """Normalize provider usage metadata without leaking prompts or source content."""
    usage = getattr(generator, "last_usage", None) or {}
    details = usage.get("completion_tokens_details") or {}
    return {
        "input_tokens": usage.get("prompt_tokens"),
        "output_tokens": usage.get("completion_tokens"),
        "total_tokens": usage.get("total_tokens"),
        "reasoning_tokens": details.get("reasoning_tokens"),
        "finish_reason": getattr(generator, "last_finish_reason", None),
        "runtime_model": getattr(generator, "last_model", None),
        "retry_count": getattr(generator, "last_retry_count", 0),
        "latency_ms": latency_ms,
    }


def upsert_briefing(
    db: Session,
    version_id: UUID,
    key: str,
    document: dict,
    *,
    overwrite: bool = False,
) -> None:
    """Dialect-safe insert/upsert into the Briefing cache table."""
    if db.get_bind().dialect.name == "postgresql":
        stmt = insert(Briefing).values(version_id=version_id, key=key, document=document)
        if overwrite:
            stmt = stmt.on_conflict_do_update(
                index_elements=[Briefing.version_id, Briefing.key],
                set_={"document": document},
            )
        else:
            stmt = stmt.on_conflict_do_nothing()
        db.execute(stmt)
        return
    existing = db.scalar(
        select(Briefing).where(Briefing.version_id == version_id, Briefing.key == key)
    )
    if existing is None:
        db.add(Briefing(version_id=version_id, key=key, document=document))
    elif overwrite:
        existing.document = document
