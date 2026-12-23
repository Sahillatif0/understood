"""Capture a held-out authoring request on two existing adapters, entirely offline."""

import json
from pathlib import Path
from uuid import UUID

import httpx
import pytest

from app.intelligence import chatgpt
from app.intelligence.providers import OpenAICompatible, ProviderSettings
from app.retrieval.answers import answer_question
from app.retrieval.search import Excerpt

CASES = Path(__file__).resolve().parents[3] / "benchmarks/teaching_holdout/cases.json"


@pytest.mark.parametrize("case_id", ["restart-selection", "delivery-unknown", "renewal-practice"])
def test_prediction_pilot_uses_matched_inputs_without_rubric(monkeypatch, case_id):
    case = next(case for case in json.loads(CASES.read_text()) if case["id"] == case_id)
    row = case["evidence"][0]
    evidence = Excerpt(
        id=UUID(int=10),
        file_id=UUID(int=20),
        path=row["path"],
        language="typescript" if row["path"].endswith(".ts") else "python",
        symbol=None,
        start_line=1,
        end_line=len(row["source"].splitlines()),
        text=row["source"].rstrip("\n"),
        score=1,
    )
    explicit = case_id == "renewal-practice"
    expected_prediction = case_id != "delivery-unknown"
    result = (
        {
            "insufficient_evidence": False,
            "claims": [
                {
                    "text": "Only paused runs are queued; a finished run is not queued.",
                    "citation_ids": [str(evidence.id)],
                    "support": "direct",
                }
            ],
            "visual": {
                "prediction": {
                    "title": "Will the run be queued?",
                    "question": "Will this run be queued when you resume it?",
                    "claim": 0,
                    "cases": [
                        {"label": "Paused run", "outcome": True},
                        {"label": "Finished run", "outcome": False},
                    ],
                }
            },
        }
        if expected_prediction
        else {
            "insufficient_evidence": True,
            "claims": [],
            "limitation": "The source records acceptance but not delivery time.",
        }
    )
    if explicit:
        result["claims"][0]["text"] = "Only active loans without a hold can renew."
        result["visual"]["prediction"] = {
            "title": "Renew the loan",
            "question": "Can this loan renew?",
            "claim": 0,
            "cases": [
                {"label": "Active, no hold", "outcome": True},
                {"label": "Active, on hold", "outcome": False},
            ],
        }
    lesson = json.dumps(result)
    requests = {}

    def fake_transport(request):
        assert request.method == "POST"
        body = json.loads(request.content)
        if str(request.url) == "https://api.groq.com/openai/v1/chat/completions":
            assert "groq" not in requests, "Unexpected repeat dispatch."
            requests["groq"] = body
            return httpx.Response(
                200,
                stream=httpx.ByteStream(
                    json.dumps(
                        {"choices": [{"finish_reason": "stop", "message": {"content": lesson}}]}
                    ).encode()
                ),
            )
        assert str(request.url) == chatgpt.API + "/responses"
        assert "chatgpt" not in requests, "Unexpected repeat dispatch."
        requests["chatgpt"] = body
        events = [
            {"type": "response.output_text.delta", "delta": lesson},
            {"type": "response.completed", "response": {"status": "completed"}},
        ]
        return httpx.Response(
            200,
            stream=httpx.ByteStream(
                "".join(f"data: {json.dumps(event)}\n\n" for event in events).encode()
            ),
        )

    real_client = httpx.Client
    monkeypatch.setattr(
        httpx,
        "Client",
        lambda **options: real_client(transport=httpx.MockTransport(fake_transport), **options),
    )
    monkeypatch.setattr(chatgpt, "_access_token", lambda _: "test-only")
    monkeypatch.setattr(chatgpt, "_models", lambda *_args, **_kwargs: {"gpt-6.1-terra"})
    groq = OpenAICompatible(
        ProviderSettings(
            _env_file=None,
            model_base_url="https://api.groq.com/openai/v1",
            chat_model="openai/gpt-oss-120b",
            allow_source_sharing=True,
        )
    )
    response = chatgpt.ChatGPTResponses("gpt-6.1-terra", source_authorized=True)
    for adapter in (groq, response):
        answer = answer_question(
            case["question"],
            [evidence],
            adapter,
            director=True,
            prediction_pilot=True,
            practice_requested=explicit,
        )
        assert answer.mode == "generated"
        assert answer.insufficient_evidence is not expected_prediction
        if expected_prediction:
            assert answer.visual["prediction"]["cases"] == result["visual"]["prediction"]["cases"]
        else:
            assert answer.visual is None
    groq_wire, chat_wire = requests["groq"], requests["chatgpt"]
    prompt = groq_wire["messages"][0]["content"]
    assert prompt == chat_wire["instructions"] and "two contrasting sample cases" in prompt
    assert ("The learner explicitly requested practice" in prompt) is explicit
    payload = json.loads(groq_wire["messages"][1]["content"])
    assert payload == json.loads(chat_wire["input"][0]["content"])
    assert payload.keys() == {"question", "evidence"}
    assert payload["question"] == case["question"]
    assert len(payload["evidence"]) == 1
    assert payload["evidence"][0]["text"] == row["source"].rstrip("\n")
    assert groq_wire["response_format"] == chat_wire["text"]["format"] == {"type": "json_object"}
    # Equivalent teaching inputs do not imply equivalent inference/runtime constraints.
    assert groq_wire["max_tokens"] == 650 and "reasoning_effort" not in groq_wire
    assert chat_wire["reasoning"] == {"effort": "low"} and "max_output_tokens" not in chat_wire
    assert chat_wire["store"] is False
