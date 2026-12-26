"""Unit tests for multi-provider catalog, secure store, Anthropic adapter, and routes."""

from __future__ import annotations

import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.intelligence import provider_store
from app.intelligence.providers import (
    AnthropicMessages,
    ProviderSettings,
    ProviderUnavailable,
    v3_provider_identity,
)
from app.main import app


@pytest.fixture
def isolated_store(monkeypatch, tmp_path):
    from app.experience import provider_routes

    monkeypatch.setattr(provider_routes, "provider_settings", ProviderSettings.model_construct)
    monkeypatch.setattr(provider_store, "_dpapi", lambda data, *, decrypt: data)
    monkeypatch.setattr(provider_store, "chatgpt_signed_in", lambda: False)
    return tmp_path


def test_catalog_contains_major_providers_and_validates_urls():
    ids = {spec.id for spec in provider_store.PROVIDER_CATALOG}
    assert {
        "openai",
        "anthropic",
        "gemini",
        "groq",
        "openrouter",
        "deepseek",
        "mistral",
        "ollama",
        "lmstudio",
        "custom",
        "chatgpt",
    }.issubset(ids)

    assert provider_store.validate_endpoint_url("https://api.openai.com/v1/") == (
        "https://api.openai.com/v1"
    )
    assert provider_store.validate_endpoint_url("http://127.0.0.1:11434/v1") == (
        "http://127.0.0.1:11434/v1"
    )
    with pytest.raises(ValueError):
        provider_store.validate_endpoint_url("http://example.com/v1")
    with pytest.raises(ValueError):
        provider_store.validate_endpoint_url("https://user:pass@example.com/v1")


def test_provider_connect_switch_preserve_key_and_disconnect(isolated_store):
    client = TestClient(app, base_url="http://127.0.0.1")

    # Connect OpenAI
    resp = client.post(
        "/api/v1/experience/providers/openai",
        json={
            "api_key": "sk-test-openai-secret",
            "chat_model": "gpt-4.1-mini",
            "allow_source_sharing": True,
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["active_provider"] == "openai"
    assert body["source"] == "saved"
    assert body["source_sharing"] is True
    assert "sk-test-openai-secret" not in json.dumps(body)
    openai_entry = next(p for p in body["providers"] if p["id"] == "openai")
    assert openai_entry["configured"] is True
    assert openai_entry["has_api_key"] is True
    assert openai_entry["active"] is True

    # Edit model without re-entering API key preserves existing key
    resp2 = client.post(
        "/api/v1/experience/providers/openai",
        json={"chat_model": "gpt-4.1", "activate": True},
    )
    assert resp2.status_code == 200
    store = provider_store.load_provider_store()
    assert store["profiles"]["openai"]["api_key"] == "sk-test-openai-secret"
    assert store["profiles"]["openai"]["chat_model"] == "gpt-4.1"

    # Connect Anthropic (switches active)
    resp3 = client.post(
        "/api/v1/experience/providers/anthropic",
        json={"api_key": "sk-ant-test", "chat_model": "claude-sonnet-4-20250514"},
    )
    assert resp3.status_code == 200
    assert resp3.json()["active_provider"] == "anthropic"
    assert "sk-ant-test" not in json.dumps(resp3.json())

    # Effective settings reflect Anthropic
    effective = provider_store.effective_provider_settings(ProviderSettings(_env_file=None))
    assert effective.v3_generation_provider == "anthropic"
    assert v3_provider_identity(effective)[0] == "anthropic_messages"

    # Switch back to OpenAI
    resp4 = client.post("/api/v1/experience/providers/openai/activate")
    assert resp4.status_code == 200
    assert resp4.json()["active_provider"] == "openai"

    # Local Ollama requires no API key
    resp5 = client.post(
        "/api/v1/experience/providers/ollama",
        json={"chat_model": "llama3.2", "activate": True},
    )
    assert resp5.status_code == 200
    ollama_entry = next(p for p in resp5.json()["providers"] if p["id"] == "ollama")
    assert ollama_entry["configured"] is True
    assert ollama_entry["has_api_key"] is False

    # Disconnect Ollama
    resp6 = client.delete("/api/v1/experience/providers/ollama")
    assert resp6.status_code == 200
    assert resp6.json()["active_provider"] is None


def test_anthropic_adapter_structured_and_schema(monkeypatch):
    def fake_transport(request):
        assert request.url.path == "/v1/messages"
        assert request.headers["x-api-key"] == "sk-ant-test"
        assert request.headers["anthropic-version"] == "2023-06-01"
        payload = {
            "content": [{"type": "text", "text": '```json\n{"ok": true}\n```'}],
            "stop_reason": "end_turn",
            "usage": {"input_tokens": 12, "output_tokens": 5},
        }
        return httpx.Response(200, json=payload)

    real_client = httpx.Client
    monkeypatch.setattr(
        httpx,
        "Client",
        lambda **kwargs: real_client(transport=httpx.MockTransport(fake_transport), **kwargs),
    )
    settings = ProviderSettings(
        _env_file=None,
        allow_source_sharing=True,
        v3_generation_provider="anthropic",
        chat_base_url="https://api.anthropic.com/v1",
        chat_api_key="sk-ant-test",
        chat_model="claude-sonnet-4-20250514",
    )
    adapter = AnthropicMessages(settings)
    assert adapter.generate_structured("sys", {"a": 1}) == {"ok": True}
    assert adapter.last_usage == {"prompt_tokens": 12, "completion_tokens": 5, "total_tokens": 17}
    assert adapter.last_finish_reason == "stop"
    assert adapter.generate_json_schema("sys", {"a": 1}, {"type": "object"}) == {"ok": True}


def test_anthropic_adapter_handles_truncation(monkeypatch):
    real_client = httpx.Client
    monkeypatch.setattr(
        httpx,
        "Client",
        lambda **kwargs: real_client(
            transport=httpx.MockTransport(
                lambda _: httpx.Response(
                    200,
                    json={
                        "content": [{"type": "text", "text": '{"partial":'}],
                        "stop_reason": "max_tokens",
                    },
                )
            ),
            **kwargs,
        ),
    )
    settings = ProviderSettings(
        _env_file=None,
        allow_source_sharing=True,
        v3_generation_provider="anthropic",
        chat_base_url="https://api.anthropic.com/v1",
        chat_api_key="sk-ant-test",
        chat_model="claude-sonnet-4-20250514",
    )
    with pytest.raises(ProviderUnavailable, match="truncated"):
        AnthropicMessages(settings).generate_structured("sys", {})


def test_provider_test_endpoint_openai_compatible(isolated_store, monkeypatch):
    real_client = httpx.Client
    monkeypatch.setattr(
        httpx,
        "Client",
        lambda **kwargs: real_client(
            transport=httpx.MockTransport(
                lambda req: httpx.Response(200, json={"choices": [{"message": {"content": "OK"}}]})
            ),
            **kwargs,
        ),
    )
    client = TestClient(app, base_url="http://127.0.0.1")
    resp = client.post(
        "/api/v1/experience/providers/openai/test",
        json={"api_key": "sk-test", "chat_model": "gpt-4.1-mini"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is True
    assert "verified" in body["message"]


@pytest.mark.parametrize("url", ["https://other.example/v1", "https://proxy.example/v2"])
def test_key_stays_at_saved_endpoint(isolated_store, monkeypatch, url):
    client = TestClient(app, base_url="http://127.0.0.1")
    route = "/api/v1/experience/providers/openai"
    saved = {"base_url": "https://proxy.example/v1/", "api_key": "old-secret"}
    assert client.post(route, json=saved).is_success
    seen = []

    def probe(request):
        seen.append((str(request.url), request.headers.get("Authorization")))
        return httpx.Response(200, json={"choices": [{"message": {"content": "OK"}}]})

    real = httpx.Client
    monkeypatch.setattr(
        httpx, "Client", lambda **kw: real(transport=httpx.MockTransport(probe), **kw)
    )
    assert not client.post(route + "/test", json={"base_url": url}).json()["ok"]
    assert client.post(route, json={"base_url": url}).status_code == 422
    assert not seen
    assert client.post(route, json={"chat_model": "another"}).is_success
    assert client.post(route + "/test", json={"base_url": "https://PROXY.example:443/v1"}).json()[
        "ok"
    ]
    assert seen == [("https://proxy.example/v1/chat/completions", "Bearer old-secret")]
    assert client.post(route, json={"base_url": url, "api_key": "new-secret"}).is_success
    assert client.post(route + "/test", json={}).json()["ok"]
    assert seen[-1] == (url + "/chat/completions", "Bearer new-secret")


def test_session_status_checks_cli_format_without_network(tmp_path, monkeypatch):
    from app.intelligence import chatgpt

    monkeypatch.setattr(chatgpt, "_dpapi", lambda data, *, decrypt: data)
    assert not provider_store.chatgpt_signed_in()
    chatgpt._write(tmp_path / "session", {"refresh_token": "test", "scopes": []})
    assert not provider_store.chatgpt_signed_in()
    chatgpt._write(
        tmp_path / "session",
        {
            "refresh_token": "test",
            "scopes": list(chatgpt.REQUIRED),
            "client_id": "test-client",
            "expires_at": 0,
        },
    )
    assert provider_store.chatgpt_signed_in()


def test_switching_profiles_does_not_transfer_consent_or_embedding_keys(
    isolated_store, monkeypatch
):
    client = TestClient(app, base_url="http://127.0.0.1")
    route = "/api/v1/experience/providers/"
    base = ProviderSettings.model_construct(
        allow_source_sharing=True,
        model_base_url="https://old.example",
        model_api_key="old",
        embedding_model="old",
        embedding_dimensions=256,
        chat_model="old",
        chat_base_url="https://old.example",
    )
    assert client.post(
        route + "openai",
        json={"api_key": "test", "embedding_model": "embed", "allow_source_sharing": True},
    ).is_success
    effective = provider_store.effective_provider_settings(base)
    assert effective.embedding_model == "embed"
    assert effective.model_api_key.get_secret_value() == "test"
    assert str(effective.model_base_url) == "https://api.openai.com/v1"
    assert effective.embedding_dimensions is None

    assert client.post(route + "chatgpt", json={}).status_code == 409
    monkeypatch.setattr("app.experience.provider_routes.chatgpt_signed_in", lambda: True)
    for provider, data in [
        ("ollama", {}),
        ("anthropic", {"api_key": "claude"}),
        ("custom", {"base_url": "http://localhost:9000/v1", "chat_model": "test"}),
        ("chatgpt", {}),
    ]:
        result = client.post(route + provider, json=data)
        assert result.is_success and not result.json()["source_sharing"]
        result = client.post(route + provider + "/activate", json={"enabled": True})
        assert result.json()["source_sharing"]
        effective = provider_store.effective_provider_settings(base)
        assert effective.model_base_url is effective.model_api_key is None
        assert effective.embedding_model is effective.embedding_dimensions is None
        assert effective.allow_chatgpt_source_sharing == (provider == "chatgpt")
        offline = ProviderSettings.model_construct(allow_source_sharing=False)
        assert not provider_store.effective_provider_settings(offline).allow_source_sharing
    denied = ProviderSettings.model_construct(allow_chatgpt_source_sharing=False)
    assert not provider_store.effective_provider_settings(denied).allow_chatgpt_source_sharing
    assert client.delete(route + "chatgpt").is_success
    assert not provider_store.effective_provider_settings(base).allow_source_sharing


def test_local_label_cannot_target_a_hosted_server(isolated_store):
    client = TestClient(app, base_url="http://127.0.0.1")
    resp = client.post(
        "/api/v1/experience/providers/ollama", json={"base_url": "https://remote.example"}
    )
    assert resp.status_code == 422


def test_split_roles_use_distinct_endpoints_and_permissions(isolated_store, monkeypatch):
    from app.intelligence import providers

    client = TestClient(app, base_url="http://127.0.0.1")
    root = "/api/v1/experience/providers"
    monkeypatch.setattr(providers, "provider_settings", ProviderSettings.model_construct)
    assert client.post(
        root + "/groq", json={"api_key": "chat-only", "allow_source_sharing": True}
    ).is_success
    url = root + "/gemini?role=embedding"
    result = client.post(
        url,
        json={
            "api_key": "vector-only",
            "embedding_model": "gemini-embedding-2",
            "allow_source_sharing": True,
        },
    )
    assert result.is_success
    assert "vector-only" not in result.text and "chat-only" not in result.text
    data = result.json()
    assert data["active_provider"] == "groq" and data["embedding_provider"] == "gemini"
    assert data["embedding_sharing"] and data["source_sharing"]
    generator = providers.configured_generator().settings
    embedder = providers.configured_embedder().settings
    assert generator.model_base_url.host == "api.groq.com"
    assert generator.model_api_key.get_secret_value() == "chat-only"
    assert embedder.model_base_url.host == "generativelanguage.googleapis.com"
    assert embedder.model_api_key.get_secret_value() == "vector-only"
    assert not client.post(root + "/gemini", json={}).is_success
    assert not client.post(root + "/groq?role=embedding", json={"embedding_model": "x"}).is_success
    assert client.post(root + "/groq/activate", json={"enabled": False}).is_success
    assert providers.configured_generator() is None
    assert providers.configured_embedder() is not None
    assert client.post(root + "/source-sharing", json={"enabled": False}).is_success
    assert providers.configured_embedder() is None
    assert client.delete(url).json()["active_provider"] == "groq"


def test_verified_status_follows_role_model_key_and_failed_retest(isolated_store, monkeypatch):
    client = TestClient(app, base_url="http://127.0.0.1")
    root = "/api/v1/experience/providers"
    url = root + "/gemini"
    responses = [
        (200, {"data": [{"embedding": [0.1, 0.9]}]}),
        (200, {"data": [{"id": "chat"}]}),
        (401, {"error": "private-key"}),
        (200, {"choices": [{"message": {"content": "OK"}}]}),
    ]

    def transport(_, request):
        assert request.method == "POST"
        data = json.loads(request.content)
        if request.url.path.endswith("/embeddings"):
            assert data["model"] == "vector" and data["input"] == ["Understood connection test"]
        else:
            assert request.url.path.endswith("/chat/completions") and data["model"] == "chat"
        code, body = responses.pop(0)
        return httpx.Response(code, json=body)

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", transport)
    vector = {"embedding_model": "vector", "api_key": "private-key"}
    assert client.post(url + "/test?role=embedding", json=vector).json()["ok"]
    saved = client.post(url + "?role=embedding", json=vector).json()
    assert saved["embedding_check"]["ok"]
    assert saved["chat_check"] is None
    chat = {"chat_model": "chat", "api_key": "other-key"}
    assert not client.post(url + "/test", json=chat).json()["ok"]
    assert not client.post(url, json=chat).json()["chat_check"]["ok"]
    result = client.post(url + "/test?role=embedding", json={})
    assert "401" in result.text and "private-key" not in result.text
    assert not client.get(root).json()["embedding_check"]["ok"]
    assert client.post(url + "/test", json={}).json()["ok"]
    checks = client.get(root).json()
    assert checks["chat_check"]["ok"]
    settings = client.get("/api/v1/experience/settings")
    assert settings.status_code == 200
    for field in ("chat_check", "embedding_check"):
        assert settings.json()[field] == checks[field]
    assert client.post(url, json={**chat, "chat_model": "changed"}).json()["chat_check"] is None
    assert client.post(url, json={**chat, "api_key": "new-key"}).json()["chat_check"] is None
