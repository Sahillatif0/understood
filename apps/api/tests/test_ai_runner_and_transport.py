"""Unit tests for shared generation runner, provider retry, model cache, and answer repair."""

import json
from types import SimpleNamespace
from uuid import UUID

import httpx
import pytest

from app.intelligence import chatgpt
from app.intelligence.providers import OpenAICompatible, ProviderSettings, ProviderUnavailable
from app.intelligence.runner import (
    acquire_concurrency_slot,
    acquire_key_lock,
    estimate_tokens,
    extract_usage,
)
from app.retrieval.answers import answer_question
from app.retrieval.search import Excerpt


def test_estimate_tokens_handles_str_bytes_and_json():
    assert estimate_tokens("abc", completion_reserve=100, overhead=0) == 101
    assert estimate_tokens(b"abcdef", completion_reserve=0, overhead=10) == 12
    assert estimate_tokens({"k": "value"}, completion_reserve=50, overhead=100) > 150


def test_acquire_key_lock_allows_distinct_keys_and_blocks_same_key():
    with acquire_key_lock("key-a") as got_a1:
        assert got_a1 is True
        with acquire_key_lock("key-a") as got_a2:
            assert got_a2 is False
        with acquire_key_lock("key-b") as got_b:
            assert got_b is True


def test_acquire_concurrency_slot_is_reentrant_free():
    with acquire_concurrency_slot() as got:
        assert got is True


def test_extract_usage_normalizes_provider_metadata():
    gen = SimpleNamespace(
        last_usage={
            "prompt_tokens": 120,
            "completion_tokens": 45,
            "total_tokens": 165,
            "completion_tokens_details": {"reasoning_tokens": 12},
        },
        last_finish_reason="stop",
        last_model="gpt-test",
        last_retry_count=1,
    )
    usage = extract_usage(gen, latency_ms=250)
    assert usage == {
        "input_tokens": 120,
        "output_tokens": 45,
        "total_tokens": 165,
        "reasoning_tokens": 12,
        "finish_reason": "stop",
        "runtime_model": "gpt-test",
        "retry_count": 1,
        "latency_ms": 250,
    }


def test_openai_compatible_retries_transient_503_and_not_400(monkeypatch):
    monkeypatch.setattr("app.intelligence.providers.sleep", lambda _s: None)
    settings = ProviderSettings(
        allow_source_sharing=True,
        model_base_url="https://api.example.com/v1",
        chat_model="test-model",
    )
    attempts = []

    def respond_503_then_ok(_request):
        attempts.append(1)
        if len(attempts) == 1:
            return httpx.Response(503, json={"error": {"code": "rate_limit_exceeded"}})
        return httpx.Response(
            200,
            json={"choices": [{"finish_reason": "stop", "message": {"content": '{"ok": true}'}}]},
        )

    client_cls = httpx.Client
    monkeypatch.setattr(
        "app.intelligence.providers.httpx.Client",
        lambda **kwargs: client_cls(transport=httpx.MockTransport(respond_503_then_ok), **kwargs),
    )
    provider = OpenAICompatible(settings)
    result = provider.generate_json_schema("sys", {}, {"type": "object"})
    assert result == {"ok": True}
    assert len(attempts) == 2
    assert provider.last_retry_count == 1
    provider.close()

    attempts.clear()

    def respond_400(_request):
        attempts.append(1)
        return httpx.Response(400, json={"error": {"code": "invalid_request_error"}})

    monkeypatch.setattr(
        "app.intelligence.providers.httpx.Client",
        lambda **kwargs: client_cls(transport=httpx.MockTransport(respond_400), **kwargs),
    )
    provider_400 = OpenAICompatible(settings)
    with pytest.raises(ProviderUnavailable):
        provider_400.generate_json_schema("sys", {}, {"type": "object"})
    assert len(attempts) == 1
    assert provider_400.last_retry_count == 0
    provider_400.close()


def test_chatgpt_models_endpoint_is_cached_and_refreshed_on_miss(monkeypatch):
    chatgpt.clear_model_cache()
    model_calls = []

    def respond(request):
        if request.url.path.endswith("/models"):
            model_calls.append(1)
            models = [{"visibility": "list", "slug": "m1", "display_name": "M1"}]
            if len(model_calls) >= 2:
                models.append({"visibility": "list", "slug": "m2", "display_name": "M2"})
            return httpx.Response(200, json={"models": models})
        events = [
            {"type": "response.output_text.delta", "delta": '{"ok":true}'},
            {"type": "response.completed", "response": {"status": "completed", "model": "m1"}},
        ]
        return httpx.Response(200, text="".join(f"data: {json.dumps(e)}\n\n" for e in events))

    client_cls = httpx.Client
    monkeypatch.setattr(
        chatgpt.httpx, "Client", lambda **_: client_cls(transport=httpx.MockTransport(respond))
    )
    monkeypatch.setattr(chatgpt, "_access_token", lambda _: "cache-test-token")

    gen1 = chatgpt.ChatGPTResponses("m1", source_authorized=True)
    assert gen1.generate_json_schema("sys", {}, {}) == {"ok": True}
    assert gen1.generate_json_schema("sys", {}, {}) == {"ok": True}
    assert len(model_calls) == 1

    gen2 = chatgpt.ChatGPTResponses("m2", source_authorized=True)
    assert gen2.generate_json_schema("sys", {}, {}) == {"ok": True}
    assert len(model_calls) == 2
    chatgpt.clear_model_cache()


def test_answer_question_uses_strict_schema_and_succeeds_after_repair():
    excerpt = Excerpt(
        id=UUID(int=1),
        file_id=UUID(int=2),
        path="demo.py",
        language="python",
        start_line=1,
        end_line=1,
        symbol=None,
        score=1,
        text="return True",
    )
    calls = []

    class RepairingGenerator:
        def generate_json_schema(self, _instructions, payload, schema, **_kwargs):
            calls.append((payload, schema))
            if len(calls) == 1:
                return {"insufficient_evidence": False, "claims": [{"bad": "shape"}]}
            return {
                "insufficient_evidence": False,
                "claims": [
                    {
                        "text": "The function returns True.",
                        "citation_ids": [str(excerpt.id)],
                        "support": "direct",
                        "simple": None,
                    }
                ],
                "limitation": None,
            }

    answer = answer_question("What returns?", [excerpt], RepairingGenerator())
    assert len(calls) == 2
    assert calls[0][1]["additionalProperties"] is False
    assert answer.mode == "generated"
    assert answer.diagnostics["repair_attempts"] == 1
    assert answer.diagnostics["repair_succeeded"] is True
    assert answer.claims[0].text == "The function returns True."
