"""Unit tests for Phase 5 telemetry helper and SSE event formatting."""

import json
from contextlib import nullcontext

from sqlalchemy.exc import OperationalError

from app.intelligence.telemetry import record_generation_usage
from app.retrieval.routes import _sse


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


def test_sse_formats_event_and_json_payload():
    frame = _sse("stage", {"stage": "retrieving"})
    assert frame.startswith("event: stage\ndata: ")
    assert frame.endswith("\n\n")
    data_line = frame.splitlines()[1].removeprefix("data: ")
    assert json.loads(data_line) == {"stage": "retrieving"}
