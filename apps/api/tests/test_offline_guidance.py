from app.learning.contextual import CONCEPT_GUIDANCE
from app.learning.offline_guidance import GUIDANCE, offline_guidance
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
