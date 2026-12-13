from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.retrieval.answers import answer_question
from app.retrieval.question_parts import (
    CONTEXT_CHARACTERS,
    cover_question_parts,
    excerpt_context_size,
    multipart_questions,
)
from app.retrieval.search import Excerpt


def test_split_independent_questions_without_breaking_code_or_instructions():
    assert multipart_questions(
        "When does the `value ? fallback : result` branch run? "
        "When does the export picker mark the checkbox checked? Cite the code."
    ) == [
        "When does the `value ? fallback : result` branch run?",
        "When does the export picker mark the checkbox checked?",
    ]
    assert (
        multipart_questions("What happens to the filtered list after a selection? Cite lines.")
        == []
    )
    assert (
        len(
            multipart_questions(
                "How does the records list filter? When does the popup become visible? "
                "Where is the data export written? What keeps duplicate items out?"
            )
        )
        == 3
    )


def _excerpt(path, line, score):
    return Excerpt(
        id=uuid4(),
        file_id=uuid4(),
        path=path,
        language="tsx",
        start_line=line,
        end_line=line,
        symbol=None,
        text="example evidence",
        score=score,
    )


def test_coverage_reserves_evidence_for_both_parts_and_deduplicates():
    table = [_excerpt("table.tsx", i, 1) for i in range(1, 9)]
    noise = _excerpt("classes.tsx", 1, 0.1)
    checkbox = _excerpt("picker.tsx", 2, 4)
    actual = cover_question_parts(table, [table, [noise, checkbox, checkbox]])
    assert actual[:2] == [table[0], checkbox]
    assert actual.count(checkbox) == 1 and len(actual) == 8
    assert cover_question_parts(table, [table, []]) == table


def test_each_part_can_keep_small_decisive_excerpt_within_prompt_budget():
    table_one = _excerpt("table.tsx", 1, 4).model_copy(update={"text": "t" * 1900})
    table_two = _excerpt("table.tsx", 2, 3).model_copy(update={"text": "t" * 2100})
    picker_ui = _excerpt("picker.tsx", 100, 5).model_copy(update={"text": "p" * 2200})
    noisy_picker = _excerpt("picker.tsx", 50, 4).model_copy(update={"text": "p" * 2800})
    predicate = _excerpt("picker.tsx", 24, 3).model_copy(update={"text": "p" * 1100})
    actual = cover_question_parts(
        [table_one, table_two, picker_ui, noisy_picker],
        [[table_one, table_two], [picker_ui, noisy_picker, predicate]],
    )
    assert actual[:4] == [table_one, picker_ui, table_two, predicate]
    assert sum(excerpt_context_size(item) for item in actual[:4]) <= CONTEXT_CHARACTERS


@pytest.mark.parametrize("label", ["S2", "S99", "s2"])
def test_multipart_citation_labels_resolve_only_inside_the_current_evidence(label):
    a, b = _excerpt("a.py", 1, 1), _excerpt("b.py", 2, 1)

    def reply(instructions, payload):
        assert "short evidence labels" in instructions
        assert [item["id"] for item in payload["evidence"]] == ["S1", "S2"]
        return {
            "insufficient_evidence": False,
            "claims": [{"text": "A supported answer.", "citation_ids": [label]}],
        }

    result = answer_question(
        "Two questions?",
        [a, b],
        SimpleNamespace(generate_structured=reply),
        version_id=uuid4(),
        diagnostics={"question_parts": 2},
    )
    if label == "S2":
        assert result.mode == "generated"
        assert result.citations == [b]
        assert result.claims[0].citation_ids == [b.id]
    else:
        assert result.mode == "extractive"
        assert not result.claims
