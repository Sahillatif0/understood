import json
from copy import deepcopy
from uuid import UUID

import pytest

from app.intelligence.providers import (
    OpenAICompatible,
    ProviderSettings,
    ProviderUnavailable,
    remote_source_allowed,
)
from app.retrieval.compact_teaching import (
    PROMPT,
    CompactTeaching,
    compact_schema,
    normalize_compact,
)
from app.retrieval.plain_teaching import (
    CITATION_PROMPT,
    CITATION_SCHEMA,
    EXAMPLE,
    PLAIN_PROMPT,
    PlainCompactTeaching,
    extract_lesson_object,
)

EVIDENCE = [
    {"id": "f4187861-7b16-4bfe-9093-96096b7b0010", "text": "return stock.filter(available)"},
    {"id": "f4187861-7b16-4bfe-9093-96096b7b0020", "text": "const stock = [red, blue]"},
]


@pytest.fixture
def compact():
    return {
        "facts": [
            {
                "plain": "Start with the items on the shelf.",
                "detail": None,
                "refs": [2],
                "basis": "direct",
            },
            {
                "plain": "Only available items appear.",
                "detail": "The function returns stock.filter(available).",
                "refs": [1],
                "basis": "direct",
            },
        ],
        "technique": "decision",
        "analogy": "Imagine a display that puts out only the things you can borrow.",
        "experiment": "filter",
        "limitation": "This source does not show a live inventory.",
    }


def test_groq_schema_uses_only_closed_required_objects_and_nullable_union():
    def walk(schema):
        if "anyOf" in schema:
            assert set(schema) == {"anyOf"}
            assert schema["anyOf"][-1] == {"type": "null"}
            for option in schema["anyOf"]:
                walk(option)
        elif schema["type"] == "object":
            assert schema["additionalProperties"] is False
            assert set(schema["required"]) == set(schema["properties"])
            for prop in schema["properties"].values():
                walk(prop)
        elif schema["type"] == "array":
            assert set(schema) == {"type", "items"}
            walk(schema["items"])
        else:
            assert schema["type"] in {"string", "integer", "null"}
            assert set(schema) <= {"type", "enum"}

    walk(compact_schema())


def test_compact_lesson_preserves_shared_facts_depth_citations_and_catalog(compact):
    normalized = normalize_compact(compact, EVIDENCE)
    assert [block.kind for block in normalized.teaching] == ["decision", "analogy", "experiment"]
    assert normalized.teaching[0].claim_indices == [0, 1]
    assert normalized.teaching[1].claim_indices == [0, 1]
    assert normalized.teaching[2].scene == "filter"
    assert normalized.claims[0].text == compact["facts"][0]["plain"]
    assert normalized.claims[0].simple is None
    assert normalized.claims[1].simple == compact["facts"][1]["plain"]
    assert normalized.claims[1].text == compact["facts"][1]["detail"]
    assert normalized.claims[1].citation_ids == [UUID(EVIDENCE[0]["id"])]
    assert normalized.claims[0].citation_ids == [UUID(EVIDENCE[1]["id"])]
    assert normalized.limitation == compact["limitation"]


@pytest.mark.parametrize(
    "path",
    [
        ("facts",),
        ("technique",),
        ("analogy",),
        ("experiment",),
        ("limitation",),
        ("facts", 0, "plain"),
        ("facts", 0, "detail"),
        ("facts", 0, "refs"),
        ("facts", 0, "basis"),
    ],
)
def test_compact_contract_rejects_missing_required_fields(compact, path):
    raw = deepcopy(compact)
    parent = raw
    for part in path[:-1]:
        parent = parent[part]
    del parent[path[-1]]

    with pytest.raises(ValueError):
        normalize_compact(raw, EVIDENCE)


@pytest.mark.parametrize("alias", ["steps", "source", "invented"])
def test_compact_contract_rejects_alternate_or_invented_field_names(compact, alias):
    raw = deepcopy(compact)
    if alias == "steps":
        raw[alias] = raw.pop("facts")
    elif alias == "source":
        raw["facts"][0][alias] = raw["facts"][0].pop("refs")
    else:
        raw[alias] = "unexpected"

    with pytest.raises(ValueError):
        normalize_compact(raw, EVIDENCE)


@pytest.mark.parametrize("refs", [[], [0], [3], [1, 1], ["1"], [True]])
def test_unsupported_positive_claim_or_bad_source_reference_is_rejected(compact, refs):
    compact["facts"][0]["refs"] = refs
    with pytest.raises(ValueError):
        normalize_compact(compact, EVIDENCE)


def test_unknown_behavior_may_be_stated_without_positive_claims(compact):
    limited = {
        "facts": [],
        "technique": None,
        "analogy": None,
        "experiment": None,
        "limitation": "No deployed inventory was observed.",
    }
    assert normalize_compact(limited, EVIDENCE).insufficient_evidence
    with pytest.raises(ValueError):
        normalize_compact(limited | {"experiment": "filter"}, EVIDENCE)
    bad = deepcopy(compact)
    bad["facts"][0]["basis"] = "unresolved"
    with pytest.raises(ValueError):
        normalize_compact(bad, EVIDENCE)
    with pytest.raises(ValueError):
        normalize_compact(compact | {"experiment": "execute()"}, EVIDENCE)


@pytest.fixture
def groq():
    return OpenAICompatible(
        ProviderSettings(
            _env_file=None,
            model_base_url="https://api.groq.com/openai/v1",
            chat_model="openai/gpt-oss-120b",
            allow_source_sharing=True,
        )
    )


def test_ordinary_completion_labels_evidence_and_recovers_presentation(monkeypatch, compact, groq):
    payload = {"question": "What shows up?", "evidence": EVIDENCE}
    wires = []

    def response(path, body):
        assert path == "chat/completions"
        wires.append(body)
        if "response_format" in body:
            text = json.dumps(compact)
        else:
            ordinary = deepcopy(compact)
            for fact in ordinary["facts"]:
                fact["refs"] = [f"excerpt-{index}" for index in fact["refs"]]
            text = (
                "Here is the lesson:\n```json\n"
                + json.dumps(
                    ordinary
                    | {"experiment": {"code": "no"}, "technique": "arbitrary", "analogy": "x" * 351}
                )
                + "\n```"
            )
        return {
            "usage": {"completion_tokens": 10},
            "choices": [{"message": {"content": text}, "finish_reason": "stop"}],
        }

    monkeypatch.setattr(groq, "_post", response)
    strict = CompactTeaching(groq).generate_structured("", payload)
    adapter = PlainCompactTeaching(groq)
    plain = adapter.generate_structured("", payload)
    assert wires[0]["response_format"]["json_schema"]["strict"]
    assert "response_format" not in wires[1]
    assert wires[0]["messages"][0]["content"] == PROMPT
    assert wires[1]["messages"][0]["content"] == CITATION_PROMPT
    assert json.dumps(CITATION_SCHEMA, separators=(",", ":")) in CITATION_PROMPT
    wire = json.loads(wires[1]["messages"][1]["content"])
    assert wire["question"] == payload["question"]
    assert wire["allowed_citation_keys"] == ["excerpt-1", "excerpt-2"]
    assert wire["evidence"] == [
        {"citation_key": "excerpt-1", "text": EVIDENCE[0]["text"]},
        {"citation_key": "excerpt-2", "text": EVIDENCE[1]["text"]},
    ]
    assert payload["evidence"] == EVIDENCE
    assert wires[1]["max_completion_tokens"] == 3072 and wires[1]["reasoning_effort"] == "low"
    assert strict["claims"] == plain["claims"]
    assert strict["limitation"] == plain["limitation"]
    assert [block["kind"] for block in plain["teaching"]] == ["annotated_source"]
    assert adapter.last_diagnostics["discarded_presentation"] == [
        "technique",
        "analogy",
        "experiment",
    ]
    assert adapter.last_usage == {"completion_tokens": 10}


def test_plain_prompt_example_and_schema_match_contract():
    from app.retrieval.compact_teaching import CompactLesson

    assert CompactLesson.model_validate(extract_lesson_object(json.dumps(EXAMPLE)))
    assert json.dumps(compact_schema(), separators=(",", ":")) in PLAIN_PROMPT
    assert "preserve conditions and exceptions" in PLAIN_PROMPT


@pytest.mark.parametrize(
    "text",
    [
        "[]",
        "{}\n{}",
        '[{"x": 1}]',
        '{"x": 1, "x": 3}',
        '{"x": Infinity}',
        "{",
        "x" * 33_000 + "{}",
    ],
)
def test_plain_parser_rejects_ambiguous_invalid_or_unbounded_output(text):
    with pytest.raises(ValueError):
        extract_lesson_object(text)


@pytest.mark.parametrize("finish", ["length", "content_filter", None])
def test_plain_completion_requires_successful_finish(monkeypatch, groq, finish):
    monkeypatch.setattr(
        groq,
        "_post",
        lambda *_: {
            "choices": [{"message": {"content": "{}"}, "finish_reason": finish}],
        },
    )
    with pytest.raises(ProviderUnavailable):
        PlainCompactTeaching(groq).generate_structured("", {"evidence": EVIDENCE})


def test_plain_completion_preserves_transport_sharing_gate(monkeypatch, groq):
    from app.intelligence import providers

    def forbidden_client(**_kwargs):
        pytest.fail("A denied request reached the transport.")

    monkeypatch.setattr(providers.httpx, "Client", forbidden_client)
    previous = remote_source_allowed.set(False)
    try:
        with pytest.raises(ProviderUnavailable, match="sharing is disabled"):
            PlainCompactTeaching(groq).generate_structured("", {"evidence": EVIDENCE})
    finally:
        remote_source_allowed.reset(previous)


@pytest.mark.parametrize(
    "refs", [[], [70], ["70"], ["1"], [True], [{}], ["excerpt-3"], ["excerpt-1", "excerpt-1"]]
)
def test_ordinary_completion_preserves_the_citation_boundary(monkeypatch, compact, groq, refs):
    compact["facts"][0]["refs"] = refs
    compact["facts"][1]["refs"] = ["excerpt-1"]
    monkeypatch.setattr(groq, "generate_plain_completion", lambda *_a, **_kw: json.dumps(compact))
    with pytest.raises(ValueError):
        PlainCompactTeaching(groq).generate_structured("", {"evidence": EVIDENCE})


def test_ordinary_keeps_both_citations_for_a_fact_spanning_excerpts(monkeypatch, compact, groq):
    compact["facts"][0]["refs"] = ["excerpt-2", "excerpt-1"]
    compact["facts"][1]["refs"] = ["excerpt-1"]

    def complete(system, _payload, **_options):
        assert "Check every clause in both plain and detail" in system
        assert "data declaration" in system
        return json.dumps(compact)

    monkeypatch.setattr(groq, "generate_plain_completion", complete)
    result = PlainCompactTeaching(groq).generate_structured("", {"evidence": EVIDENCE})
    assert result["claims"][0]["citation_ids"] == [EVIDENCE[1]["id"], EVIDENCE[0]["id"]]
