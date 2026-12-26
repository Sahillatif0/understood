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
