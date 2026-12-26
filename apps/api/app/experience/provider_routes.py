"""API routes for connecting, testing, switching, and disconnecting AI providers."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from threading import Event, Lock, Thread
from time import monotonic
from typing import Any, Literal

import httpx
from fastapi import APIRouter
from filelock import Timeout
from pydantic import BaseModel, Field

from app.core.http import fail
from app.intelligence import chatgpt
from app.intelligence.provider_store import (
    ProviderSpec,
    chatgpt_signed_in,
    embedding_store,
    forget_check,
    get_provider_spec,
    list_providers,
    load_provider_store,
    provider_store_lock,
    record_check,
    save_provider_store,
    validate_endpoint_url,
)
from app.intelligence.providers import OpenAICompatible, ProviderUnavailable, provider_settings

router = APIRouter(prefix="/api/v1/experience/providers", tags=["providers"])
MAX_PROBE_BYTES = 4 * 1024 * 1024
_PROBE_TOO_LARGE = "Provider response exceeded the 4 MiB size limit."


class _ProbeResponseError(Exception):
    """A fixed, safe error message for a rejected probe response."""


class _ProbeStream(httpx.SyncByteStream):
    def __init__(self, stream: httpx.SyncByteStream):
        self.stream = stream

    def __iter__(self) -> Iterator[bytes]:
        remaining = MAX_PROBE_BYTES
        for chunk in self.stream:
            remaining -= len(chunk)
            if remaining < 0:
                raise _ProbeResponseError(_PROBE_TOO_LARGE)
            yield chunk

    def close(self) -> None:
        self.stream.close()


def _limit_probe_response(response: httpx.Response) -> None:
    # Run before HTTPX buffers or decompresses any body, including OAuth refresh and errors.
    if response.headers.get("Content-Encoding", "identity").lower() != "identity":
        raise _ProbeResponseError("Provider response used unsupported compression.")
    if response.is_stream_consumed:
        if len(response.content) > MAX_PROBE_BYTES:
            raise _ProbeResponseError(_PROBE_TOO_LARGE)
    else:
        assert isinstance(response.stream, httpx.SyncByteStream)
        response.stream = _ProbeStream(response.stream)


class ProviderConnectBody(BaseModel):
    base_url: str | None = Field(default=None, max_length=512)
    api_key: str | None = Field(default=None, max_length=512)
    chat_model: str | None = Field(default=None, max_length=128)
    embedding_model: str | None = Field(default=None, max_length=128)
    allow_source_sharing: bool | None = None
    activate: bool = True


class SourceSharingBody(BaseModel):
    enabled: bool


@contextmanager
def _provider_write() -> Iterator[None]:
    """Serialize each read-modify-write across API workers, including consent changes."""
    try:
        with provider_store_lock():
            yield
    except Timeout as exc:
        raise fail(503, "provider_store_busy", "Provider settings are busy. Try again.") from exc
    except (OSError, KeyError, ProviderUnavailable) as exc:
        raise fail(503, "provider_store_unavailable", "Cannot access provider settings.") from exc


def _load_store() -> dict[str, Any]:
    try:
        return load_provider_store()
    except ProviderUnavailable as exc:
        raise fail(503, "provider_store_unavailable", str(exc)) from exc


def _save_store(store: dict[str, Any]) -> dict[str, Any]:
    try:
        save_provider_store(store)
    except (OSError, KeyError, ProviderUnavailable) as exc:
        raise fail(500, "provider_save_failed", "Could not save provider settings.") from exc
    return list_providers(provider_settings(), store)


def _connection(
    spec: ProviderSpec, body: ProviderConnectBody, existing: dict | None
) -> tuple[str | None, str | None]:
    saved = existing if isinstance(existing, dict) else {}
    previous = saved.get("base_url") or spec.default_base_url
    url = validate_endpoint_url(body.base_url if body.base_url is not None else previous, spec)
    if spec.protocol == "chatgpt_responses":
        return spec.default_base_url, None
    key = (body.api_key or "").strip()
    if key and (not key.isascii() or not key.isprintable()):
        raise ValueError("Enter a valid API key.")
    if not key and saved.get("api_key"):
        if url != validate_endpoint_url(previous):
            raise ValueError("Enter a new API key when changing the provider URL.")
        key = saved["api_key"]
    return url, key or None


@router.get("")
def get_providers() -> dict[str, Any]:
    return list_providers(provider_settings(), _load_store())


@router.post("/source-sharing")
@_provider_write()
def set_source_sharing(body: SourceSharingBody) -> dict[str, Any]:
    store = _load_store()
    store["allow_source_sharing"] = body.enabled
    if not body.enabled and "embeddings" in store:
        store["embeddings"]["allow_source_sharing"] = False
    return _save_store(store)


class ChatGPTLogin:
    """One browser authorization per local app, independent of HTTP request timeouts."""

    def __init__(self):
        self.lock = Lock()
        self.cancelled = Event()
        self.status = {"state": "idle"}

    def start(self):
        with self.lock:
            if self.status["state"] != "pending":
                self.cancelled.clear()
                self.status = {"state": "pending"}
                Thread(target=self._run, daemon=True).start()
            return self.status

    def _run(self):
        result = {
            "state": "failed",
            "message": "ChatGPT authorization could not be verified. Try again.",
        }
        try:
            with httpx.Client(timeout=15, trust_env=False) as client:
                chatgpt.sign_in(client, self.cancelled)
            forget_check("chat", "chatgpt")
            result = {"state": "complete"}
        except ProviderUnavailable as exc:
            result["message"] = str(exc)
        except Timeout:
            result["message"] = "Another ChatGPT session is busy. Try again shortly."
        except httpx.HTTPError:
            result["message"] = "Could not reach ChatGPT. Check your connection and try again."
        except Exception:
            # Never expose callback parameters, token responses or storage exceptions.
            pass
        finally:
            with self.lock:
                self.status = result


_login = ChatGPTLogin()


@router.post("/chatgpt/sign-in", status_code=202)
def start_chatgpt_login():
    return _login.start()


@router.get("/chatgpt/sign-in")
def chatgpt_login_status():
    with _login.lock:
        return _login.status


@router.delete("/chatgpt/sign-in")
def cancel_chatgpt_login():
    with _login.lock:
        if _login.status["state"] == "pending":
            _login.cancelled.set()
        return _login.status


Role = Literal["chat", "embedding"]


def _section(root: dict, spec: ProviderSpec, role: Role) -> dict:
    if role == "chat":
        return root
    if not spec.supports_embeddings:
        raise fail(422, "unsupported_role", "Choose a provider that supports embeddings.")
    root["embeddings"] = embedding_store(root)
    return root["embeddings"]


@router.post("/{provider_id}")
@_provider_write()
def connect_provider(
    provider_id: str, body: ProviderConnectBody, role: Role = "chat"
) -> dict[str, Any]:
    spec = get_provider_spec(provider_id)
    if spec is None:
        raise fail(404, "unknown_provider", f"Unknown provider '{provider_id}'.")

    root = _load_store()
    store = _section(root, spec, role)
    try:
        base_url, api_key = _connection(spec, body, store["profiles"].get(provider_id))
    except ValueError as exc:
        raise fail(422, "invalid_base_url", str(exc)) from exc

    if spec.protocol != "chatgpt_responses" and not base_url:
        raise fail(422, "missing_base_url", "Enter a valid base URL for this provider.")

    chat_model = (
        body.chat_model.strip()
        if body.chat_model is not None and body.chat_model.strip()
        else spec.default_chat_model or None
    )
    if role == "chat" and not chat_model:
        raise fail(422, "missing_model", "Enter a chat model ID.")

    embedding_model = (
        body.embedding_model.strip()
        if spec.supports_embeddings and body.embedding_model and body.embedding_model.strip()
        else None
    )

    if role == "embedding" and not embedding_model:
        raise fail(422, "missing_model", "Enter an embedding model ID.")
    if spec.auth_kind == "api_key" and not api_key:
        raise fail(422, "missing_api_key", f"Enter an API key for {spec.name}.")

    if spec.auth_kind == "oauth" and not chatgpt_signed_in():
        raise fail(409, "sign_in_required", "Sign in to ChatGPT before connecting.")
    previous = store["profiles"].get(provider_id) or {}
    was_active = store.get("active_provider") == provider_id
    if body.activate:
        store["active_provider"] = provider_id
    if was_active or body.activate:
        if body.allow_source_sharing is not None:
            store["allow_source_sharing"] = body.allow_source_sharing
        elif not was_active or previous.get("base_url") != base_url:
            store["allow_source_sharing"] = False

    store["profiles"][provider_id] = {
        "base_url": base_url,
        "api_key": api_key,
        "chat_model": chat_model if role == "chat" else None,
        "embedding_model": embedding_model,
    }

    return _save_store(root)


@router.post("/{provider_id}/activate")
@_provider_write()
def activate_provider(
    provider_id: str, body: SourceSharingBody | None = None, role: Role = "chat"
) -> dict[str, Any]:
    spec = get_provider_spec(provider_id)
    if spec is None:
        raise fail(404, "unknown_provider", f"Unknown provider '{provider_id}'.")
    root = _load_store()
    store = _section(root, spec, role)
    if spec.auth_kind == "oauth" and not chatgpt_signed_in():
        raise fail(409, "sign_in_required", "Sign in to ChatGPT before activating.")
    profile = store["profiles"].get(provider_id)
    if not isinstance(profile, dict):
        if spec.auth_kind == "oauth":
            store["profiles"][provider_id] = {
                "base_url": spec.default_base_url,
                "api_key": None,
                "chat_model": spec.default_chat_model,
                "embedding_model": None,
            }
        else:
            raise fail(409, "provider_not_configured", f"Configure {spec.name} before activating.")
    if body is not None:
        store["allow_source_sharing"] = body.enabled
    elif store.get("active_provider") != provider_id:
        store["allow_source_sharing"] = False
    store["active_provider"] = provider_id
    return _save_store(root)


@router.delete("/{provider_id}")
@_provider_write()
def disconnect_provider(provider_id: str, role: Role = "chat") -> dict[str, Any]:
    spec = get_provider_spec(provider_id)
    if spec is None:
        raise fail(404, "unknown_provider", f"Unknown provider '{provider_id}'.")
    root = _load_store()
    store = _section(root, spec, role)
    forget_check(role, provider_id)
    store["profiles"].pop(provider_id, None)
    if store.get("active_provider") == provider_id:
        store["active_provider"] = None
        store["allow_source_sharing"] = False
    return _save_store(root)


@router.post("/{provider_id}/test")
def test_provider(
    provider_id: str, body: ProviderConnectBody, role: Role = "chat"
) -> dict[str, Any]:
    """Run a minimal connectivity check without sending any repository source."""
    spec = get_provider_spec(provider_id)
    if spec is None:
        raise fail(404, "unknown_provider", f"Unknown provider '{provider_id}'.")

    root = _load_store()
    store = _section(root, spec, role)
    existing = store["profiles"].get(provider_id)
    try:
        base_url, api_key = _connection(spec, body, existing)
    except ValueError as exc:
        return {"ok": False, "message": str(exc)}

    field = "embedding_model" if role == "embedding" else "chat_model"
    default = spec.default_embedding_model if role == "embedding" else spec.default_chat_model
    model = (getattr(body, field) or (existing or {}).get(field) or default or "").strip()
    if not model:
        return {"ok": False, "message": "Enter a model ID to test."}
    if not base_url or (spec.auth_kind == "api_key" and not api_key):
        return {"ok": False, "message": "Check the provider URL and API key."}

    try:
        with httpx.Client(
            timeout=25,
            trust_env=False,
            headers={"Accept-Encoding": "identity"},
            event_hooks={"response": [_limit_probe_response]},
        ) as client:
            result = _probe(client, spec, base_url, api_key, model, role)
    except (_ProbeResponseError, ProviderUnavailable) as exc:
        result = {"ok": False, "message": str(exc)}
    except httpx.TimeoutException:
        result = {"ok": False, "message": "The model request timed out. Try again."}
    except httpx.HTTPError:
        result = {
            "ok": False,
            "message": "Could not reach the provider. Check the URL and network.",
        }
    except (
        KeyError,
        ValueError,
        TypeError,
        IndexError,
        AttributeError,
        RecursionError,
        OverflowError,
    ):
        result = {"ok": False, "message": "The provider returned an invalid model response."}
    record_check(role, provider_id, base_url, api_key, model, result["ok"])
    return result


def _probe(
    client: httpx.Client,
    spec: ProviderSpec,
    base_url: str,
    api_key: str | None,
    model: str,
    role: Role,
) -> dict[str, Any]:
    prompt = "Reply with just OK."
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    payload = {"model": model, "messages": [{"role": "user", "content": prompt}]}
    models = []
    if role == "embedding":
        path = "embeddings"
        payload = {
            "model": model,
            "input": ["Understood connection test"],
            "encoding_format": "float",
        }
    elif spec.protocol == "chatgpt_responses":
        if not chatgpt_signed_in():
            raise ProviderUnavailable("Sign in to ChatGPT before testing the connection.")
        token = chatgpt._access_token(client)
        catalog = chatgpt._models(client, token, use_cache=False)
        models = sorted(catalog)[:25]
        if model not in catalog:
            return {
                "ok": False,
                "message": "This model is unavailable for your ChatGPT account.",
                "models": models,
            }
        path = "responses"
        headers = {"Authorization": f"Bearer {token}"}
        payload = {
            "model": model,
            "instructions": prompt,
            "input": payload["messages"],
            "stream": True,
            "store": False,
        }
    elif spec.protocol == "anthropic_messages":
        path = "messages"
        headers = {"x-api-key": api_key, "anthropic-version": "2023-06-01"}
        payload["max_tokens"] = 32
    else:
        path = "chat/completions"
        payload["max_completion_tokens"] = 256

    response = client.post(f"{base_url}/{path}", headers=headers, json=payload)
    if not response.is_success:
        reason = {
            400: "Check the model and request format.",
            401: "Check your credentials.",
            403: "Check your account permissions.",
            404: "Check the endpoint and model ID.",
            429: "Check quota and rate limits.",
        }.get(response.status_code, "Try again later.")
        return {
            "ok": False,
            "message": f"{spec.name} returned HTTP {response.status_code}. {reason}",
        }
    if path == "embeddings":
        vector = OpenAICompatible.validate_embeddings(response.json(), 1)[0]
        return {
            "ok": True,
            "message": f"Embedding verified. Received a {len(vector)}-dimensional vector.",
        }
    if path == "responses":
        text = ""
        for event in chatgpt._events(response.iter_lines(), monotonic() + 5):
            kind = event.get("type")
            if kind == "response.output_text.delta":
                text += event["delta"]
            elif kind == "response.completed":
                break
            elif kind in {"response.failed", "response.incomplete", "error"}:
                raise ProviderUnavailable(
                    "ChatGPT could not complete the test. Check access and quota."
                )
        else:
            raise ValueError
    elif path == "messages":
        text = next(
            (part["text"] for part in response.json()["content"] if part.get("type") == "text"), ""
        )
    else:
        text = response.json()["choices"][0]["message"]["content"]
    if not isinstance(text, str) or not text.strip():
        raise ProviderUnavailable("The selected model returned no chat text.")
    return {
        "ok": True,
        "message": "Chat verified. The selected model returned a reply.",
        "models": models,
    }
