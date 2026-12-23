from app.learning.contextual import CONCEPT_GUIDANCE, _offline_reflection
from app.learning.offline_guidance import (
    DEPTH_EXAMPLES,
    GUIDANCE,
    offline_example,
    offline_guidance,
)
from app.learning.taxonomy import TAXONOMY


def test_guidance_covers_indexed_concepts_at_each_depth():
    assert set(GUIDANCE) == {topic.id for topic in TAXONOMY} == set(CONCEPT_GUIDANCE)
    for topic in TAXONOMY:
        description = CONCEPT_GUIDANCE[topic.id][0]
        guidance = [
            offline_guidance(topic.id, depth, description)
            for depth in ("simple", "detailed", "technical")
        ]
        assert len({item["explanation"] for item in guidance}) == 3
        for item in guidance:
            assert item["explanation"].strip()
            assert all(text.strip() for text in item["misconceptions"])
            assert all(text.strip() for text in item["tradeoffs"])
            assert item["misconceptions"] and item["tradeoffs"]


def test_unknown_concept_and_depth_fail_back_to_provided_description():
    assert offline_guidance("unknown", "technical", "General definition") == {
        "explanation": "General definition",
        "misconceptions": [],
        "tradeoffs": [],
    }
    assert offline_guidance("functions", "unknown", "Fallback")["explanation"] == "Fallback"


def test_offline_reflection_varies_by_depth_and_cites_location():
    outputs = [
        _offline_reflection("Functions", "src/app.py", 12, depth)
        for depth in ("simple", "detailed", "technical")
    ]
    assert len({item[0] for item in outputs}) == 3
    assert len({item[1] for item in outputs}) == 3
    assert len({tuple(item[2]) for item in outputs}) == 3
    for prompt, hint, criteria in outputs:
        assert "src/app.py:12" in prompt
        assert hint.strip()
        assert len(criteria) == 2


def test_offline_example_covers_indexed_concepts_at_each_depth():
    assert set(DEPTH_EXAMPLES) == {topic.id for topic in TAXONOMY} == set(CONCEPT_GUIDANCE)
    for topic in TAXONOMY:
        simple_example = CONCEPT_GUIDANCE[topic.id][1]
        examples = [
            offline_example(topic.id, depth, simple_example)
            for depth in ("simple", "detailed", "technical")
        ]
        assert len(set(examples)) == 3
        assert all(item.strip() for item in examples)
    assert offline_example("unknown", "technical", "Fallback") == "Fallback"
    assert offline_example("functions", "unknown", "Fallback") == "Fallback"
