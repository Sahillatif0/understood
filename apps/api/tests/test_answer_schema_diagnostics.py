"""Malformed teaching answers identify schema fields without exposing provider text."""

import json
from types import SimpleNamespace
from uuid import UUID

from app.retrieval.answers import answer_question
from app.retrieval.search import Excerpt


def test_schema_diagnostics_redact_unknown_keys_and_values_and_keep_fallback():
    excerpt = Excerpt(
        id=UUID(int=1),
        file_id=UUID(int=2),
        path="demo.py",
        language="python",
        start_line=1,
        end_line=1,
        symbol=None,
        score=1,
        text="return True",
    )
    calls = []

    def respond(_instructions, payload):
        calls.append(payload)
        return {
            "insufficient_evidence": False,
            "claims": [
                {
                    "text": "A stated result.",
                    "citation_ids": ["PRIVATE-VALUE"],
                    "PRIVATE-NESTED-KEY": "PRIVATE-NESTED-VALUE",
                },
            ],
            "PRIVATE-TOP-LEVEL-KEY": "PRIVATE-TOP-LEVEL-VALUE",
        }

    answer = answer_question(
        "What returns?", [excerpt], SimpleNamespace(generate_structured=respond)
    )
    assert len(calls) == 2
    assert answer.diagnostics["repair_attempts"] == 1
    assert answer.diagnostics["repair_succeeded"] is False
    assert "PRIVATE-" not in json.dumps(calls[1])
    assert answer.mode == "extractive" and answer.insufficient_evidence
    assert answer.citations[0].id == excerpt.id
    assert answer.diagnostics["validation"] == "schema_invalid"
    issues = answer.diagnostics["schema_issues"]
    assert {"path": "claims.[].citation_ids.[]", "type": "uuid_parsing"} in issues
    assert {"path": "claims.[].*", "type": "extra_forbidden"} in issues
    assert {"path": "*", "type": "extra_forbidden"} in issues
    assert "PRIVATE-" not in json.dumps(issues)
