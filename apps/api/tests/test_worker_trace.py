from uuid import UUID

import pytest

from app.intelligence.capability_map import python_entries
from app.intelligence.worker_trace import attach_worker_traces

API = """from flask import Flask, jsonify
from myapp.tasks import add as run
app = Flask(__name__)

@app.post('/work')
def schedule():
    task = run.delay(1, 2)
    return jsonify({'job': task.id}), 202
"""
WORKER = """from celery import Celery
app = Celery(__name__)

@app.task(name='sum-work')
def add(a, b):
    return True
"""


def _map(api, extra=None):
    sources = {"myapp/api.py": api, "myapp/tasks.py": WORKER, **(extra or {})}
    version = UUID(int=1)
    entries = [e for path, source in sources.items() for e in python_entries(version, path, source)]
    attach_worker_traces(entries, sources)
    return entries


def test_links_the_registered_worker_and_distinguishes_api_response_from_worker_return():
    api, task = [e for e in _map(API) if e["surface"] in {"api", "worker"}]
    assert api["traces"] == task["traces"]
    [trace] = task["traces"]
    steps = trace["steps"]
    assert [(step["label"], step["path"], step["line"]) for step in steps] == [
        ("API entry", "myapp/api.py", 5),
        ("Queue handoff", "myapp/api.py", 7),
        ("Immediate API response", "myapp/api.py", 8),
        ("Worker handler", "myapp/tasks.py", 5),
        ("Worker return", "myapp/tasks.py", 6),
    ]
    assert "job" in steps[2]["detail"] and "True" in steps[-1]["detail"]


@pytest.mark.parametrize(
    "api, extra",
    [
        (API.replace("schedule()", "schedule(run)"), {}),
        (API.replace("app = Flask", "run = mock\napp = Flask"), {}),
        (API.replace("myapp.tasks", "other.tasks"), {}),
        (API, {"myapp/tasks/__init__.py": WORKER}),
    ],
)
def test_abstains_when_the_import_or_binding_cannot_be_established(api, extra):
    assert not any(e.get("traces") for e in _map(api, extra))


def test_observes_a_sibling_result_reader_without_connecting_an_impostor():
    api = (
        "from celery.result import AsyncResult\n"
        + API
        + """
@app.get('/work/<job>')
def result(job):
    outcome = AsyncResult(job)
    payload = {'state': outcome.status, 'answer': outcome.result}
    return jsonify(payload)
"""
    )
    task = next(e for e in _map(api) if e["surface"] == "worker")
    assert task["traces"][0]["steps"][-1]["label"] == "Look up the result"
    for changed in (
        api.replace("AsyncResult(job)", "AsyncResult(fixed_id)"),
        api.replace("from celery.result", "from unrelated"),
        api.replace("/work/<job>", "/other/<job>"),
    ):
        task = next(e for e in _map(changed) if e["surface"] == "worker")
        assert task["traces"][0]["steps"][-1]["label"] == "Worker return"


def test_prediction_requires_the_builtin_conversion_inside_the_queue_call():
    api = API.replace("schedule()", "schedule(value)").replace(
        "run.delay(1, 2)", "run.delay(int(value))"
    )
    for code, expected in (
        (api, True),
        (api.replace("schedule(value)", "schedule(value, int)"), False),
        ("from helpers import convert as int\n" + api, False),
    ):
        task = next(e for e in _map(code) if e["surface"] == "worker")
        assert bool(task["traces"][0].get("predict_conversion")) is expected
