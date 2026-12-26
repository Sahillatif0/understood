"""API routes for connecting, testing, switching, and disconnecting AI providers."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from threading import Event, Lock, Thread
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
    get_provider_spec,
    list_providers,
    load_provider_store,
    provider_store_lock,
    save_provider_store,
    validate_endpoint_url,
)
from app.intelligence.providers import ProviderUnavailable, provider_settings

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

    chat_model = (
        body.chat_model.strip()
        if body.chat_model is not None and body.chat_model.strip()
        else (existing.get("chat_model") if isinstance(existing, dict) else None)
        or spec.default_chat_model
    )

    try:
        with httpx.Client(
            timeout=15,
            trust_env=False,
            headers={"Accept-Encoding": "identity"},
            event_hooks={"response": [_limit_probe_response]},
        ) as client:
            return _probe(client, spec, base_url, api_key, chat_model)
    except _ProbeResponseError as exc:
        return {"ok": False, "message": str(exc)}


def _probe(
    client: httpx.Client,
    spec: ProviderSpec,
    base_url: str | None,
    api_key: str | None,
    chat_model: str,
) -> dict[str, Any]:
    if spec.protocol == "chatgpt_responses":
        if not chatgpt_signed_in():
            return {
                "ok": False,
                "message": "Choose Sign in with ChatGPT before testing the connection.",
            }
        try:
            from app.intelligence.chatgpt import _access_token, _models

            token = _access_token(client)
            catalog = _models(client, token, use_cache=False)
            return {
                "ok": True,
                "message": f"Connected to ChatGPT ({len(catalog)} models available).",
                "models": sorted(catalog.keys())[:25],
            }
        except (
            ProviderUnavailable,
            httpx.HTTPError,
            OSError,
            KeyError,
            TypeError,
            ValueError,
            RecursionError,
        ):
            return {"ok": False, "message": "Could not verify the ChatGPT session or model list."}

    if not base_url:
        return {"ok": False, "message": "Enter a valid base URL."}
    if spec.auth_kind == "api_key" and not api_key:
        return {"ok": False, "message": f"Enter an API key for {spec.name}."}

    if spec.protocol == "anthropic_messages":
        try:
            resp = client.post(
                f"{base_url}/messages",
                headers={
                    "x-api-key": api_key or "",
                    "anthropic-version": "2023-06-01",
                    "Content-Type": "application/json",
                },
                json={
                    "model": chat_model,
                    "max_tokens": 8,
                    "messages": [{"role": "user", "content": "Reply OK."}],
                },
            )
            if resp.is_success:
                try:
                    content = resp.json()["content"]
                    if not isinstance(content, list) or not content:
                        raise ValueError
                except (KeyError, ValueError, TypeError, RecursionError):
                    return {"ok": False, "message": "Invalid Anthropic response."}
                return {"ok": True, "message": f"Connected to {spec.name}."}
            return {
                "ok": False,
                "message": (
                    f"{spec.name} returned HTTP {resp.status_code}. Check your API key and model."
                ),
            }
        except httpx.HTTPError:
            return {"ok": False, "message": f"Could not reach {spec.name} at {base_url}."}

    # OpenAI-compatible: probe /models first (cheap, no tokens consumed).
    headers = {"Accept": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    try:
        resp = client.get(f"{base_url}/models", headers=headers)
        if resp.is_success:
            try:
                data = resp.json()["data"]
                if not isinstance(data, list):
                    raise ValueError
                models = []
                for item in data:
                    name = item["id"]
                    if (
                        not isinstance(name, str)
                        or not name.strip()
                        or (api_key and api_key in name)
                    ):
                        raise ValueError
                    if len(models) < 25:
                        models.append(name)
            except (KeyError, ValueError, TypeError, RecursionError):
                return {"ok": False, "message": f"{spec.name} returned an invalid model list."}
            suffix = f" ({len(models)} models found)." if models else "."
            return {"ok": True, "message": f"Connected to {spec.name}{suffix}", "models": models}
        return {
            "ok": False,
            "message": f"{spec.name} returned HTTP {resp.status_code}. Check your URL and API key.",
        }
    except httpx.HTTPError:
        return {"ok": False, "message": f"Could not reach {spec.name} at {base_url}."}
