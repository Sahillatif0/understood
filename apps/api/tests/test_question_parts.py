from uuid import uuid4

from app.retrieval.question_parts import cover_question_parts, multipart_questions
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
