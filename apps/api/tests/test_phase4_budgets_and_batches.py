"""Unit tests for Phase 4 configurable UsageLimits ceilings and annotation batching."""

import pytest

from app.intelligence.generation import UsageLimits
from app.intelligence.project_knowledge import project_knowledge


def test_usage_limits_allows_larger_model_profiles():
    limits = UsageLimits(
        request_tokens=24000,
        annotation_completion_tokens=3000,
        walkthrough_completion_tokens=3500,
        annotation_batch_size=12,
    )
    assert limits.request_tokens == 24000
    assert limits.annotation_completion_tokens == 3000
    assert limits.walkthrough_completion_tokens == 3500
    assert limits.annotation_batch_size == 12


def test_project_knowledge_rejects_negative_batch():
    with pytest.raises(ValueError, match="non-negative"):
        project_knowledge(None, None, None, batch=-1)
