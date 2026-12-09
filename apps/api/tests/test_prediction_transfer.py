"""Offline transfer cases; these authored doubles do not grade any model."""

from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.retrieval.answers import answer_question
from app.retrieval.search import Excerpt


@pytest.mark.parametrize(
    ("path", "source", "question", "claim", "cases", "direct"),
    [
        (
            "shelf.ts",
            "return shelves.has(name) ? shelves.get(name) : { status: 404 }",
            "Does the lookup return a shelf entry for this name?",
            "A name in the shelf map returns its entry; an unknown name returns a 404 result.",
            ["A name in the map", "An unknown name"],
            True,
        ),
        (
            "job.py",
            'return "ready" if pending == 0 else "waiting"',
            "Does the job show as ready?",
            "The job is marked ready only when the pending count is zero.",
            ["No pending work", "One pending item"],
            True,
        ),
        (
            "amount.rs",
            "let total = rows.iter().map(|row| row.amount).sum::<u64>();",
            "Where does the total come from?",
            "The total sums the amount on each row.",
            None,
            True,
        ),
        (
            "new_config.py",
            "BATCH_SIZE = 20",
            "What is the new batch limit?",
            "The new configuration sets the batch size to 20.",
            None,
            True,
        ),
        (
            "send.py",
            "return provider.submit(message).accepted",
            "At what time did the latest message reach the inbox?",
            "The evidence does not establish the time of delivery.",
            ["Accepted", "Sent"],
            False,
        ),
    ],
)
def test_prediction_transfer_and_abstention(path, source, question, claim, cases, direct):
    evidence = Excerpt(
        id=uuid4(),
        file_id=uuid4(),
        path=path,
        language="source",
        symbol=None,
        start_line=1,
        end_line=1,
        text=source,
        score=1,
    )

    def reply(instructions, payload):
        assert "two contrasting sample cases" in instructions
        reference = payload["evidence"][0]["id"]
        return {
            "insufficient_evidence": False,
            "claims": [
                {
                    "text": claim,
                    "support": "direct" if direct else "unresolved",
                    "citation_ids": [reference] if direct else [],
                }
            ],
            "visual": (
                {
                    "prediction": {
                        "title": "Predict the outcome",
                        "question": question,
                        "claim": 0,
                        "cases": [
                            {"label": cases[0], "outcome": True},
                            {"label": cases[1], "outcome": False},
                        ],
                    }
                }
                if cases
                else None
            ),
        }

    provider = SimpleNamespace(generate_structured=reply)
    answer = answer_question(question, [evidence], provider, director=True, prediction_pilot=True)
    if not direct:
        assert answer.insufficient_evidence and answer.claims == []
        assert answer.visual is None
    else:
        assert answer.mode == "generated" and answer.claims[0].text == claim
        assert answer.citations[0].id == evidence.id
        if cases:
            assert answer.visual["prediction"]["claim"] == 0
            assert [case["label"] for case in answer.visual["prediction"]["cases"]] == cases
        else:
            assert answer.visual is None
