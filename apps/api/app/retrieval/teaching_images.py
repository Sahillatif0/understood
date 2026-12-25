"""Optional concept art. The image transport never reads the repository index."""

import base64
import json
import logging
import re
from time import monotonic
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import text

from app.core.config import ROOT
from app.core.http import fail
from app.experience.models import Briefing
from app.intelligence.providers import resolved_provider_settings, source_sharing_permitted
from app.learning.grounded import digest

IMAGE_URL = "https://api.openai.com/v1/images/generations"
STYLE = (
    "A warm editorial illustration for an engineering field guide, hand-drawn ink and soft "
    "watercolor on cream paper, with a clear focal point. Depict the analogy conceptually. "
    "Use no text, technical labels, code, trademarks, or inferred implementation details. "
)
MAX_BODY = 4 * 1024 * 1024
PNG_HEADER = bytes.fromhex("89504e470d0a1a0a0000000d49484452")
logger = logging.getLogger(__name__)


class ImageSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="UNDERSTOOD_", env_file=ROOT / ".env", extra="ignore"
    )
    allow_image_generation: bool = False
    image_api_key: SecretStr | None = None
    image_model: Literal["gpt-image-2.5-flare", "gpt-image-2.5-sunburst"] = "gpt-image-2.5-flare"


class ImageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    brief: str = Field(min_length=8, max_length=400)
    consent: Literal[True]

    @field_validator("consent", mode="before")
    @classmethod
    def require_explicit_consent(cls, value):
        if value is not True:
            raise ValueError("Explicit illustration sharing consent is required.")
        return value

    @field_validator("brief")
    @classmethod
    def conceptual_brief(cls, value: str) -> str:
        if re.search(
            r"[^\w .,!?\-’']|\b[A-Z_]{3,}\b|\b\w{25,}\b",
            value,
        ) or re.search(r"\b(?:secret|password|api key|access token)\b", value, re.IGNORECASE):
            raise ValueError("Use a short description with conceptual objects and no code.")
        return " ".join(value.split())


def generate_image(
    settings: ImageSettings, brief: str, *, transport: httpx.BaseTransport | None = None
) -> dict:
    if not (settings.allow_image_generation and settings.image_api_key):
        raise fail(503, "image_disabled", "Illustration generation is disabled.")
    if not resolved_provider_settings().allow_source_sharing or not source_sharing_permitted():
        raise fail(403, "image_sharing_disabled", "External sharing is disabled for this project.")
    body = {
        "model": settings.image_model,
        "prompt": STYLE + ImageRequest.conceptual_brief(brief),
        "n": 1,
        "size": "1024x1024",
        "quality": "low",
        "output_format": "png",
        "stream": False,
    }
    started = monotonic()
    try:
        with (
            httpx.Client(
                transport=transport,
                trust_env=False,
                timeout=httpx.Timeout(65, connect=5),
            ) as client,
            client.stream(
                "POST",
                IMAGE_URL,
                json=body,
                headers={
                    "Authorization": f"Bearer {settings.image_api_key.get_secret_value()}",
                    "Accept-Encoding": "identity",
                },
            ) as response,
        ):
            response.raise_for_status()
            content = bytearray()
            for chunk in response.iter_bytes(chunk_size=65536):
                if monotonic() - started > 70 or len(content) + len(chunk) > MAX_BODY:
                    raise ValueError("Illustration response exceeded limits.")
                content.extend(chunk)
        payload = json.loads(content)
        encoded = payload["data"][0]["b64_json"]
        png = base64.b64decode(encoded, validate=True)
        if (
            not png.startswith(PNG_HEADER)
            or png[16:24] != b"\x00\x00\x04\x00" * 2
            or not png.endswith(bytes.fromhex("0000000049454e44ae426082"))
        ):
            raise ValueError("Illustration is not a bounded PNG.")
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as exc:
        status = exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else None
        logger.info(
            "teaching_image_failed model=%s status=%s category=%s duration_ms=%d requests=1",
            settings.image_model,
            status,
            type(exc).__name__,
            round((monotonic() - started) * 1000),
        )
        raise fail(502, "image_failed", "The illustration could not be generated.") from exc
    usage = payload.get("usage")
    return {
        "png_base64": encoded,
        "model": settings.image_model,
        "usage": {
            key: usage[key]
            for key in ("input_tokens", "output_tokens", "total_tokens")
            if isinstance(usage, dict) and type(usage.get(key)) is int and usage[key] >= 0
        }
        or None,
        "duration_ms": round((monotonic() - started) * 1000),
    }


def lesson_image(db, version_id, request: ImageRequest) -> dict:
    if not resolved_provider_settings().allow_source_sharing or not source_sharing_permitted():
        raise fail(403, "image_sharing_disabled", "External sharing is disabled for this project.")
    settings = ImageSettings()
    if not settings.allow_image_generation:
        raise fail(503, "image_disabled", "Illustration generation is disabled.")
    key_hash = digest(
        ["openai-image-v1", str(version_id), settings.image_model, STYLE, request.brief]
    )
    key = f"teaching-image:{key_hash}"
    # Serialize identical requests without queueing browsers behind a long illustration call.
    if db.get_bind().dialect.name == "postgresql":
        locked = db.scalar(
            text("SELECT pg_try_advisory_xact_lock(:key)"),
            {"key": int.from_bytes(bytes.fromhex(key_hash[:16]), "big", signed=True)},
        )
        if not locked:
            raise fail(409, "image_pending", "This illustration is already being prepared.")
    saved = db.get(Briefing, (version_id, key))
    if saved:
        return {**saved.document, "cached": True, "physical_requests": 0}
    image = generate_image(settings, request.brief)
    db.add(Briefing(version_id=version_id, key=key, document=image))
    return {**image, "cached": False, "physical_requests": 1}
