"""Unit tests for Phase 5 telemetry helper and SSE event formatting."""

import json
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

from sqlalchemy.exc import OperationalError

from app.experience.models import Briefing
from app.intelligence.models import GenerationUsage
from app.intelligence.providers import ProviderSettings
from app.intelligence.telemetry import record_generation_usage
from app.retrieval import routes
from app.retrieval.answers import Claim
from app.retrieval.routes import _sse
from app.retrieval.search import Excerpt


class RecordingDB:
    def __init__(self, *, fail: bool = False):
        self.rows = []
        self.fail = fail

    def begin_nested(self):
        return nullcontext()

    def add(self, row):
        self.rows.append(row)

    def flush(self):
        if self.fail:
            raise OperationalError("stmt", {}, Exception("db down"))


def test_record_generation_usage_records_safe_metadata():
    db = RecordingDB()
    ok = record_generation_usage(
        db,
        task_type="question",
        provider="chat_completions",
        model="gpt-test",
        status="generated",
        usage={"input_tokens": 100, "output_tokens": 50, "total_tokens": 150, "retry_count": 1},
        repair_attempts=1,
        error_code=None,
    )
    assert ok is True
    assert len(db.rows) == 1
    row = db.rows[0]
    assert row.task_type == "question"
    assert row.input_tokens == 100
    assert row.retry_count == 1
    assert row.repair_attempts == 1


def test_record_generation_usage_swallows_db_errors():
    db = RecordingDB(fail=True)
    ok = record_generation_usage(
        db,
        task_type="question",
        provider="chat_completions",
        model="gpt-test",
        status="failed",
    )
    assert ok is False


def test_directed_question_cache_hit_records_usage_without_replaying_tokens(monkeypatch):
    class CacheDB(RecordingDB):
        def get_bind(self):
            return SimpleNamespace(dialect=SimpleNamespace(name="sqlite"))

        def get(self, model, key):
            assert model is Briefing
            return next(
                (r for r in self.rows if isinstance(r, Briefing) and (r.version_id, r.key) == key),
                None,
            )

    db = CacheDB()
    repo_id, version_id = uuid4(), uuid4()
    excerpt = Excerpt(
        id=uuid4(),
        file_id=uuid4(),
        path="main.py",
        language="python",
        start_line=1,
        end_line=1,
        symbol=None,
        text="count = 1",
        score=1.0,
    )
    generated = routes.Answer(
        mode="generated",
        answer="The count starts at one.",
        citations=[excerpt],
        claims=[Claim(text="The count starts at one.", citation_ids=[excerpt.id])],
        diagnostics={
            "usage": {"prompt_tokens": 12, "completion_tokens": 3, "total_tokens": 15},
            "repair_attempts": 1,
        },
    )
    settings = ProviderSettings(
        _env_file=None, v3_generation_provider="chat_completions", chat_model="offline-test"
    )
    monkeypatch.setattr(routes, "get_version", lambda *_: None)
    monkeypatch.setattr(routes, "resolved_provider_settings", lambda: settings)
    monkeypatch.setattr(
        routes, "search", lambda *a, **kw: routes.SearchResult(mode="keyword", results=[excerpt])
    )
    generator = Mock(return_value=None)
    generate = Mock(return_value=generated)
    monkeypatch.setattr(routes, "configured_v3_generator", generator)
    monkeypatch.setattr(routes, "answer_question", generate)
    request = routes.QuestionRequest(question="What is the initial count?", director=True)
    first = routes.ask_source(db, repo_id, version_id, request)
    cached = routes.ask_source(db, repo_id, version_id, request)

    generator.assert_called_once()
    generate.assert_called_once()
    assert not first.cached and cached.cached and cached.answer == first.answer
    assert cached.diagnostics["generation_attempts"] == 0
    assert "usage" not in cached.diagnostics
    miss, hit = [row for row in db.rows if isinstance(row, GenerationUsage)]
    assert not miss.cache_hit and hit.cache_hit
    assert (miss.input_tokens, miss.output_tokens, miss.total_tokens) == (12, 3, 15)
    assert (hit.input_tokens, hit.output_tokens, hit.total_tokens) == (None, None, None)
    assert (miss.repair_attempts, hit.repair_attempts) == (1, 0)
    assert (hit.repository_id, hit.version_id) == (repo_id, version_id)
    assert (hit.task_type, hit.status) == ("question", "generated")
    assert (hit.provider, hit.model) == ("chat_completions", "offline-test")


def test_sse_formats_event_and_json_payload():
    frame = _sse("stage", {"stage": "retrieving"})
    assert frame.startswith("event: stage\ndata: ")
    assert frame.endswith("\n\n")
    data_line = frame.splitlines()[1].removeprefix("data: ")
    assert json.loads(data_line) == {"stage": "retrieving"}
