"""Structured learning generation on the shared V3 provider, cache and request budget."""

import json
from hashlib import sha256
from time import monotonic

from pydantic import ValidationError
from sqlalchemy import select

from app.experience.models import Briefing
from app.intelligence.generation import UsageLimits, _validate_schema
from app.intelligence.generation_budget import (
    reserve_daily_budget,
    try_acquire_advisory_lock,
)
from app.intelligence.providers import (
    ProviderUnavailable,
    configured_v3_generator,
    resolved_provider_settings,
    v3_provider_identity,
)
from app.intelligence.runner import (
    acquire_concurrency_slot,
    acquire_key_lock,
    estimate_tokens,
    extract_usage,
    upsert_briefing,
)
from app.repositories.models import RepositoryVersion


def digest(value) -> str:
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def structured_learning(
    db, version_id, task, prompt, payload, schema, validate, *, request=False, generator=None
):
    provider, model, endpoint = v3_provider_identity(resolved_provider_settings())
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
                        value,
                        data=data,
                        cached=True,
                        usage={"requests": 0, "provider": provider, "model": model},
                    )
                    return True
        return False

    if load() or not request or generator is None:
        return result
    _validate_schema(schema)
    limits = UsageLimits()
    estimate = estimate_tokens(prompt, payload, schema, completion_reserve=1300)
    if estimate > limits.request_tokens:
        return result | {"status": "unavailable", "message": "The lesson exceeds the input budget."}
    with acquire_key_lock(key) as key_acquired, acquire_concurrency_slot() as slot_acquired:
        if not key_acquired or not slot_acquired:
            return result | {
                "status": "unavailable",
                "message": "Another generation is in progress.",
            }
        if not try_acquire_advisory_lock(db):
            return result | {
                "status": "unavailable",
                "message": "Another generation is in progress.",
            }
        if load():
            return result
        if not reserve_daily_budget(
            db,
            version_id=version_id,
            estimate=estimate,
            daily_requests=limits.daily_requests,
            daily_tokens=limits.daily_tokens,
        ):
            return result | {"status": "unavailable", "message": "Daily generation budget reached."}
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
            result["usage"].update(
                extract_usage(generator, latency_ms=round((monotonic() - start) * 1000))
            )
        if result["data"] is not None:
            upsert_briefing(db, version_id, key, result)
            if reuse_key:
                upsert_briefing(db, version_id, reuse_key, result)
            db.flush()
        return result
