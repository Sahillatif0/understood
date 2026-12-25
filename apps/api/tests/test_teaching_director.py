import base64
import json
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.retrieval import teaching_images
from app.retrieval.answers import SYSTEM, answer_cache_schema, answer_question
from app.retrieval.search import Excerpt
from app.retrieval.teaching_images import ImageRequest, ImageSettings
from app.retrieval.teaching_visual import Experiment, normalize_visual


def test_director_uses_current_citations_and_quarantines_optional_parts():
    revision = uuid4()
    excerpt = Excerpt(
        id=uuid4(),
        file_id=uuid4(),
        path="src/catalog.ts",
        language="typescript",
        start_line=1,
        end_line=1,
        symbol="lookup",
        text="return tables[name]",
        score=1,
    )

    def reply(instructions, payload):
        assert instructions.startswith(SYSTEM)
        assert "zero-based" in instructions and payload["preferred_depth"] == "simple"
        return {
            "insufficient_evidence": False,
            "claims": [
                {
                    "text": "The evidence does not establish how a site uses the result.",
                    "support": "unresolved",
                    "citation_ids": [],
                },
                {
                    "text": "The lookup returns an entry by name.",
                    "support": "direct",
                    "citation_ids": [payload["evidence"][0]["id"]],
                },
            ],
            "visual": {
                "story": {
                    "title": "Find an entry",
                    "introduction": "Look up a named record.",
                    "nodes": [
                        {"id": "lookup", "label": "Look up a name", "object": "record", "claim": 1}
                    ],
                },
                "prediction": {
                    "title": "Choose a catalog name",
                    "question": "Does this sample have a matching entry?",
                    "claim": 1,
                    "cases": [
                        {"label": "Name in the catalog", "outcome": True},
                        {"label": "Unlisted name", "outcome": False},
                    ],
                },
                "experiment": {"operation": "execute", "code": "anything"},
                "illustration": {"subject": "An incomplete brief"},
            },
        }

    provider = SimpleNamespace(generate_structured=reply)
    answer = answer_question(
        "How do I find an entry?",
        [excerpt],
        provider,
        version_id=revision,
        director=True,
        prediction_pilot=True,
        depth="simple",
    )
    assert answer.mode == "generated"
    assert answer.visual["story"]["nodes"][0]["claim"] == 0
    assert answer.visual["prediction"]["claim"] == 0
    assert answer.citations[0].id == excerpt.id
    assert answer.citations[0].start_line == 1
    assert answer.evidence_status == "partial"
    assert answer.diagnostics["discarded_visual_parts"] == 2
    assert "visual" not in answer_cache_schema()["properties"]

    normal = answer_question(
        "How do I find an entry?",
        [excerpt],
        provider,
        version_id=revision,
        director=True,
        depth="simple",
    )
    assert normal.claims == answer.claims
    assert "prediction" not in normal.visual
    assert normal.diagnostics["discarded_visual_parts"] == 3


@pytest.mark.parametrize(
    ("extras", "bad_claim", "mode"),
    [
        ({"story": {"nodes": "malformed"}, "illustration": "wrong place"}, False, "generated"),
        ({"story": {}}, True, "extractive"),
        ({"unexpected": {}}, False, "extractive"),
    ],
)
def test_misplaced_optional_visuals_do_not_hide_valid_answer(extras, bad_claim, mode):
    snippet = Excerpt(
        id=uuid4(),
        file_id=uuid4(),
        path="helper.py",
        language="python",
        start_line=1,
        end_line=1,
        symbol=None,
        text="return customer_id",
        score=1,
    )
    identifier = str(uuid4() if bad_claim else snippet.id)
    provider = SimpleNamespace(
        generate_structured=lambda *_: {
            "insufficient_evidence": False,
            "claims": [{"text": "Returns the customer ID.", "citation_ids": [identifier]}],
            **extras,
        }
    )
    answer = answer_question("What is returned?", [snippet], provider, director=True)
    assert answer.mode == mode
    assert answer.visual is None
    if mode == "generated":
        assert answer.citations == [snippet]
        assert answer.diagnostics["discarded_visual_parts"] == len(extras)


def test_director_drops_links_to_unknown_nodes_and_unresolved_claims():
    story = {
        "title": "Find it",
        "introduction": "Pick a card.",
        "nodes": [{"id": "one", "label": "One", "object": "actor", "claim": 0}],
        "links": [{"origin": "one", "target": "unknown", "label": "next", "claim": 0}],
    }
    assert normalize_visual({"story": story}, {0: 0}) == (None, 1)
    assert normalize_visual({"story": story | {"links": []}}, {}) == (None, 1)
    assert normalize_visual({"story": story | {"nodes": story["nodes"] * 7}}, {0: 0}) == (None, 1)


@pytest.mark.parametrize("invalid", ["1", -1, True, 101])
def test_experiment_rejects_unsafe_or_unbounded_values(invalid):
    with pytest.raises(ValidationError):
        Experiment.model_validate(
            {
                "title": "Totals",
                "control": "Select records",
                "operation": "total",
                "initial": 0,
                "samples": [{"label": "Chairs", "value": invalid}, {"label": "Tables", "value": 2}],
            }
        )


@pytest.mark.parametrize(
    "brief",
    [
        "Render <svg> now",
        "Look up https://example.invalid",
        "Return result[i]",
        "Draw a password envelope",
        "Show my SECRET_VALUE",
    ],
)
def test_image_brief_rejects_code_and_credential_markers(brief):
    with pytest.raises(ValidationError):
        ImageRequest(brief=brief, consent=True)
    with pytest.raises(ValidationError):
        ImageRequest(brief="A book on a shelf.", consent=False)
    with pytest.raises(ValidationError):
        ImageRequest.model_validate({"brief": "A book on a shelf.", "consent": 1})


def test_image_transport_consent_payload_and_response_boundaries(monkeypatch):
    monkeypatch.setattr(
        teaching_images,
        "resolved_provider_settings",
        lambda: SimpleNamespace(allow_source_sharing=True),
    )
    monkeypatch.setattr(teaching_images, "source_sharing_permitted", lambda: False)
    settings = ImageSettings(
        allow_image_generation=True,
        image_api_key="fake-for-test",
        image_model="gpt-image-2.5-flare",
    )
    png_envelope = (
        teaching_images.PNG_HEADER
        + b"\x00\x00\x04\x00" * 2
        + bytes.fromhex("0000000049454e44ae426082")
    )
    encoded = base64.b64encode(png_envelope).decode()
    captured = []

    def reply(request):
        captured.append(json.loads(request.content))
        assert str(request.url) == teaching_images.IMAGE_URL
        return httpx.Response(
            200,
            json={
                "data": [{"b64_json": encoded}],
                "usage": {"input_tokens": 12, "output_tokens": 21, "raw_private": "secret"},
            },
        )

    transport = httpx.MockTransport(reply)
    brief = "A gardener sets labeled seeds into a wooden drawer."
    with pytest.raises(HTTPException) as blocked:
        teaching_images.generate_image(settings, brief, transport=transport)
    assert blocked.value.status_code == 403 and captured == []
    monkeypatch.setattr(teaching_images, "source_sharing_permitted", lambda: True)
    result = teaching_images.generate_image(settings, brief, transport=transport)
    assert result["usage"] == {"input_tokens": 12, "output_tokens": 21}
    assert result["png_base64"] == encoded
    assert len(captured) == 1
    assert captured[0] == {
        "model": "gpt-image-2.5-flare",
        "prompt": teaching_images.STYLE + brief,
        "n": 1,
        "size": "1024x1024",
        "quality": "low",
        "output_format": "png",
        "stream": False,
    }
    for payload in (
        {"data": [{"url": "https://unsafe.invalid"}]},
        {"data": [{"b64_json": "PHN2Zz4="}]},
        {"data": []},
    ):
        with pytest.raises(HTTPException) as failed:
            teaching_images.generate_image(
                settings,
                brief,
                transport=httpx.MockTransport(
                    lambda req, body=payload: httpx.Response(200, json=body)
                ),
            )
        assert failed.value.detail == {
            "code": "image_failed",
            "message": "The illustration could not be generated.",
        }


def test_source_prediction_reuses_surviving_claim_and_rejects_invalid_optional_data():
    prediction = {
        "title": "Does a link appear?",
        "question": "Does the sample project get a link?",
        "claim": 1,
        "cases": [
            {"label": "Project with an address", "outcome": True},
            {"label": "Project without an address", "outcome": False},
        ],
    }
    assert normalize_visual({"prediction": prediction}, {1: 0}) == (None, 1)
    assert normalize_visual({"prediction": prediction}, {1: 0}, allow_prediction=True) == (
        {"prediction": prediction | {"claim": 0}},
        0,
    )
    assert normalize_visual({"prediction": prediction}, {}, allow_prediction=True) == (None, 1)
    first, second = prediction["cases"]
    for bad in (
        {"claim": True},
        {"cases": [first, second | {"outcome": True}]},
        {"cases": [first, second | {"outcome": "false"}]},
        {"cases": [first, second | {"label": first["label"].upper()}]},
        {"cases": [first]},
        {"cases": [first, second, second]},
        {"code": "untrusted"},
    ):
        assert normalize_visual(
            {"prediction": prediction | bad}, {1: 0}, allow_prediction=True
        ) == (None, 1)


@pytest.mark.parametrize(
    ("optional_part", "bad_data"),
    [
        ("illustration", {"subject": "Missing the rest of the brief"}),
        ("experiment", {"operation": "unknown"}),
        (
            "prediction",
            {
                "title": "Try another value",
                "question": "Does this value qualify?",
                "claim": 0,
                "cases": [
                    {"label": "Value one", "outcome": True},
                    {"label": "Value two", "outcome": True},
                ],
            },
        ),
    ],
)
@pytest.mark.parametrize("valid_citation", [True, False])
def test_optional_enrichment_does_not_override_source_checks(
    optional_part, bad_data, valid_citation
):
    excerpt = Excerpt(
        id=uuid4(),
        file_id=uuid4(),
        path="queue.py",
        language="python",
        start_line=10,
        end_line=10,
        symbol="is_ready",
        text="return pending == 0",
        score=1,
    )
    claim = "The queue is ready only when no work is pending."

    def reply(_instructions, payload):
        citation = payload["evidence"][0]["id"] if valid_citation else "excerpt-999"
        return {
            "insufficient_evidence": False,
            "claims": [{"text": claim, "support": "direct", "citation_ids": [citation]}],
            "visual": {optional_part: bad_data},
        }

    answer = answer_question(
        "When is this queue ready?",
        [excerpt],
        SimpleNamespace(generate_structured=reply),
        director=True,
        prediction_pilot=True,
    )
    assert answer.visual is None
    if valid_citation:
        assert answer.mode == "generated"
        assert answer.claims[0].text == claim
        assert answer.citations[0].id == excerpt.id
        assert answer.diagnostics["discarded_visual_parts"] == 1
    else:
        assert answer.mode == "extractive"
        assert all(item.text != claim for item in answer.claims)
        assert claim not in answer.answer
