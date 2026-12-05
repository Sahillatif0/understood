import json
from collections import Counter

from understoodbench import LABELS, Span, pack, score


def test_frozen_labels_have_disjoint_splits_and_negative_cases():
    config = json.loads(LABELS.read_text(encoding="utf-8"))
    tasks = config["tasks"]
    assert len({task["id"] for task in tasks}) == len(tasks) == 24
    assert Counter(task["split"] for task in tasks) == {"tune": 12, "held": 12}
    assert Counter(task["repo"] for task in tasks) == dict.fromkeys(config["repos"], 6)
    assert {"ambiguous", "insufficient"} <= {task["state"] for task in tasks}


def test_deduplication_saves_budget_without_changing_evidence():
    spans = [Span("after", "file.py", 1, 3), Span("after", "file.py", 2, 4)]
    sources = {("after", "file.py"): ["a", "b", "c", "d"]}
    plain, plain_cost = pack(spans, sources, 128)
    dedup, dedup_cost = pack(spans, sources, 128, dedup=True)
    expected = {"ranges": [["after", "file.py", 1, 4]], "state": "supported"}
    assert len(plain) == len(dedup) == 2
    assert dedup[-1].first == 4
    assert dedup_cost < plain_cost <= 128
    assert score(expected, dedup, [], dedup_cost, "supported")["line_recall"] == 1


def test_revision_and_provenance_are_part_of_the_score():
    task = {
        "ranges": [["before", "file.py", 1, 2, "func"]],
        "edges": [["calls", "handler", "func", "resolved"]],
        "state": "supported",
    }
    result = score(
        task,
        [Span("after", "file.py", 1, 2, "func")],
        [("calls", "handler", "func", "inferred")],
        128,
        "supported",
    )
    assert result["line_recall"] == result["symbol_recall"] == 0
    assert result["relationship_precision"] == result["relationship_recall"] == 0
