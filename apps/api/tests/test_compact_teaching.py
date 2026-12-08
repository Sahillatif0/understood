from copy import deepcopy
from uuid import UUID

import pytest

from app.retrieval.compact_teaching import compact_schema, normalize_compact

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
