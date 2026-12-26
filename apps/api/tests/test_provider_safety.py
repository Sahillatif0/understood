"""Offline regression tests for provider destination, consent and credential handling."""

import gzip
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from time import time

import httpx
import pytest
from fastapi.testclient import TestClient
from filelock import FileLock

from app.experience import provider_routes
from app.intelligence import chatgpt, provider_store
from app.intelligence.providers import AnthropicMessages, ProviderSettings, ProviderUnavailable
from app.main import app

ROOT = "/api/v1/experience/providers"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(provider_routes, "provider_settings", ProviderSettings.model_construct)
    monkeypatch.setattr(provider_store, "_dpapi", lambda data, *, decrypt: data)
    monkeypatch.setattr(chatgpt, "_dpapi", lambda data, *, decrypt: data)
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", lambda *_: pytest.fail("live I/O"))
    return TestClient(app, base_url="http://127.0.0.1")


@pytest.mark.parametrize(
    "data",
    [
        b"{broken",
        b"{}",
        b'{"active_provider":null,"profiles":[],"allow_source_sharing":true}',
        b'{"active_provider":"openai","profiles":{},"allow_source_sharing":true}',
        b'{"active_provider":null,"profiles":{"openai":42},"allow_source_sharing":true}',
        b'{"active_provider":"ollama","profiles":{"ollama":{"base_url":"https://remote.example",'
        b'"chat_model":"test","api_key":null,"embedding_model":null}},"allow_source_sharing":true}',
    ],
)
def test_unreadable_profiles_disable_sharing_and_block_writes(client, data):
    path = provider_store._store_path()
    path.write_bytes(data)
    path.chmod(0o600)
    base = ProviderSettings.model_construct(allow_source_sharing=True)
    assert not provider_store.effective_provider_settings(base).allow_source_sharing
    assert client.get(ROOT).status_code == 503
    assert not client.get("/api/v1/experience/settings").json()["source_sharing"]
    assert client.post(ROOT + "/ollama/test", json={}).status_code == 503
    assert client.post(ROOT + "/ollama/activate", json={"enabled": True}).status_code == 503
    assert client.post(ROOT + "/ollama", json={}).status_code == 503
    assert client.post(ROOT + "/source-sharing", json={"enabled": True}).status_code == 503
    assert client.delete(ROOT + "/ollama").status_code == 503
    assert path.read_bytes() == data


def test_custom_key_is_optional_but_bound_to_a_saved_url(client):
    url = ROOT + "/custom"
    profile = {"base_url": "https://one.example/v1", "chat_model": "custom"}
    saved = client.post(url, json=profile).json()
    custom = next(p for p in saved["providers"] if p["id"] == "custom")
    assert custom["auth_kind"] == "optional" and custom["configured"]
    assert not custom["has_api_key"] and custom["embedding_model"] == ""
    assert client.post(url, json={**profile, "api_key": "test-key"}).is_success
    change = {**profile, "base_url": "https://two.example/v1"}
    assert not client.post(url + "/test", json=change).json()["ok"]
    assert client.post(url, json=change).status_code == 422


def test_inactive_save_cannot_retarget_an_active_connection_with_consent(client):
    url = ROOT + "/openai"
    assert client.post(url, json={"api_key": "first", "allow_source_sharing": True}).is_success
    result = client.post(
        url, json={"base_url": "https://example.com", "api_key": "second", "activate": False}
    )
    assert not result.json()["source_sharing"]


def test_concurrent_profile_edit_cannot_restore_revoked_consent(client, monkeypatch):
    assert client.post(ROOT + "/ollama", json={"allow_source_sharing": True}).is_success
    ready, resume = Event(), Event()
    save = provider_routes.save_provider_store
    acquire = FileLock.acquire

    def pause_edit(store):
        if "custom" in store["profiles"] and store["allow_source_sharing"]:
            ready.set()
            assert resume.wait(10)
        save(store)

    def signal_lock_attempt(lock, *args, **kwargs):
        resume.set()
        return acquire(lock, *args, **kwargs)

    monkeypatch.setattr(provider_routes, "save_provider_store", pause_edit)
    profile = {"base_url": "https://one.example/v1", "chat_model": "m", "activate": False}
    with ThreadPoolExecutor(max_workers=1) as pool:
        edit = pool.submit(client.post, ROOT + "/custom", json=profile)
        try:
            assert ready.wait(10)
            # A serialized writer must let the edit finish before it can read the store.
            monkeypatch.setattr(FileLock, "acquire", signal_lock_attempt)
            assert client.post(ROOT + "/source-sharing", json={"enabled": False}).is_success
        finally:
            resume.set()  # Unlocked writers would finish revoking before the stale edit.
        assert edit.result().is_success
    saved = provider_store.load_provider_store()
    assert saved["allow_source_sharing"] is False
    assert set(saved["profiles"]) == {"ollama", "custom"}


def test_busy_store_rejects_mutations_without_changing_profiles(client, monkeypatch):
    assert client.post(ROOT + "/ollama", json={}).is_success
    before = provider_store._store_path().read_bytes()
    contender = provider_store.provider_store_lock()
    contender.timeout = 0
    monkeypatch.setattr(provider_routes, "provider_store_lock", lambda: contender)
    with provider_store.provider_store_lock():
        responses = [
            client.post(ROOT + "/source-sharing", json={"enabled": True}),
            client.post(ROOT + "/ollama", json={"chat_model": "changed"}),
            client.post(ROOT + "/ollama/activate", json={"enabled": True}),
            client.delete(ROOT + "/ollama"),
        ]
        assert client.get(ROOT).is_success
    for response in responses:
        assert response.status_code == 503
        assert response.json()["code"] == "provider_store_busy"
    assert provider_store._store_path().read_bytes() == before


@pytest.mark.parametrize(
    "body",
    [
        b"<html>",
        b"[]",
        b"{}",
        b'{"data":[{}]}',
        b'{"data":[{"id":2}]}',
        b'{"data":[{"id":"reflected-test-secret"}]}',
    ],
)
def test_invalid_reply_is_not_a_connection(client, monkeypatch, body):
    monkeypatch.setattr(
        httpx.HTTPTransport, "handle_request", lambda *_: httpx.Response(200, content=body)
    )
    result = client.post(ROOT + "/openai/test", json={"api_key": "test-secret"})
    assert not result.json()["ok"]
    assert "test-secret" not in result.text


@pytest.mark.parametrize("provider", ["anthropic", "chatgpt"])
def test_invalid_native_response_is_not_a_connection(client, monkeypatch, provider):
    monkeypatch.setattr(
        httpx.HTTPTransport, "handle_request", lambda *_: httpx.Response(200, content=b"<html>")
    )
    monkeypatch.setattr(provider_routes, "chatgpt_signed_in", lambda: True)
    monkeypatch.setattr(chatgpt, "_access_token", lambda _: "test-secret")
    result = client.post(ROOT + f"/{provider}/test", json={"api_key": "test-secret"})
    assert not result.json()["ok"]
    assert "test-secret" not in result.text


@pytest.mark.parametrize(
    ("provider", "status"),
    [("openai", 200), ("anthropic", 200), ("chatgpt", 200), ("custom", 500)],
)
def test_probe_stops_reading_oversized_streams(client, monkeypatch, provider, status):
    class Catalog(httpx.SyncByteStream):
        exhausted = closed = False

        def __iter__(self):
            chunk = b" " * 65536
            for _ in range(65):
                yield chunk
            self.exhausted = True
            yield b'{"data":[],"content":[{}],"models":[]}'

        def close(self):
            self.closed = True

    stream = Catalog()
    monkeypatch.setattr(
        httpx.HTTPTransport, "handle_request", lambda *_: httpx.Response(status, stream=stream)
    )
    monkeypatch.setattr(provider_routes, "chatgpt_signed_in", lambda: True)
    monkeypatch.setattr(chatgpt, "_access_token", lambda _: "test-secret")
    payload = {
        "base_url": "https://one.example/v1",
        "api_key": "test-secret",
        "chat_model": "sample",
    }
    result = client.post(ROOT + f"/{provider}/test", json=payload)
    assert stream.closed and not stream.exhausted
    assert result.status_code == 200 and not result.json()["ok"]
    assert "size limit" in result.json()["message"]
    assert "test-secret" not in result.text


def test_probe_disallows_compressed_responses(client, monkeypatch):
    def respond(_, request):
        assert request.headers["Accept-Encoding"] == "identity"
        return httpx.Response(
            200,
            headers={"Content-Encoding": "gzip"},
            stream=httpx.ByteStream(gzip.compress(b'{"data":[]}')),
        )

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", respond)
    result = client.post(ROOT + "/openai/test", json={"api_key": "test-secret"})
    assert not result.json()["ok"]
    assert "compression" in result.json()["message"]


@pytest.mark.parametrize("extra", [0, 1])
def test_probe_size_boundary(client, monkeypatch, extra):
    body = b'{"choices":[{"message":{"content":"OK"}}]}'.ljust(4 * 1024 * 1024 + extra)
    monkeypatch.setattr(
        httpx.HTTPTransport, "handle_request", lambda *_: httpx.Response(200, content=body)
    )
    result = client.post(ROOT + "/openai/test", json={"api_key": "test-secret"}).json()
    assert result["ok"] is (extra == 0)
    if extra == 0:
        assert "verified" in result["message"]


def test_session_needs_usable_tokens_and_scopes(client):
    path = chatgpt._storage() / "session"
    session = {"refresh_token": "refresh", "scopes": sorted(chatgpt.REQUIRED)}
    chatgpt._write(path, session)
    assert not provider_store.chatgpt_signed_in()
    assert client.post(ROOT + "/chatgpt", json={}).status_code == 409
    assert client.post(ROOT + "/chatgpt/activate").status_code == 409
    session.update(access_token="access", expires_at=time() + 300, client_id="app", id_token="id")
    chatgpt._write(path, session)
    assert provider_store.chatgpt_signed_in()
    assert client.post(ROOT + "/chatgpt/activate", json={"enabled": True}).is_success
    chatgpt._write(path, {**session, "expires_at": 0})
    assert provider_store.chatgpt_signed_in()  # Renewable without assuming a network refresh.
    chatgpt._write(path, {**session, "refresh_token": " "})
    assert not provider_store.chatgpt_signed_in()
    assert client.post(ROOT + "/chatgpt/activate").status_code == 409


def test_anthropic_never_falls_back_to_an_embedding_key(client):
    settings = ProviderSettings(
        _env_file=None,
        allow_source_sharing=True,
        chat_base_url="https://chat.example",
        chat_model="test-model",
        model_base_url="https://embed.example",
        model_api_key="embedding-only",
    )
    with pytest.raises(ProviderUnavailable):
        AnthropicMessages(settings).generate_structured("system", {})


def test_fresh_workspace_has_no_active_provider(client, monkeypatch):
    monkeypatch.setattr(
        "app.intelligence.providers.provider_settings", ProviderSettings.model_construct
    )
    settings = client.get("/api/v1/experience/settings").json()
    assert settings["source"] == "none"
    assert settings["active_provider"] is None
    assert not settings["source_sharing"]
