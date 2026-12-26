import json
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime
from uuid import uuid4

import httpx
import pytest

from app.intelligence.provider_store import get_provider_spec
from app.intelligence.providers import OpenAICompatible, ProviderSettings, _retry_after_seconds
from app.retrieval.answers import answer_question
from app.retrieval.hosted_ask import HostedAsk
from app.retrieval.search import Excerpt


@pytest.fixture(autouse=True)
def isolated_cooldowns(monkeypatch):
    monkeypatch.setattr("app.retrieval.hosted_ask._cooldowns", {})


def ask(
    monkeypatch,
    provider,
    model,
    *,
    status=200,
    reply="[S1] The limit is six.",
    code="export const limit = 6;",
    depth=None,
    headers=None,
    key=None,
):
    calls = []

    def respond(request):
        calls.append(json.loads(request.content))
        if status != 200:
            return httpx.Response(status, headers=headers, json={"error": {"message": "private"}})
        return httpx.Response(
            200, json={"choices": [{"message": {"content": reply}, "finish_reason": "stop"}]}
        )

    client = OpenAICompatible(
        ProviderSettings(
            _env_file=None,
            allow_source_sharing=True,
            model_base_url=get_provider_spec(provider).default_base_url,
            chat_model=model,
            model_api_key=key,
        )
    )
    transport = httpx.Client(transport=httpx.MockTransport(respond))
    monkeypatch.setattr(client, "_get_client", lambda *_: transport)
    source = Excerpt(
        id=uuid4(),
        file_id=uuid4(),
        path="booking.ts",
        language="typescript",
        start_line=1,
        end_line=1,
        symbol="limit",
        text=code,
        score=1,
    )
    with transport:
        answer = answer_question(
            "What is the limit?",
            [source],
            HostedAsk(client),
            diagnostics={"hosted_free": True},
            director=True,
            depth=depth,
        )
    return calls, answer


@pytest.mark.parametrize(
    ("provider", "model"),
    [
        ("groq", "openai/gpt-oss-120b"),
        ("groq", "openai/gpt-oss-20b"),
        ("openrouter", "openrouter/free"),
        ("openrouter", "example/code:free"),
    ],
)
def test_hosted_chat_is_one_plain_request_with_checked_source(monkeypatch, provider, model):
    calls, answer = ask(monkeypatch, provider, model)
    assert len(calls) == 1 and calls[0]["model"] == model
    assert "response_format" not in calls[0]
    assert answer.mode == "generated"
    assert answer.claims[0].citation_ids == [answer.citations[0].id]


@pytest.mark.parametrize(
    ("provider", "model"),
    [
        ("openrouter", "openai/gpt-4.1"),
        ("openrouter", "example/code:free:online"),
        ("openai", "openrouter/free"),
        ("groq", "unknown"),
    ],
)
def test_paid_or_unknown_route_never_receives_source(monkeypatch, provider, model):
    calls, answer = ask(monkeypatch, provider, model)
    assert calls == [] and answer.mode == "extractive"


@pytest.mark.parametrize("status", [401, 402, 429, 503])
def test_no_retries_or_fallback_provider(monkeypatch, status):
    calls, answer = ask(monkeypatch, "openrouter", "openrouter/free", status=status)
    assert len(calls) == 1 and answer.mode == "extractive"
    assert answer.diagnostics["provider_error"]["status"] == status
    assert "private" not in answer.generation_error


def test_rate_limit_blocks_only_same_account_model_until_expiry(monkeypatch):
    now = 100
    monkeypatch.setattr("app.retrieval.hosted_ask.monotonic", lambda: now)
    route = (monkeypatch, "openrouter", "openrouter/free")
    calls, first = ask(*route, status=429, headers={"Retry-After": "43"}, key="first")
    assert len(calls) == 1 and first.diagnostics["provider_error"]["retry_after_seconds"] == 43
    now += 10
    calls, second = ask(*route, key="first")
    assert not calls and second.mode == "extractive" and second.citations
    assert second.diagnostics["generation_attempts"] == 0
    assert second.diagnostics["provider_error"] == {
        "status": 429,
        "code": "hosted_cooldown",
        "retry_after_seconds": 33,
    }
    assert len(ask(*route, key="second")[0]) == 1
    assert len(ask(monkeypatch, "openrouter", "example/model:free", key="first")[0]) == 1
    now += 33
    assert len(ask(*route, key="first")[0]) == 1


def test_retry_after_bounds_dates_and_malformed_values():
    assert _retry_after_seconds(None) == _retry_after_seconds("private") == 60
    assert _retry_after_seconds("99999") == 3600
    assert _retry_after_seconds("0") == 1
    future = format_datetime(datetime.now(UTC) + timedelta(seconds=90), usegmt=True)
    assert 88 <= _retry_after_seconds(future) <= 90


@pytest.mark.parametrize(
    "reply", ["[S2] Invented.", "No source.", "[S1] Good.\nUncited.", "[S1] Unverified [S99]"]
)
def test_unverified_claims_are_not_shown(monkeypatch, reply):
    calls, answer = ask(monkeypatch, "groq", "openai/gpt-oss-120b", reply=reply)
    assert len(calls) == 1 and not answer.claims and answer.insufficient_evidence


@pytest.mark.parametrize("reply", ["The limit is six [S1].", "- [S1] The limit is six."])
def test_citation_placement_varies_by_free_model(monkeypatch, reply):
    calls, answer = ask(monkeypatch, "openrouter", "openrouter/free", reply=reply)
    assert len(calls) == 1 and answer.mode == "generated"
    assert answer.claims[0].citation_ids == [answer.citations[0].id]


@pytest.mark.parametrize(
    ("code", "claim", "expected"),
    [
        ("export const limit = 6;", "The limit is 7.", "claim_conflict"),
        ("export const limit = 6;", "The limit is 6.", "schema_valid"),
        ("return size <= 6;", "It checks size < 6.", "claim_conflict"),
        ("return size <= 6;", "It checks size <= 6", "schema_valid"),
        ("return save();", "It calls `erase()`", "claim_conflict"),
        ("return save();", "It calls `save()`", "schema_valid"),
        ("return save();", "It is in `other.ts`", "claim_conflict"),
        ("return save();", "It is in `booking.ts`", "schema_valid"),
        ("return jobs.pop(0);", "Starts a scheduler.", "claim_conflict"),
        ("startScheduler();", "Starts a scheduler.", "schema_valid"),
    ],
)
def test_cited_fact_holdout(monkeypatch, code, claim, expected):
    calls, answer = ask(
        monkeypatch, "openrouter", "openrouter/free", code=code, reply="[S1] " + claim
    )
    assert len(calls) == 1
    assert answer.diagnostics["validation"] == expected
    assert (answer.mode == "generated") == (expected == "schema_valid")


@pytest.mark.parametrize("depth", ["simple", "detailed", "technical"])
def test_depth_and_abstention(monkeypatch, depth):
    calls, answer = ask(monkeypatch, "openrouter", "openrouter/free", depth=depth, reply="UNKNOWN")
    assert depth in calls[0]["messages"][-1]["content"]
    assert answer.insufficient_evidence and not answer.claims


def test_missing_chat_distinguishes_project_and_provider_permissions():
    from app.intelligence.providers import remote_source_allowed, remote_source_repository
    from app.retrieval.routes import _chat_unavailable

    settings = ProviderSettings(_env_file=None, chat_model="mock", allow_source_sharing=False)
    assert "Chat sharing is off" in _chat_unavailable(settings)
    assert "Choose a chat model" in _chat_unavailable(
        settings.model_copy(update={"chat_model": None})
    )
    remote_source_allowed.set(False)
    assert "only permits local" in _chat_unavailable(settings)
    remote_source_repository.set(str(uuid4()))
    assert "Project sharing is off" in _chat_unavailable(settings)
