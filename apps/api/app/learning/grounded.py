"""Structured learning generation on the shared V3 provider, cache and request budget."""

import json
from datetime import UTC, datetime
from hashlib import sha256
from time import monotonic
from uuid import uuid4

from pydantic import ValidationError
from sqlalchemy import select, text

from app.core.database import get_session_factory
from app.experience.models import Briefing
from app.intelligence.generation import UsageLimits, _generation_lock, _validate_schema
from app.intelligence.providers import (
    ProviderUnavailable,
    configured_v3_generator,
    provider_settings,
    v3_provider_identity,
)
from app.repositories.models import RepositoryVersion


def digest(value) -> str:
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def structured_learning(
    db, version_id, task, prompt, payload, schema, validate, *, request=False, generator=None
):
    provider, model, endpoint = v3_provider_identity(provider_settings())
    identity = digest(
        [task, prompt, payload, schema, provider, model, digest(endpoint), "low", 1300]
    )
    key = f"v3-learning:{task}:{identity}"
    reuse_key = None
    if task == "lesson" and isinstance(payload.get("evidence"), list):
        # Evidence identifiers include the source location and complete excerpt hash.
        # Only the snapshot identifier changes when the exact same evidence recurs.
        reusable = {
            **payload,
            "evidence": [
                {k: v for k, v in item.items() if k != "version_id"} for item in payload["evidence"]
            ],
        }
        reuse_key = "v3-learning-reuse:lesson:" + digest(
            [task, prompt, reusable, schema, provider, model, digest(endpoint), "low", 1300]
        )
    if generator is None:
        generator = configured_v3_generator()
    result = {
        "status": "not_requested" if generator else "unavailable",
        "cached": False,
        "data": None,
        "message": None,
        "usage": {"requests": 0, "provider": provider, "model": model},
    }

    def load():
        saved = db.get(Briefing, (version_id, key))
        if saved:
            value = saved.document
            result.update(
                value,
                cached=True,
                usage={"requests": 0, "provider": provider, "model": model},
            )
            return True
        if reuse_key:
            version = db.get(RepositoryVersion, version_id)
            if version and version.published_at is not None:
                previous = db.scalars(
                    select(Briefing)
                    .join(RepositoryVersion, Briefing.version_id == RepositoryVersion.id)
                    .where(
                        Briefing.key == reuse_key,
                        RepositoryVersion.repository_id == version.repository_id,
                        RepositoryVersion.published_at < version.published_at,
                        RepositoryVersion.id != version_id,
                    )
                    .order_by(RepositoryVersion.published_at.desc(), RepositoryVersion.id)
                )
                for candidate in previous:
                    value = candidate.document
                    try:
                        data, _ = validate(value["data"])
                    except (KeyError, ValueError, ValidationError):
                        continue
                    result.update(
                        value, data=data, cached=True,
                        usage={"requests": 0, "provider": provider, "model": model},
                    )
                    return True
        return False

    if load() or not request or generator is None:
        return result
    _validate_schema(schema)
    limits = UsageLimits()
    estimate = (len(json.dumps([prompt, payload, schema], ensure_ascii=False).encode()) // 3) + 1400
    if estimate > limits.request_tokens:
        return result | {"status": "unavailable", "message": "The lesson exceeds the input budget."}
    if not _generation_lock.acquire(blocking=False):
        return result | {"status": "unavailable", "message": "Another generation is in progress."}
    try:
        postgres = db.get_bind().dialect.name == "postgresql"
        if postgres and not db.scalar(
            text("SELECT pg_try_advisory_xact_lock(:key)"), {"key": 0x554E445633}
        ):
            return result | {
                "status": "unavailable",
                "message": "Another generation is in progress.",
            }
        if load():
            return result
        day = datetime.now(UTC).date().isoformat()
        records = db.scalars(
            select(Briefing.document).where(Briefing.key.like("v3-usage:%")).limit(10000)
        )
        daily = [item for item in records if item.get("date") == day]
        if len(daily) >= limits.daily_requests or (
            sum(item.get("reserved_tokens", 0) for item in daily) + estimate > limits.daily_tokens
        ):
            return result | {"status": "unavailable", "message": "Daily generation budget reached."}
        ledger = Briefing(
            version_id=version_id,
            key="v3-usage:" + str(uuid4()),
            document={"date": day, "reserved_tokens": estimate},
        )
        if postgres:
            with get_session_factory().begin() as tracker:
                tracker.add(ledger)
        else:
            db.add(ledger)
        start = monotonic()
        result["usage"].update(requests=1, estimated_tokens=estimate)
        try:
            raw = generator.generate_json_schema(
                prompt,
                payload,
                schema,
                max_completion_tokens=1300,
            )
            result["data"], partial = validate(raw)
            result["status"] = "partial" if partial else "generated"
        except ProviderUnavailable as exc:
            result.update(status="failed", message=str(exc))
            result["provider_error"] = {"code": exc.code, "status": exc.status}
        except (ValidationError, ValueError):
            result.update(
                status="failed", message="The response failed learning evidence validation."
            )
        finally:
            usage = getattr(generator, "last_usage", None) or {}
            result["usage"].update(
                input_tokens=usage.get("prompt_tokens"),
                output_tokens=usage.get("completion_tokens"),
                total_tokens=usage.get("total_tokens"),
                reasoning_tokens=(usage.get("completion_tokens_details") or {}).get(
                    "reasoning_tokens"
                ),
                runtime_model=getattr(generator, "last_model", None),
                finish_reason=getattr(generator, "last_finish_reason", None),
                latency_ms=round((monotonic() - start) * 1000),
            )
        if result["data"] is not None:
            db.add(Briefing(version_id=version_id, key=key, document=result))
            if reuse_key:
                db.add(Briefing(version_id=version_id, key=reuse_key, document=result))
            db.flush()
        return result
    finally:
        _generation_lock.release()
