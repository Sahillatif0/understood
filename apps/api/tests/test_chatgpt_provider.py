from time import monotonic

import httpx
import pytest

from app.intelligence import chatgpt
from app.intelligence.project_knowledge import _claims_security
from app.intelligence.providers import ProviderUnavailable


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Calls authenticate(user).", False),
        ("Calls `authenticate` and returns the identifier.", False),
        ("A test calls authenticate with an empty string.", False),
        ("The handler invokes the function service.authenticate.", False),
        ("The check does not verify credentials.", False),
        ("The user is not authenticated.", False),
        ("No credential verification is performed.", False),
        ("Calls authenticate(user), then authenticates the caller.", True),
        ("A test calls authenticate with a value and verifies the password.", True),
        ("The handler can authenticate users with credentials.", True),
        ("It does not check a password but verifies the user credentials.", True),
        ("An authenticated caller retrieves notes.", True),
    ],
)
def test_security_claims(text, expected):
    assert _claims_security(text) is expected


def test_callback_requires_state_and_issued_client():
    args = {"code": ["code"], "state": ["state"], "client_id": ["oaiapp_example"]}
    assert chatgpt._callback(args, "state", None) == ("oaiapp_example", "code")
    for invalid, state, registered in (
        (args, "wrong", None),
        (args, "state", "other"),
        ({**args, "client_id": [chatgpt.DYNAMIC]}, "state", None),
        ({**args, "error": ["access_denied"]}, "state", None),
    ):
        with pytest.raises(ProviderUnavailable):
            chatgpt._callback(invalid, state, registered)


@pytest.mark.parametrize("terminal", ["completed", "incomplete", "missing"])
def test_responses_requires_terminal_success(monkeypatch, terminal):
    import json

    def respond(request):
        if request.url.path.endswith("/models"):
            return httpx.Response(
                200,
                json={
                    "models": [{"visibility": "list", "slug": "gpt-6.2-sol", "display_name": "Sol"}]
                },
            )
        body = json.loads(request.content)
        assert body["store"] is False and body["stream"] is True
        assert body["text"]["format"]["strict"] and "max_output_tokens" not in body
        assert body["model"] == "gpt-6.2-sol" and body["reasoning"]["effort"] == "medium"
        events = [{"type": "response.output_text.delta", "delta": '{"ok":true}'}]
        if terminal != "missing":
            events.append(
                {
                    "type": "response." + terminal,
                    "response": {
                        "status": terminal,
                        "model": "gpt-6.2-sol-verified",
                        "usage": {"input_tokens": 20},
                    },
                }
            )
        return httpx.Response(200, text="".join(f"data: {json.dumps(e)}\n\n" for e in events))

    client = httpx.Client
    monkeypatch.setattr(
        chatgpt.httpx, "Client", lambda **_: client(transport=httpx.MockTransport(respond))
    )
    monkeypatch.setattr(chatgpt, "_access_token", lambda _: "test-token")
    gen = chatgpt.ChatGPTResponses("gpt-6.2-sol", source_authorized=True)
    if terminal == "completed":
        assert gen.generate_json_schema("system", {}, {}, reasoning_effort="medium") == {"ok": True}
        assert gen.last_model == "gpt-6.2-sol-verified" and gen.last_usage["prompt_tokens"] == 20
    else:
        with pytest.raises(ProviderUnavailable):
            gen.generate_json_schema("system", {}, {}, reasoning_effort="medium")


def test_source_sharing_is_explicit_and_stream_is_bounded(monkeypatch):
    def deny(*_args, **_kwargs):
        pytest.fail("No connection should be opened.")

    monkeypatch.setattr(chatgpt.httpx, "Client", deny)
    with pytest.raises(ProviderUnavailable, match="Explicit authorization"):
        chatgpt.ChatGPTResponses("model", source_authorized=False).generate_json_schema("", {}, {})
    with pytest.raises(ProviderUnavailable, match="time limit"):
        list(chatgpt._events(["data: {}"], monotonic() - 1))


def test_stream_limits_report_distinct_safe_diagnostics():
    diagnostics = {}
    with pytest.raises(ProviderUnavailable) as expired:
        list(chatgpt._events(["data: {}"], monotonic() - 1, diagnostics))
    assert expired.value.code == "total_deadline"
    with pytest.raises(ProviderUnavailable) as oversized:
        list(chatgpt._events(["x" * 4_000_001], monotonic() + 10, {}))
    assert oversized.value.code == "response_size_limit"
    diagnostics = {}
    assert list(
        chatgpt._events(
            ['data: {"type":"response.output_text.delta"}', ""], monotonic() + 10, diagnostics
        )
    )
    assert diagnostics["event_count"] == 1 and diagnostics["response_bytes"] > 0
    assert "first_event_ms" in diagnostics and "first_output_ms" in diagnostics


@pytest.mark.parametrize(
    "case",
    ["success", "http", "rate", "capacity", "incomplete", "missing", "invalid", "stream_error"],
)
def test_stream_diagnostics_are_safe_and_survive_failures(monkeypatch, case):
    import json

    secret = "PRIVATE_SOURCE_AND_BEARER_TOKEN"

    def respond(request):
        if request.url.path.endswith("/models"):
            return httpx.Response(
                200, json={"models": [{"visibility": "list", "slug": "m", "display_name": "M"}]}
            )
        if case in {"http", "rate", "capacity"}:
            status = {"http": 400, "rate": 429, "capacity": 503}[case]
            return httpx.Response(
                status,
                headers={"x-request-id": "req_12345678"},
                json={"error": {"message": secret, "code": secret}},
            )
        if case == "stream_error":
            event = {"type": "error", "code": "unknown_example", "message": secret}
            return httpx.Response(
                200,
                headers={"x-request-id": "req_12345678"},
                text=f"data: {json.dumps(event)}\n\n",
            )
        events = []
        if case not in {"incomplete", "missing"}:
            events.append(
                {
                    "type": "response.output_text.delta",
                    "delta": "{" if case == "invalid" else '{"ok":true}',
                }
            )
        if case != "missing":
            events.append(
                {
                    "type": "response.incomplete" if case == "incomplete" else "response.completed",
                    "response": {
                        "status": "incomplete" if case == "incomplete" else "completed",
                        "model": "m",
                        "error": {"code": "server_error", "message": secret},
                    },
                }
            )
        return httpx.Response(
            200,
            headers={"x-request-id": "req_12345678"},
            text="".join(f"data: {json.dumps(e)}\n\n" for e in events),
        )

    client = httpx.Client
    monkeypatch.setattr(
        chatgpt.httpx, "Client", lambda **_: client(transport=httpx.MockTransport(respond))
    )
    monkeypatch.setattr(chatgpt, "_access_token", lambda _: secret)
    gen = chatgpt.ChatGPTResponses("m", source_authorized=True)
    if case == "success":
        assert gen.generate_structured("", {}) == {"ok": True}
        assert gen.last_usage["prompt_tokens"] is None
    else:
        with pytest.raises(ProviderUnavailable) as caught:
            gen.generate_structured("", {})
        assert caught.value.diagnostics["http_status"] == {
            "http": 400,
            "rate": 429,
            "capacity": 503,
        }.get(case, 200)
        assert secret not in json.dumps(caught.value.diagnostics)
        if case == "stream_error":
            assert caught.value.diagnostics["termination"] == "error"
            assert caught.value.diagnostics["category"] == "provider_rejection"
            assert caught.value.diagnostics["event_count"] == 1
            assert "provider_code" not in caught.value.diagnostics
    assert gen.last_diagnostics["request_id"] == "req_12345678"
    assert gen.last_diagnostics["duration_ms"] >= 0
    assert gen.last_diagnostics["retry_count"] == gen.last_diagnostics["fallback_count"] == 0
    assert secret not in json.dumps(gen.last_diagnostics)


@pytest.mark.parametrize(
    ("error_type", "code"),
    [(httpx.ConnectTimeout, "connect_timeout"), (httpx.ReadTimeout, "stream_inactivity_timeout")],
)
def test_transport_timeouts_have_distinct_codes(monkeypatch, error_type, code):
    def respond(request):
        if request.url.path.endswith("/models"):
            return httpx.Response(
                200, json={"models": [{"visibility": "list", "slug": "m", "display_name": "M"}]}
            )
        raise error_type("timeout", request=request)

    client = httpx.Client
    monkeypatch.setattr(
        chatgpt.httpx, "Client", lambda **_: client(transport=httpx.MockTransport(respond))
    )
    monkeypatch.setattr(chatgpt, "_access_token", lambda _: "test-token")
    with pytest.raises(ProviderUnavailable) as captured:
        chatgpt.ChatGPTResponses("m", source_authorized=True).generate_json_schema("", {}, {})
    assert captured.value.code == code
    assert captured.value.diagnostics["termination"] == code


def test_refresh_rotates_protected_tokens_and_preserves_identity(tmp_path, monkeypatch):
    from time import time

    monkeypatch.setattr(chatgpt, "_storage", lambda: tmp_path)
    path = tmp_path / "session"
    chatgpt._write(
        path,
        {
            "client_id": "oaiapp_test",
            "scopes": sorted(chatgpt.REQUIRED),
            "refresh_token": "old-refresh",
            "id_token": "verified-id-token",
            "expires_at": time() - 1,
        },
    )
    calls = []

    def respond(request):
        calls.append(request)
        assert request.url == chatgpt.TOKEN
        assert b"refresh_token=old-refresh" in request.content
        return httpx.Response(
            200,
            json={
                "access_token": "new-access",
                "refresh_token": "new-refresh",
                "expires_in": 3600,
                "token_type": "Bearer",
            },
        )

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        assert chatgpt._access_token(client) == "new-access"
        assert chatgpt._access_token(client) == "new-access"
    saved = chatgpt._read(path)
    assert len(calls) == 1 and saved["refresh_token"] == "new-refresh"
    assert saved["id_token"] == "verified-id-token"


def test_token_exchange_requires_plan_grant():
    def respond(_request):
        return httpx.Response(
            200,
            json={
                "scope": "openid profile",
                "token_type": "Bearer",
                "access_token": "access",
                "refresh_token": "refresh",
                "expires_in": 3600,
            },
        )

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        with pytest.raises(ProviderUnavailable, match="required plan permissions"):
            chatgpt._tokens(client, {})


def test_expired_investigation_does_not_attempt_sign_in_or_send_prompts(monkeypatch):
    generator = chatgpt.ChatGPTResponses("test", source_authorized=True)
    generator.request_deadline = monotonic() - 1
    monkeypatch.setattr(chatgpt, "_access_token", lambda *_: pytest.fail("opened session"))
    with pytest.raises(ProviderUnavailable) as error:
        generator.generate_structured("system", {})
    assert error.value.code == "total_deadline"


def test_investigation_rechecks_time_after_catalog(monkeypatch):
    generator = chatgpt.ChatGPTResponses("test", source_authorized=True)
    generator.request_deadline = 105
    now = [100]
    monkeypatch.setattr(chatgpt, "monotonic", lambda: now[0])
    monkeypatch.setattr(chatgpt, "_access_token", lambda *_: "token")

    def models(*args, **kwargs):
        now[0] = 106
        return {"test": "Test"}

    monkeypatch.setattr(chatgpt, "_models", models)
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", lambda *_: pytest.fail("live I/O"))
    with pytest.raises(ProviderUnavailable) as error:
        generator.generate_structured("system", {})
    assert error.value.code == "total_deadline"


def test_desktop_authorization_callback_and_status(monkeypatch):
    from time import sleep
    from urllib.parse import parse_qs, urlsplit

    from fastapi.testclient import TestClient

    from app.experience import provider_routes
    from app.main import app

    monkeypatch.setattr(provider_routes, "_login", provider_routes.ChatGPTLogin())
    links = []

    def launch(url):
        links.append(parse_qs(urlsplit(url).query))
        return True

    monkeypatch.setattr(chatgpt.webbrowser, "open", launch)
    monkeypatch.setattr(chatgpt, "_identity", lambda *args: "test-user")
    monkeypatch.setattr(
        chatgpt,
        "_tokens",
        lambda *args: {
            "id_token": "private-id",
            "access_token": "private-token",
            "refresh_token": "private-refresh",
            "expires_at": 9999999999,
            "scopes": sorted(chatgpt.REQUIRED),
        },
    )
    client = TestClient(app, base_url="http://127.0.0.1")
    url = "/api/v1/experience/providers/chatgpt/sign-in"

    def finished():
        for _ in range(150):
            status = client.get(url).json()
            if status["state"] != "pending":
                return status
            sleep(0.02)
        pytest.fail("Login did not finish")

    assert client.post(url).status_code == 202
    assert client.post(url).json() == {"state": "pending"}
    for _ in range(100):
        if links:
            break
        sleep(0.02)
    assert len(links) == 1
    params = links[0]
    assert params["code_challenge_method"] == ["S256"]
    response = httpx.get(
        params["redirect_uri"][0],
        params={
            "state": params["state"][0],
            "client_id": "test-client",
            "code": "private-code",
        },
        trust_env=False,
    )
    assert response.status_code == 200
    assert finished() == {"state": "complete"}
    assert provider_routes.chatgpt_signed_in()
    assert "private-" not in client.get(url).text
    client.post(url)
    client.delete(url)
    assert finished()["state"] == "failed"
    assert provider_routes.chatgpt_signed_in()
    monkeypatch.setattr(chatgpt.webbrowser, "open", lambda _: False)
    client.post(url)
    assert "browser" in finished()["message"]
