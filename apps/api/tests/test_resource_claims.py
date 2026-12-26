from types import SimpleNamespace

import pytest

from app.retrieval.claim_checks import conflicts


@pytest.mark.parametrize(
    ("text", "source"),
    [
        ("Starts a scheduler.", "scheduler.stop()"),
        ("It launches a worker.", "await stopWorker()"),
        ("The function stops the server.", "return start_server()"),
        ("This creates a file.", "fs.deleteFile(path)"),
        ("Deletes the database.", "db.create_database(name)"),
    ],
)
def test_opposite_action_cannot_support_a_direct_claim(text, source):
    evidence = {"a": SimpleNamespace(text=source)}
    claim = SimpleNamespace(text=text, simple=None, support="direct", citation_ids=["a"])
    assert conflicts(claim, evidence)
    claim.text, claim.simple = "Manages a resource.", text
    assert conflicts(claim, evidence)
    claim.support = "inferred"
    assert not conflicts(claim, evidence)


@pytest.mark.parametrize(
    "source",
    [
        "scheduler.start()",
        "scheduler.stop()\nstartScheduler()",
        "const scheduler = startScheduler();\nscheduler.stop();",
        "scheduler = await start_scheduler()\nscheduler.stop()",
        "scheduler = get_scheduler()\nworker.stop()",
        "# scheduler.stop()\nreturn scheduler",
        "logger.info('scheduler.stop()')",
    ],
)
def test_mixed_or_unrelated_actions_do_not_prove_a_contradiction(source):
    claim = SimpleNamespace(
        text="Starts a scheduler.", simple=None, support="direct", citation_ids=["a"]
    )
    assert not conflicts(claim, {"a": SimpleNamespace(text=source)})
