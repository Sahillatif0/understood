"""Private local storage and catalog for user-configured AI providers.

Follows the same local credential protection strategy as ``chatgpt.py``:
- Windows: DPAPI-encrypted JSON under ``%LOCALAPPDATA%/Understood/providers/``
- POSIX: ``0o700`` directory and ``0o600`` file under ``~/.config/Understood/providers/``

API keys are never returned to HTTP callers.
"""

from __future__ import annotations

import json
import os
import stat
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Any, Literal

from filelock import FileLock
from pydantic import HttpUrl, SecretStr, TypeAdapter, ValidationError

from app.intelligence.chatgpt import _dpapi
from app.intelligence.providers import ProviderSettings, ProviderUnavailable

ProtocolKind = Literal["openai_compatible", "anthropic_messages", "chatgpt_responses"]
AuthKind = Literal["api_key", "optional", "oauth", "none"]


@dataclass(frozen=True)
class ProviderSpec:
    id: str
    name: str
    description: str
    protocol: ProtocolKind
    auth_kind: AuthKind
    default_base_url: str
    default_chat_model: str
    suggested_models: tuple[str, ...]
    supports_embeddings: bool = False
    default_embedding_model: str | None = None
    local: bool = False
    key_url: str | None = None
    env_hint: str | None = None


PROVIDER_CATALOG: tuple[ProviderSpec, ...] = (
    ProviderSpec(
        id="openai",
        name="OpenAI",
        description="GPT models via the OpenAI API.",
        protocol="openai_compatible",
        auth_kind="api_key",
        default_base_url="https://api.openai.com/v1",
        default_chat_model="gpt-4.1-mini",
        suggested_models=("gpt-4.1-mini", "gpt-4.1", "o4-mini", "gpt-4o-mini"),
        supports_embeddings=True,
        default_embedding_model="text-embedding-3-small",
        key_url="https://platform.openai.com/api-keys",
    ),
    ProviderSpec(
        id="anthropic",
        name="Anthropic (Claude)",
        description="Claude models via the native Anthropic Messages API.",
        protocol="anthropic_messages",
        auth_kind="api_key",
        default_base_url="https://api.anthropic.com/v1",
        default_chat_model="claude-sonnet-4-20250514",
        suggested_models=(
            "claude-sonnet-4-20250514",
            "claude-3-7-sonnet-latest",
            "claude-3-5-haiku-latest",
        ),
        supports_embeddings=False,
        key_url="https://console.anthropic.com/settings/keys",
    ),
    ProviderSpec(
        id="gemini",
        name="Google Gemini",
        description="Gemini models via Google's OpenAI-compatible endpoint.",
        protocol="openai_compatible",
        auth_kind="api_key",
        default_base_url="https://generativelanguage.googleapis.com/v1beta/openai",
        default_chat_model="gemini-2.5-flash",
        suggested_models=("gemini-2.5-flash", "gemini-2.5-pro", "gemini-2.0-flash"),
        supports_embeddings=True,
        default_embedding_model="gemini-embedding-2",
        key_url="https://aistudio.google.com/apikey",
    ),
    ProviderSpec(
        id="groq",
        name="Groq",
        description="Hosted models available on Groq's free plan. Account limits apply.",
        protocol="openai_compatible",
        auth_kind="api_key",
        default_base_url="https://api.groq.com/openai/v1",
        default_chat_model="openai/gpt-oss-120b",
        suggested_models=(
            "openai/gpt-oss-120b",
            "openai/gpt-oss-20b",
            "qwen/qwen3.8-27b",
        ),
        supports_embeddings=False,
        key_url="https://console.groq.com/keys",
    ),
    ProviderSpec(
        id="openrouter",
        name="OpenRouter",
        description="Use openrouter/free to route chat to available free models.",
        protocol="openai_compatible",
        auth_kind="api_key",
        default_base_url="https://openrouter.ai/api/v1",
        default_chat_model="openrouter/free",
        suggested_models=(
            "openrouter/free",
            "anthropic/claude-sonnet-4",
            "openai/gpt-4.1-mini",
            "google/gemini-2.5-flash",
            "deepseek/deepseek-chat",
        ),
        supports_embeddings=False,
        key_url="https://openrouter.ai/keys",
    ),
    ProviderSpec(
        id="deepseek",
        name="DeepSeek",
        description="DeepSeek chat and reasoning models.",
        protocol="openai_compatible",
        auth_kind="api_key",
        default_base_url="https://api.deepseek.com/v1",
        default_chat_model="deepseek-chat",
        suggested_models=("deepseek-chat", "deepseek-reasoner"),
        supports_embeddings=False,
        key_url="https://platform.deepseek.com/api_keys",
    ),
    ProviderSpec(
        id="mistral",
        name="Mistral",
        description="Mistral and Codestral models via Mistral AI API.",
        protocol="openai_compatible",
        auth_kind="api_key",
        default_base_url="https://api.mistral.ai/v1",
        default_chat_model="mistral-small-latest",
        suggested_models=("mistral-small-latest", "mistral-large-latest", "codestral-latest"),
        supports_embeddings=True,
        default_embedding_model="mistral-embed",
        key_url="https://console.mistral.ai/api-keys/",
    ),
    ProviderSpec(
        id="ollama",
        name="Ollama (Local)",
        description="Run local models privately with Ollama. No API key required.",
        protocol="openai_compatible",
        auth_kind="none",
        default_base_url="http://127.0.0.1:11434/v1",
        default_chat_model="llama3.2",
        suggested_models=("llama3.2", "qwen2.5-coder", "deepseek-r1"),
        supports_embeddings=True,
        default_embedding_model="nomic-embed-text",
        local=True,
    ),
    ProviderSpec(
        id="lmstudio",
        name="LM Studio (Local)",
        description="Connect to a local LM Studio server. No API key required.",
        protocol="openai_compatible",
        auth_kind="none",
        default_base_url="http://127.0.0.1:1234/v1",
        default_chat_model="local-model",
        suggested_models=("local-model",),
        supports_embeddings=True,
        local=True,
    ),
    ProviderSpec(
        id="custom",
        name="Custom OpenAI-Compatible",
        description="Any OpenAI-compatible endpoint (vLLM, LiteLLM, Azure proxy, self-hosted).",
        protocol="openai_compatible",
        auth_kind="optional",
        default_base_url="",
        default_chat_model="",
        suggested_models=(),
        supports_embeddings=True,
    ),
    ProviderSpec(
        id="chatgpt",
        name="ChatGPT (Sign in)",
        description="Connect your ChatGPT plan using your default browser.",
        protocol="chatgpt_responses",
        auth_kind="oauth",
        default_base_url="https://api.openai.com/v1",
        default_chat_model="gpt-6.2-sol",
        suggested_models=("gpt-6.2-sol", "gpt-6.1-terra"),
        supports_embeddings=False,
    ),
)

PROVIDER_BY_ID: dict[str, ProviderSpec] = {spec.id: spec for spec in PROVIDER_CATALOG}
_URL_ADAPTER = TypeAdapter(HttpUrl)


def get_provider_spec(provider_id: str) -> ProviderSpec | None:
    return PROVIDER_BY_ID.get(provider_id)


def validate_endpoint_url(raw: str | None, spec: ProviderSpec | None = None) -> str | None:
    if raw is None or not raw.strip():
        return None
    try:
        parsed = _URL_ADAPTER.validate_python(raw.strip())
        validated = ProviderSettings.safe_model_url(parsed)
    except (ValidationError, ValueError) as exc:
        raise ValueError(
            "Invalid base URL. Remote endpoints must use HTTPS; HTTP is allowed only for localhost."
        ) from exc
    if spec and spec.local and parsed.host not in {"localhost", "127.0.0.1", "[::1]"}:
        raise ValueError("Local providers require a loopback URL. Use Custom for a remote server.")
    return str(validated).rstrip("/") if validated is not None else None


def _storage_dir() -> Path:
    root = Path(os.environ["LOCALAPPDATA"]) if os.name == "nt" else Path.home() / ".config"
    directory = root / "Understood" / "providers"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    if directory.is_symlink() or (
        os.name != "nt"
        and (directory.stat().st_uid != os.getuid() or directory.stat().st_mode & 0o077)
    ):
        raise ProviderUnavailable("Provider storage must be private to the local user.")
    return directory


def _store_path() -> Path:
    return _storage_dir() / "config.json"


def provider_store_lock() -> FileLock:
    """Lock a stable sibling because saving atomically replaces the config file."""
    return FileLock(str(_store_path()) + ".lock", timeout=5)


def _empty_store() -> dict[str, Any]:
    return {"active_provider": None, "allow_source_sharing": None, "profiles": {}}


def embedding_store(store: dict) -> dict:
    """Keep legacy combined profiles working until a separate embedding choice is saved."""
    if "embeddings" in store:
        return store["embeddings"]
    active = store.get("active_provider")
    profile = store.get("profiles", {}).get(active)
    if profile and profile.get("embedding_model") and get_provider_spec(active).supports_embeddings:
        return {
            "profiles": {active: dict(profile)},
            "active_provider": active,
            "allow_source_sharing": store.get("allow_source_sharing"),
        }
    return _empty_store()


def _validate_store(data: dict[str, Any], *, embeddings: bool = False) -> None:
    """Reject partial stores as a unit so editing one profile cannot discard others."""
    if not isinstance(data, dict) or not _empty_store().keys() <= data.keys():
        raise ValueError
    if "embeddings" in data:
        if embeddings:
            raise ValueError
        _validate_store(data["embeddings"], embeddings=True)
    active, sharing, profiles = (
        data["active_provider"],
        data["allow_source_sharing"],
        data["profiles"],
    )
    if sharing is not None and not isinstance(sharing, bool):
        raise ValueError
    if not isinstance(profiles, dict) or (
        active is not None and (not isinstance(active, str) or active not in profiles)
    ):
        raise ValueError
    for provider_id, profile in profiles.items():
        spec = get_provider_spec(provider_id)
        if not spec or not isinstance(profile, dict):
            raise ValueError
        url, model = profile.get("base_url"), profile.get("chat_model")
        key, embedding = profile.get("api_key"), profile.get("embedding_model")
        if not isinstance(url, str) or not validate_endpoint_url(url, spec):
            raise ValueError
        if embeddings:
            if not spec.supports_embeddings:
                raise ValueError
            model = embedding
        if not isinstance(model, str) or not model.strip() or len(model) > 128:
            raise ValueError
        if embedding is not None and (not isinstance(embedding, str) or len(embedding) > 128):
            raise ValueError
        if key is not None and (
            not isinstance(key, str)
            or not key.strip()
            or not key.isascii()
            or not key.isprintable()
        ):
            raise ValueError
        if spec.auth_kind == "api_key" and not key:
            raise ValueError


def load_provider_store() -> dict[str, Any]:
    try:
        path = _store_path()
        try:
            info = path.lstat()
        except FileNotFoundError:
            return _empty_store()
        if not stat.S_ISREG(info.st_mode) or (
            os.name != "nt" and (info.st_uid != os.getuid() or info.st_mode & 0o077)
        ):
            raise ValueError
        data = json.loads(_dpapi(path.read_bytes(), decrypt=True))
        _validate_store(data)
        return data
    except (OSError, KeyError, ValueError, RecursionError, ProviderUnavailable) as exc:
        raise ProviderUnavailable(
            "Cannot read saved providers. Check the local file and its permissions. Sharing is off."
        ) from exc


def save_provider_store(data: dict[str, Any]) -> None:
    path = _store_path()
    payload = json.dumps(data, ensure_ascii=False).encode("utf-8")
    encrypted = _dpapi(payload, decrypt=False)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=".config.", suffix=".tmp")
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(encrypted)
            handle.flush()
            os.fsync(handle.fileno())
        if os.name != "nt":
            os.chmod(tmp_path, 0o600)
        os.replace(tmp_path, path)
    finally:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)


def chatgpt_signed_in() -> bool:
    """Check local credentials without refreshing tokens or contacting ChatGPT."""
    from app.intelligence.chatgpt import _read, _storage, session_ready

    try:
        return session_ready(_read(_storage() / "session"))
    except (OSError, KeyError, ProviderUnavailable, TypeError, ValueError, RecursionError):
        return False


def sharing_locked(base: ProviderSettings, provider_id: str | None) -> bool:
    """Explicit environment denials take precedence over saved preferences."""
    return ("allow_source_sharing" in base.model_fields_set and not base.allow_source_sharing) or (
        provider_id == "chatgpt"
        and "allow_chatgpt_source_sharing" in base.model_fields_set
        and not base.allow_chatgpt_source_sharing
    )


def effective_provider_settings(
    base: ProviderSettings, store: dict[str, Any] | None = None
) -> ProviderSettings:
    """Resolve one destination. Never combine a profile with environment credentials."""
    if store is None:
        try:
            store = load_provider_store()
        except ProviderUnavailable:
            return ProviderSettings.model_construct()
    active_id = store.get("active_provider")
    override = store.get("allow_source_sharing")
    if not active_id and override is None:
        return base
    allow = not sharing_locked(base, active_id) and (
        override is True if active_id else base.allow_source_sharing and override is not False
    )
    if not active_id:
        return base.model_copy(update={"allow_source_sharing": allow})

    spec = get_provider_spec(active_id)
    profile = store["profiles"].get(active_id)
    if spec is None or not isinstance(profile, dict):
        return ProviderSettings.model_construct()
    try:
        url = validate_endpoint_url(profile.get("base_url") or spec.default_base_url, spec)
        endpoint = _URL_ADAPTER.validate_python(url) if url else None
        key = profile.get("api_key")
        api_key = SecretStr(key) if isinstance(key, str) and key else None
        model = profile.get("chat_model") or spec.default_chat_model
        embedding = profile.get("embedding_model") if spec.supports_embeddings else None
        if not endpoint or not isinstance(model, str) or not model:
            return ProviderSettings.model_construct()
        if spec.auth_kind == "api_key" and not api_key:
            return ProviderSettings.model_construct()
    except (ValueError, TypeError, AttributeError):
        return ProviderSettings.model_construct()

    if spec.protocol == "chatgpt_responses":
        return ProviderSettings.model_construct(
            v3_generation_provider="chatgpt",
            chatgpt_model=model,
            allow_source_sharing=allow,
            allow_chatgpt_source_sharing=allow,
        )
    return ProviderSettings.model_construct(
        v3_generation_provider=(
            "anthropic" if spec.protocol == "anthropic_messages" else "chat_completions"
        ),
        chat_base_url=endpoint,
        chat_api_key=api_key,
        chat_model=model,
        allow_source_sharing=allow,
        model_base_url=endpoint if embedding else None,
        model_api_key=api_key if embedding else None,
        embedding_model=embedding or None,
    )


# Keep only the last explicit check per provider and role for this API session.
_checks: dict[tuple[str, str], tuple[bytes, bool, str]] = {}


def _identity(url, key, model):
    return sha256(json.dumps([url, key, model]).encode()).digest()


def record_check(role, provider_id, url, key, model, ok):
    _checks[role, provider_id] = (_identity(url, key, model), ok, datetime.now(UTC).isoformat())


def forget_check(role, provider_id):
    _checks.pop((role, provider_id), None)


def last_check(role, provider_id, profile):
    check = _checks.get((role, provider_id))
    if not profile or not check:
        return None
    model = profile.get("embedding_model" if role == "embedding" else "chat_model")
    if check[0] != _identity(profile.get("base_url"), profile.get("api_key"), model):
        return None
    return {"ok": check[1], "at": check[2]}


def _profile_summary(
    spec: ProviderSpec, profile: dict[str, Any] | None, active_id: str | None, role="chat"
):
    has_key = bool(isinstance(profile, dict) and profile.get("api_key"))
    saved = isinstance(profile, dict)
    oauth_ready = chatgpt_signed_in() if spec.auth_kind == "oauth" else False
    configured = saved and (
        spec.auth_kind in {"none", "optional"}
        or (spec.auth_kind == "api_key" and has_key)
        or (spec.auth_kind == "oauth" and oauth_ready)
    )
    return {
        "id": spec.id,
        "name": spec.name,
        "description": spec.description,
        "protocol": spec.protocol,
        "auth_kind": spec.auth_kind,
        "default_base_url": spec.default_base_url,
        "default_chat_model": spec.default_chat_model,
        "suggested_models": list(spec.suggested_models),
        "supports_embeddings": spec.supports_embeddings,
        "default_embedding_model": spec.default_embedding_model,
        "local": spec.local,
        "key_url": spec.key_url,
        "env_hint": spec.env_hint,
        "saved": saved,
        "configured": configured,
        "active": active_id == spec.id,
        "has_api_key": has_key,
        "oauth_ready": oauth_ready,
        "last_check": last_check(role, spec.id, profile) if configured else None,
        "base_url": (profile.get("base_url") if saved else None) or spec.default_base_url,
        "chat_model": (profile.get("chat_model") if saved else None) or spec.default_chat_model,
        "embedding_model": (profile.get("embedding_model") or "") if saved else "",
    }


def embedding_settings(base: ProviderSettings, store: dict | None = None) -> ProviderSettings:
    if store is None:
        try:
            store = load_provider_store()
        except ProviderUnavailable:
            return ProviderSettings.model_construct()
    if "embeddings" not in store:
        return effective_provider_settings(base, store)
    section = store["embeddings"]
    active = section.get("active_provider")
    if not active:
        return ProviderSettings.model_construct()
    profile = section["profiles"][active]
    return ProviderSettings.model_construct(
        allow_source_sharing=section.get("allow_source_sharing") is True
        and not sharing_locked(base, None),
        model_base_url=_URL_ADAPTER.validate_python(profile["base_url"]),
        model_api_key=SecretStr(profile["api_key"]) if profile.get("api_key") else None,
        embedding_model=profile["embedding_model"],
    )


def provider_status(base: ProviderSettings, store: dict[str, Any]) -> dict[str, Any]:
    active_id = store.get("active_provider")
    effective = effective_provider_settings(base, store)
    embedding = embedding_settings(base, store)
    embedding_id = embedding_store(store)["active_provider"]
    embedding_spec = get_provider_spec(embedding_id) if embedding_id else None
    active_spec = get_provider_spec(active_id) if active_id else None
    source = (
        "saved"
        if active_spec is not None
        else (
            "env"
            if (
                base.v3_generation_provider == "chatgpt"
                or (base.chat_model and (base.chat_base_url or base.model_base_url))
            )
            else "none"
        )
    )
    return {
        "active_provider": active_id,
        "active_provider_name": active_spec.name if active_spec else None,
        "chat_check": last_check("chat", active_id, store.get("profiles", {}).get(active_id))
        if active_id != "chatgpt" or chatgpt_signed_in()
        else None,
        "embedding_check": last_check(
            "embedding", embedding_id, embedding_store(store)["profiles"].get(embedding_id)
        ),
        "source": source,
        "source_sharing": effective.allow_source_sharing,
        "chat_model": effective.chatgpt_model
        if effective.v3_generation_provider == "chatgpt"
        else effective.chat_model,
        "embedding_model": embedding.embedding_model,
        "embedding_provider": embedding_id,
        "embedding_provider_name": embedding_spec.name if embedding_spec else None,
        "embedding_sharing": bool(embedding.embedding_model and embedding.allow_source_sharing),
    }


def list_providers(base: ProviderSettings, store: dict[str, Any] | None = None) -> dict[str, Any]:
    if store is None:
        store = load_provider_store()
    active_id = store.get("active_provider")
    profiles = store["profiles"]
    section = embedding_store(store)
    return {
        "embedding_providers": [
            _profile_summary(
                spec, section["profiles"].get(spec.id), section["active_provider"], "embedding"
            )
            for spec in PROVIDER_CATALOG
            if spec.supports_embeddings
        ],
        **provider_status(base, store),
        "sharing_locked": sharing_locked(base, None),
        "chatgpt_sharing_locked": sharing_locked(base, "chatgpt"),
        "providers": [
            _profile_summary(spec, profiles.get(spec.id), active_id) for spec in PROVIDER_CATALOG
        ],
    }
