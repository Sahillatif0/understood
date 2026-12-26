import json
import math
import random
import re
from contextvars import ContextVar
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from functools import cache
from hashlib import sha256
from time import monotonic, sleep
from typing import Literal, Protocol

import httpx
from pydantic import Field, HttpUrl, SecretStr, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.config import ROOT

remote_source_allowed: ContextVar[bool] = ContextVar("remote_source_allowed", default=True)
remote_source_repository: ContextVar[str | None] = ContextVar(
    "remote_source_repository", default=None
)
automatic_generation_allowed: ContextVar[bool] = ContextVar(
    "automatic_generation_allowed", default=True
)


def _repository_remote_permission(repository_id: str) -> bool:
    from uuid import UUID

    from sqlalchemy.exc import SQLAlchemyError

    from app.core.database import get_session_factory
    from app.repositories.models import Repository

    try:
        with get_session_factory()() as db:
            repository = db.get(Repository, UUID(repository_id))
            return bool(
                repository and repository.source_kind == "local" and repository.allow_remote_source
            )
    except (SQLAlchemyError, ValueError, OSError):
        return False


def source_sharing_permitted() -> bool:
    if not remote_source_allowed.get():
        return False
    repository_id = remote_source_repository.get()
    return repository_id is None or _repository_remote_permission(repository_id)


class ProviderSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="UNDERSTOOD_", env_file=ROOT / ".env", extra="ignore"
    )
    allow_source_sharing: bool = False
    v3_generation_provider: Literal["chat_completions", "chatgpt", "anthropic"] = "chat_completions"
    chatgpt_model: str = "gpt-6.2-sol"
    allow_chatgpt_source_sharing: bool = False
    model_base_url: HttpUrl | None = None
    model_api_key: SecretStr | None = None
    chat_base_url: HttpUrl | None = None
    chat_api_key: SecretStr | None = None
    chat_model: str | None = Field(default=None, max_length=128)
    embedding_model: str | None = Field(default=None, max_length=128)
    embedding_dimensions: int | None = Field(default=None, ge=1, le=4096)

    @field_validator("model_base_url", "chat_base_url")
    @classmethod
    def safe_model_url(cls, value: HttpUrl | None) -> HttpUrl | None:
        if value is None:
            return None
        if value.username or value.password or value.query or value.fragment:
            raise ValueError("Model endpoint URLs must omit credentials, queries and fragments.")
        if value.scheme != "https" and value.host not in {"localhost", "127.0.0.1", "[::1]"}:
            raise ValueError("Remote model endpoints must use HTTPS.")
        return value


class ProviderUnavailable(RuntimeError):
    def __init__(
        self,
        message: str,
        *,
        status: int | None = None,
        code: str | None = None,
        diagnostics: dict | None = None,
    ):
        super().__init__(message)
        self.status = status
        self.code = code
        self.diagnostics = diagnostics or {}
        self.retry_after_seconds: int | None = None


def _retry_after_seconds(header: str | None) -> int:
    """Accept delay-seconds and HTTP dates without retaining provider header text."""
    value = (header or "").strip()
    if re.fullmatch(r"[0-9]{1,12}", value):
        delay = int(value)
    else:
        try:
            deadline = parsedate_to_datetime(value[:128])
            delay = math.ceil((deadline - datetime.now(UTC)).total_seconds())
        except (TypeError, ValueError, OverflowError):
            return 60
    return max(1, min(delay, 3600))


def _provider_error(status: int, body: bytes) -> ProviderUnavailable:
    # Provider errors may echo prompts, source, or credentials in message/failed_generation.
    # Preserve only recognized, constant diagnostic sentences and safe identifier codes.
    code = None
    detail = None
    diagnostics = {}
    try:
        error = json.loads(body).get("error", {})
        raw_code = error.get("code")
        if isinstance(raw_code, str) and re.fullmatch(r"[a-z_]{1,64}", raw_code):
            if raw_code in {
                "json_validate_failed",
                "tool_use_failed",
                "invalid_request_error",
                "model_not_found",
                "invalid_api_key",
                "rate_limit_exceeded",
            }:
                code = raw_code
        raw_message = error.get("message", "")
        if isinstance(raw_message, str):
            message = raw_message.casefold()
            if (
                status in (400, 422)
                and any(key in message for key in ("response_format", "json_object", "json mode"))
                and any(
                    word in message
                    for word in (
                        "unsupported",
                        "not supported",
                        "does not support",
                        "not available",
                        "unknown parameter",
                        "unrecognized",
                        "not permitted",
                    )
                )
            ):
                diagnostics["json_mode_unsupported"] = True
            for known in (
                "Failed to generate JSON.",
                "Failed to call a function.",
                "Generated JSON does not match the expected schema.",
                "Invalid API Key",
            ):
                if raw_message.casefold().startswith(known.casefold()):
                    detail = raw_message[: len(known)]
                    break
        failed = error.get("failed_generation")
        if isinstance(failed, str):
            diagnostics["failed_generation_characters"] = len(failed)
            try:
                json.loads(failed)
            except (ValueError, RecursionError):
                diagnostics["failed_generation_valid_json"] = False
            else:
                diagnostics["failed_generation_valid_json"] = True
    except (ValueError, TypeError, AttributeError, RecursionError):
        pass
    parts = [f"Model provider returned HTTP {status}."]
    if code:
        parts.append(f"Code: {code}.")
    parts.append(detail or "Provider message redacted or unavailable.")
    return ProviderUnavailable(" ".join(parts), status=status, code=code, diagnostics=diagnostics)


class Embedder(Protocol):
    @property
    def key(self) -> str: ...

    def embed(self, texts: list[str]) -> list[list[float]]: ...


class Generator(Protocol):
    def generate_structured(self, system: str, payload: dict) -> object: ...


TRANSIENT_STATUSES = frozenset({429, 502, 503, 504})
MAX_TRANSIENT_RETRIES = 2


class OpenAICompatible:
    def __init__(self, settings: ProviderSettings) -> None:
        self.settings = settings
        self.request_deadline: float | None = None
        self.last_usage: dict | None = None
        self.last_finish_reason: str | None = None
        self.max_retries = MAX_TRANSIENT_RETRIES
        self.last_retry_count: int = 0
        self._client: httpx.Client | None = None

    def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None

    def _get_client(self, headers: dict[str, str], timeout: float) -> httpx.Client:
        if self._client is None or self._client.is_closed:
            self._client = httpx.Client(headers=headers, trust_env=False, timeout=timeout)
        return self._client

    @property
    def key(self) -> str:
        value = (
            str(self.settings.model_base_url),
            self.settings.embedding_model,
            self.settings.embedding_dimensions,
        )
        return sha256(json.dumps(value).encode()).hexdigest()

    def _post(self, path: str, payload: dict) -> dict:
        settings = self.settings
        if not source_sharing_permitted():
            raise ProviderUnavailable("Remote source sharing is disabled for this repository.")
        if not settings.allow_source_sharing or settings.model_base_url is None:
            raise ProviderUnavailable("Model source sharing has not been configured.")
        headers = {"Accept-Encoding": "identity"}
        if settings.model_api_key is not None:
            headers["Authorization"] = f"Bearer {settings.model_api_key.get_secret_value()}"
        endpoint = str(settings.model_base_url).rstrip("/") + "/" + path
        self.last_retry_count = 0
        for attempt in range(self.max_retries + 1):
            remaining = (
                45.0 if self.request_deadline is None else self.request_deadline - monotonic()
            )
            if remaining <= 0:
                raise ProviderUnavailable("Investigation time limit reached.")
            deadline = monotonic() + min(45.0, remaining)
            try:
                client = self._get_client(headers, min(30.0, remaining))
                with client.stream(
                    "POST",
                    endpoint,
                    json=payload,
                    headers=headers,
                    timeout=min(30.0, remaining),
                ) as response:
                    body = bytearray()
                    encoding = response.headers.get("Content-Encoding", "identity").lower()
                    if encoding != "identity":
                        raise ProviderUnavailable("Model response used unsupported compression.")
                    if response.is_error:
                        if not response.is_stream_consumed:
                            for chunk in response.iter_raw():
                                if monotonic() > deadline:
                                    raise ProviderUnavailable(
                                        "Model request exceeded the time limit."
                                    )
                                if len(body) + len(chunk) > 4 * 1024 * 1024:
                                    raise ProviderUnavailable(
                                        "Model response exceeded the size limit."
                                    )
                                body.extend(chunk)
                        else:
                            body.extend(response.content[: 4 * 1024 * 1024])
                        if (
                            response.status_code in TRANSIENT_STATUSES
                            and attempt < self.max_retries
                        ):
                            delay = min(2.0, 0.25 * (2**attempt) + random.uniform(0.0, 0.1))
                            if self.request_deadline is None or (
                                monotonic() + delay < self.request_deadline - 1.0
                            ):
                                self.last_retry_count += 1
                                sleep(delay)
                                continue
                        error = _provider_error(response.status_code, body)
                        if response.status_code == 429:
                            error.retry_after_seconds = _retry_after_seconds(
                                response.headers.get("Retry-After")
                            )
                        raise error
                    if not response.is_stream_consumed:
                        for chunk in response.iter_raw():
                            if monotonic() > deadline:
                                raise ProviderUnavailable("Model request exceeded the time limit.")
                            if len(body) + len(chunk) > 4 * 1024 * 1024:
                                raise ProviderUnavailable("Model response exceeded the size limit.")
                            body.extend(chunk)
                    else:
                        body.extend(response.content[: 4 * 1024 * 1024])
                output = json.loads(body)
                break
            except (httpx.ConnectError, httpx.RemoteProtocolError) as exc:
                if attempt < self.max_retries:
                    delay = min(2.0, 0.25 * (2**attempt) + random.uniform(0.0, 0.1))
                    if self.request_deadline is None or (
                        monotonic() + delay < self.request_deadline - 1.0
                    ):
                        self.last_retry_count += 1
                        sleep(delay)
                        continue
                raise ProviderUnavailable("Could not read the model provider response.") from exc
            except httpx.TimeoutException as exc:
                raise ProviderUnavailable("Model request timed out. Try again.") from exc
            except (httpx.HTTPError, ValueError, RecursionError) as exc:
                raise ProviderUnavailable("Could not read the model provider response.") from exc
        if not isinstance(output, dict):
            raise ProviderUnavailable("Model output was invalid.")
        return output

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not self.settings.embedding_model or not 1 <= len(texts) <= 17:
            raise ProviderUnavailable("Embedding is unavailable for this request.")
        payload = {
            "model": self.settings.embedding_model,
            "input": texts,
            "encoding_format": "float",
        }
        if self.settings.embedding_dimensions is not None:
            payload["dimensions"] = self.settings.embedding_dimensions
        response = self._post("embeddings", payload)
        return self.validate_embeddings(response, len(texts), self.settings.embedding_dimensions)

    @staticmethod
    def validate_embeddings(
        response: dict, count: int, dimensions: int | None = None
    ) -> list[list[float]]:
        try:
            items = response["data"]
            if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
                raise ValueError
            # Gemini omits index zero from its JSON response.
            indexes = [item.get("index", 0) for item in items]
            if sorted(indexes) != list(range(count)):
                raise ValueError("Unexpected vector indexes.")
            ordered = [item for _, item in sorted(zip(indexes, items, strict=True))]
            vectors = [item["embedding"] for item in ordered]
            width = dimensions or len(vectors[0])
            if not 1 <= width <= 4096:
                raise ValueError("Unexpected embedding dimensions.")
            normalized = []
            for vector in vectors:
                if not isinstance(vector, list) or len(vector) != width:
                    raise ValueError("Unexpected embedding dimensions.")
                if not all(
                    type(value) in (int, float) and math.isfinite(value) for value in vector
                ):
                    raise ValueError("Unexpected embedding value.")
                magnitude = math.hypot(*vector)
                if not magnitude or not math.isfinite(magnitude):
                    raise ValueError("Unexpected embedding magnitude.")
                normalized.append([value / magnitude for value in vector])
        except (KeyError, TypeError, ValueError, IndexError, OverflowError) as exc:
            raise ProviderUnavailable("Model returned invalid embeddings.") from exc
        return normalized

    def generate_structured(self, system: str, payload: dict) -> object:
        if not self.settings.chat_model:
            raise ProviderUnavailable("A chat model has not been configured.")
        self.last_usage = None
        self.last_finish_reason = None
        body = {
            "model": self.settings.chat_model,
            "max_tokens": 650,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
            ],
        }
        try:
            response = self._post("chat/completions", body)
        except ProviderUnavailable as exc:
            if not exc.diagnostics.get("json_mode_unsupported"):
                raise
            # Keep the same instructions and downstream validation on plain chat endpoints.
            body.pop("response_format")
            response = self._post("chat/completions", body)
        self.last_usage = response.get("usage") if isinstance(response.get("usage"), dict) else None
        try:
            choice = response["choices"][0]
            self.last_finish_reason = choice.get("finish_reason")
            if choice.get("finish_reason") == "length":
                raise ProviderUnavailable("Model response was truncated. Try again.")
            content = choice["message"]["content"]
            if not isinstance(content, str):
                raise ValueError("Missing completion content")
            return json.loads(_strip_json_fence(content))
        except (KeyError, TypeError, ValueError, IndexError, RecursionError) as exc:
            raise ProviderUnavailable("Model answer was not valid JSON.") from exc

    def generate_json_schema(
        self,
        system: str,
        payload: dict,
        schema: dict,
        *,
        max_completion_tokens: int = 1000,
        reasoning_effort: str = "low",
    ) -> object:
        choice = self._bounded_completion(
            system, payload, schema, max_completion_tokens, reasoning_effort
        )
        try:
            return json.loads(choice["message"]["content"])
        except (KeyError, TypeError, ValueError, IndexError, RecursionError) as exc:
            raise ProviderUnavailable("Model investigation response was invalid.") from exc

    def generate_plain_completion(
        self,
        system: str,
        payload: dict,
        *,
        max_completion_tokens: int,
        reasoning_effort: str,
    ) -> str:
        """Experimental completion without provider-enforced output formatting."""
        choice = self._bounded_completion(
            system, payload, None, max_completion_tokens, reasoning_effort
        )
        message = choice.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if self.last_finish_reason != "stop" or not isinstance(content, str) or not content.strip():
            raise ProviderUnavailable("Model completion was empty or incomplete.")
        return content

    def _bounded_completion(
        self,
        system: str,
        payload: dict,
        schema: dict | None,
        max_completion_tokens: int,
        reasoning_effort: str,
    ) -> dict:
        self.last_usage = None
        self.last_finish_reason = None
        options = {}
        if (
            self.settings.model_base_url
            and self.settings.model_base_url.host == "api.groq.com"
            and (self.settings.chat_model or "").startswith("openai/gpt-oss-")
        ):
            options = {"reasoning_effort": reasoning_effort}
        body = {"model": self.settings.chat_model, "max_completion_tokens": max_completion_tokens}
        if schema is not None:
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": "investigation_response",
                    "strict": True,
                    "schema": schema,
                },
            }
        body["messages"] = [
            {"role": "system", "content": system},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
        ]
        body.update(options)
        response = self._post("chat/completions", body)
        self.last_usage = response.get("usage") if isinstance(response.get("usage"), dict) else None
        try:
            choice = response["choices"][0]
            if not isinstance(choice, dict):
                raise ValueError("Invalid completion choice.")
            self.last_finish_reason = choice.get("finish_reason")
            if choice.get("finish_reason") == "length":
                raise ProviderUnavailable("Model response was truncated. Try again.")
            return choice
        except (KeyError, TypeError, ValueError, IndexError, RecursionError) as exc:
            raise ProviderUnavailable("Model investigation response was invalid.") from exc


def _strip_json_fence(text: str) -> str:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if len(lines) >= 2 and lines[-1].strip() == "```":
            return "\n".join(lines[1:-1]).strip()
    return cleaned


class AnthropicMessages:
    """Adapter for the native Anthropic Messages API (``/v1/messages``)."""

    ANTHROPIC_VERSION = "2023-06-01"

    def __init__(self, settings: ProviderSettings) -> None:
        self.settings = settings
        self.request_deadline: float | None = None
        self.last_usage: dict | None = None
        self.last_finish_reason: str | None = None
        self.last_retry_count: int = 0
        self._client: httpx.Client | None = None

    def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None

    def _get_client(self, timeout: float) -> httpx.Client:
        if self._client is None or self._client.is_closed:
            self._client = httpx.Client(trust_env=False, timeout=timeout)
        return self._client

    def _post(self, payload: dict) -> dict:
        settings = self.settings
        if not source_sharing_permitted():
            raise ProviderUnavailable("Remote source sharing is disabled for this repository.")
        base_url = settings.chat_base_url
        api_key = settings.chat_api_key
        if not settings.allow_source_sharing or base_url is None or api_key is None:
            raise ProviderUnavailable("Anthropic source sharing has not been configured.")
        headers = {
            "Accept-Encoding": "identity",
            "Content-Type": "application/json",
            "x-api-key": api_key.get_secret_value(),
            "anthropic-version": self.ANTHROPIC_VERSION,
        }
        endpoint = str(base_url).rstrip("/") + "/messages"
        self.last_retry_count = 0
        for attempt in range(MAX_TRANSIENT_RETRIES + 1):
            remaining = (
                45.0 if self.request_deadline is None else self.request_deadline - monotonic()
            )
            if remaining <= 0:
                raise ProviderUnavailable("Investigation time limit reached.")
            deadline = monotonic() + min(45.0, remaining)
            try:
                client = self._get_client(min(30.0, remaining))
                with client.stream(
                    "POST",
                    endpoint,
                    json=payload,
                    headers=headers,
                    timeout=min(30.0, remaining),
                ) as response:
                    body = bytearray()
                    encoding = response.headers.get("Content-Encoding", "identity").lower()
                    if encoding != "identity":
                        raise ProviderUnavailable("Model response used unsupported compression.")
                    if not response.is_stream_consumed:
                        for chunk in response.iter_raw():
                            if monotonic() > deadline:
                                raise ProviderUnavailable("Model request exceeded the time limit.")
                            if len(body) + len(chunk) > 4 * 1024 * 1024:
                                raise ProviderUnavailable("Model response exceeded the size limit.")
                            body.extend(chunk)
                    else:
                        body.extend(response.content[: 4 * 1024 * 1024])
                    if response.is_error:
                        if (
                            response.status_code in TRANSIENT_STATUSES
                            and attempt < MAX_TRANSIENT_RETRIES
                        ):
                            delay = min(2.0, 0.25 * (2**attempt) + random.uniform(0.0, 0.1))
                            if self.request_deadline is None or (
                                monotonic() + delay < self.request_deadline - 1.0
                            ):
                                self.last_retry_count += 1
                                sleep(delay)
                                continue
                        raise _provider_error(response.status_code, body)
                output = json.loads(body)
                break
            except (httpx.ConnectError, httpx.RemoteProtocolError) as exc:
                if attempt < MAX_TRANSIENT_RETRIES:
                    delay = min(2.0, 0.25 * (2**attempt) + random.uniform(0.0, 0.1))
                    if self.request_deadline is None or (
                        monotonic() + delay < self.request_deadline - 1.0
                    ):
                        self.last_retry_count += 1
                        sleep(delay)
                        continue
                raise ProviderUnavailable("Could not read the model provider response.") from exc
            except httpx.TimeoutException as exc:
                raise ProviderUnavailable("Model request timed out. Try again.") from exc
            except (httpx.HTTPError, ValueError, RecursionError) as exc:
                raise ProviderUnavailable("Could not read the model provider response.") from exc
        if not isinstance(output, dict):
            raise ProviderUnavailable("Model output was invalid.")
        return output

    def _run(self, system: str, payload: dict, max_tokens: int) -> str:
        if not self.settings.chat_model:
            raise ProviderUnavailable("A chat model has not been configured.")
        self.last_usage = None
        self.last_finish_reason = None
        response = self._post(
            {
                "model": self.settings.chat_model,
                "max_tokens": max_tokens,
                "system": system,
                "messages": [
                    {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
                ],
            }
        )
        raw_usage = response.get("usage")
        if isinstance(raw_usage, dict):
            prompt_tokens = raw_usage.get("input_tokens")
            completion_tokens = raw_usage.get("output_tokens")
            total = (
                prompt_tokens + completion_tokens
                if isinstance(prompt_tokens, int) and isinstance(completion_tokens, int)
                else None
            )
            self.last_usage = {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": total,
            }
        stop_reason = response.get("stop_reason")
        self.last_finish_reason = (
            "length" if stop_reason == "max_tokens" else "stop" if stop_reason else None
        )
        if stop_reason == "max_tokens":
            raise ProviderUnavailable("Model response was truncated. Try again.")
        blocks = response.get("content")
        if not isinstance(blocks, list):
            raise ProviderUnavailable("Model investigation response was invalid.")
        text = "".join(
            block.get("text", "")
            for block in blocks
            if isinstance(block, dict) and block.get("type") == "text"
        )
        if not text.strip():
            raise ProviderUnavailable("Model completion was empty or incomplete.")
        return text

    def generate_structured(self, system: str, payload: dict) -> object:
        instruction = (
            system.rstrip()
            + "\n\nRespond with ONLY a single valid JSON object. Do not include markdown fences."
        )
        text = self._run(instruction, payload, max_tokens=650)
        try:
            return json.loads(_strip_json_fence(text))
        except (ValueError, RecursionError) as exc:
            raise ProviderUnavailable("Model answer was not valid JSON.") from exc

    def generate_json_schema(
        self,
        system: str,
        payload: dict,
        schema: dict,
        *,
        max_completion_tokens: int = 1000,
        reasoning_effort: str = "low",
    ) -> object:
        del reasoning_effort
        instruction = (
            system.rstrip()
            + "\n\nRespond with ONLY a single valid JSON object matching this JSON Schema "
            "(no markdown fences, no commentary):\n" + json.dumps(schema, ensure_ascii=False)
        )
        text = self._run(instruction, payload, max_tokens=max_completion_tokens)
        try:
            return json.loads(_strip_json_fence(text))
        except (ValueError, RecursionError) as exc:
            raise ProviderUnavailable("Model investigation response was invalid.") from exc

    def generate_plain_completion(
        self,
        system: str,
        payload: dict,
        *,
        max_completion_tokens: int,
        reasoning_effort: str,
    ) -> str:
        del reasoning_effort
        return self._run(system, payload, max_tokens=max_completion_tokens)


@cache
def provider_settings() -> ProviderSettings:
    # Invalid optional model settings must not disable the local keyword path.
    try:
        return ProviderSettings()
    except ValidationError:
        return ProviderSettings.model_construct(allow_source_sharing=False)


def resolved_provider_settings() -> ProviderSettings:
    from app.intelligence.provider_store import effective_provider_settings

    return effective_provider_settings(provider_settings())


def configured_embedder() -> Embedder | None:
    if not remote_source_allowed.get():
        return None
    from app.intelligence.provider_store import embedding_settings

    settings = embedding_settings(provider_settings())
    if settings.allow_source_sharing and settings.model_base_url and settings.embedding_model:
        return OpenAICompatible(settings)
    return None


def configured_generator() -> Generator | None:
    if not remote_source_allowed.get():
        return None
    settings = resolved_provider_settings()
    if settings.v3_generation_provider == "anthropic":
        if (
            settings.allow_source_sharing
            and settings.chat_model
            and settings.chat_base_url
            and settings.chat_api_key
        ):
            return AnthropicMessages(settings)
        return None
    if settings.chat_base_url:
        settings = settings.model_copy(
            update={
                "model_base_url": settings.chat_base_url,
                "model_api_key": settings.chat_api_key,
            }
        )
    if settings.allow_source_sharing and settings.model_base_url and settings.chat_model:
        return OpenAICompatible(settings)
    return None


def v3_provider_identity(settings: ProviderSettings) -> tuple[str, str, str]:
    if settings.v3_generation_provider == "chatgpt":
        return "chatgpt_responses", settings.chatgpt_model, "https://api.openai.com/v1"
    if settings.v3_generation_provider == "anthropic":
        return (
            "anthropic_messages",
            settings.chat_model or "unconfigured",
            str(settings.chat_base_url or "https://api.anthropic.com/v1"),
        )
    return (
        "chat_completions",
        settings.chat_model or "unconfigured",
        str(settings.chat_base_url or settings.model_base_url or ""),
    )


def configured_v3_generator():
    if not remote_source_allowed.get():
        return None
    settings = resolved_provider_settings()
    if settings.v3_generation_provider == "chatgpt":
        from app.intelligence.chatgpt import ChatGPTResponses

        if not (settings.allow_source_sharing and settings.allow_chatgpt_source_sharing):
            return None
        return ChatGPTResponses(
            settings.chatgpt_model,
            source_authorized=True,
        )
    return configured_generator()
