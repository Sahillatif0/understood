"""Practice intent changes one opt-in request, not the provider budget."""

from types import SimpleNamespace
from uuid import UUID

import pytest

from app.retrieval.answers import answer_question
from app.retrieval.search import Excerpt


@pytest.mark.parametrize(
    ("pilot", "requested", "status", "selected"),
    [
        (False, False, None, "present"),
        (False, True, None, "present"),
        (True, False, "accepted", "present"),
        (True, True, "accepted", "present"),
        (True, True, "rejected", "bad"),
        (True, True, "not_returned", "missing"),
    ],
)
def test_explicit_practice_stays_within_one_grounded_answer(pilot, requested, status, selected):
    result = Excerpt(
        id=UUID(int=1),
        file_id=UUID(int=2),
        path="download.py",
        language="python",
        start_line=1,
        end_line=1,
        symbol=None,
        score=1,
        text="return 200 if job.state == 'finished' else 409",
    )
    calls = []

    def respond(instructions, payload):
        calls.append(payload)
        assert ("The learner explicitly requested practice" in instructions) == (
            pilot and requested
        )
        assert ("two contrasting sample cases" in instructions) == pilot
        claim = {
            "text": "Download returns 200 only when the job is finished.",
            "support": "direct",
            "citation_ids": [str(result.id)],
        }
        body = {"insufficient_evidence": False, "claims": [claim]}
        if selected != "missing":
            body["visual"] = {
                "prediction": {
                    "title": "Ready to download",
                    "question": "Can you download the file?",
                    "claim": 7 if selected == "bad" else 0,
                    "cases": [
                        {"label": "Finished", "outcome": True},
                        {"label": "Pending", "outcome": False},
                    ],
                }
            }
        return body

    answer = answer_question(
        "When can I download this export?",
        [result],
        SimpleNamespace(generate_structured=respond),
        director=True,
        prediction_pilot=pilot,
        practice_requested=requested,
    )
    assert len(calls) == 1
    assert set(calls[0]) == {"question", "evidence"}
    assert answer.mode == "generated" and answer.citations[0].id == result.id
    assert answer.diagnostics.get("prediction_status") == status
    assert bool(answer.visual) == (status == "accepted")


def test_explicit_practice_abstains_without_a_grounded_decision():
    result = Excerpt(
        id=UUID(int=3),
        file_id=UUID(int=4),
        path="send.py",
        language="python",
        start_line=1,
        end_line=1,
        symbol=None,
        score=1,
        text="return provider.submit(message).accepted",
    )
    calls = []

    def respond(instructions, payload):
        calls.append(payload)
        assert "leave the prediction out" in instructions
        return {
            "insufficient_evidence": True,
            "claims": [],
            "limitation": "Submission acceptance does not establish inbox delivery.",
        }

    answer = answer_question(
        "Did this message reach its inbox? Give me a prediction exercise.",
        [result],
        SimpleNamespace(generate_structured=respond),
        director=True,
        prediction_pilot=True,
        practice_requested=True,
    )
    assert len(calls) == 1
    assert answer.insufficient_evidence and not answer.visual
