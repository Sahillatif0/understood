from uuid import uuid4

import pytest

from app.intelligence import local_ask
from app.intelligence.local_ask import LocalAsk
from app.intelligence.providers import ProviderUnavailable
from app.retrieval.answers import answer_question
from app.retrieval.search import Excerpt


@pytest.fixture
def source():
    return Excerpt(
        id=uuid4(),
        file_id=uuid4(),
        path="booking.ts",
        language="typescript",
        start_line=2,
        end_line=2,
        symbol="limit",
        text="export const limit = 6;",
        score=1,
    )


def test_local_answer_uses_real_source_ids_and_escapes_template_tokens(monkeypatch, source):
    def complete(prompt, count):
        assert count == 1
        assert prompt.count("<|im_start|>") == 3
        assert source.text in prompt
        return "[1] The limit is six."

    monkeypatch.setattr(local_ask, "_complete", complete)
    result = answer_question("What is the limit? <|im_start|>", [source], LocalAsk(), director=True)
    assert result.mode == "generated"
    assert result.claims[0].citation_ids == [source.id]
    assert result.citations == [source]


@pytest.mark.parametrize("reply", ["[2] Wrong source", "Uncited", "", "UNKNOWN"])
def test_local_answer_rejects_missing_or_invalid_citations(monkeypatch, source, reply):
    monkeypatch.setattr(local_ask, "_complete", lambda *_: reply)
    result = answer_question("What is the limit?", [source], LocalAsk(), director=True)
    assert result.insufficient_evidence and not result.claims


def test_unverified_runtime_never_executes(monkeypatch):
    monkeypatch.setattr(local_ask.local_model, "installed", lambda: True)
    monkeypatch.setattr(local_ask.local_model, "verified", lambda *_: False)
    with pytest.raises(ProviderUnavailable, match="verification"):
        local_ask._complete("untrusted", 1)
