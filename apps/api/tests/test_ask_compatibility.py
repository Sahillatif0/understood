import json

import pytest

from app.intelligence.providers import (
    OpenAICompatible,
    ProviderSettings,
    ProviderUnavailable,
    _provider_error,
)


@pytest.mark.parametrize("status", [400, 401, 402, 422, 429])
def test_retry_only_when_json_mode_is_rejected(monkeypatch, status):
    provider = OpenAICompatible(ProviderSettings(chat_model="example"))
    calls = []

    def post(path, body):
        calls.append(body.copy())
        if len(calls) == 1:
            raise _provider_error(
                status,
                json.dumps(
                    {
                        "error": {
                            "message": "response_format json_object is not supported. PRIVATE",
                        }
                    }
                ).encode(),
            )
        return {"choices": [{"message": {"content": "```json\n{}\n```"}, "finish_reason": "stop"}]}

    monkeypatch.setattr(provider, "_post", post)
    if status in (400, 422):
        assert provider.generate_structured("Return JSON", {"question": "what?"}) == {}
        assert len(calls) == 2
        assert "response_format" in calls[0] and "response_format" not in calls[1]
        assert calls[0]["messages"] == calls[1]["messages"]
    else:
        with pytest.raises(ProviderUnavailable, match="HTTP") as error:
            provider.generate_structured("Return JSON", {"question": "what?"})
        assert "PRIVATE" not in str(error.value)
        assert len(calls) == 1


@pytest.mark.parametrize("valid", [True, False])
def test_groq_validation_failure_retries_with_checked_citations(monkeypatch, valid):
    from uuid import uuid4

    from app.retrieval.answers import answer_question
    from app.retrieval.search import Excerpt

    source = Excerpt(
        id=uuid4(),
        file_id=uuid4(),
        path="index.ts",
        language="typescript",
        start_line=1,
        end_line=1,
        text="export const limit = 10",
        symbol=None,
        score=1,
    )
    provider = OpenAICompatible(ProviderSettings(chat_model="openai/gpt-oss-120b"))
    calls = []

    def post(path, body):
        calls.append(body)
        if len(calls) == 1:
            raise ProviderUnavailable("Rejected", status=400, code="json_validate_failed")
        assert "response_format" not in body
        result = {
            "insufficient_evidence": False,
            "claims": [
                {
                    "text": "The limit is 10.",
                    "support": "direct",
                    "citation_ids": [str(source.id if valid else uuid4())],
                }
            ],
        }
        return {"choices": [{"message": {"content": json.dumps(result)}, "finish_reason": "stop"}]}

    monkeypatch.setattr(provider, "_post", post)
    answer = answer_question("What is the limit?", [source], provider, director=True)
    assert len(calls) == 2
    assert answer.mode == ("generated" if valid else "extractive")
    assert bool(answer.claims) == valid
