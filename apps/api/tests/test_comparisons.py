from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.retrieval.answers import answer_question
from app.retrieval.comparisons import ExampleComparison, predicates
from app.retrieval.search import Excerpt

NORMALIZED = """function isAllowed(option, allowed) {
  const code = option.code.toLowerCase().replace(/[^a-z0-9]/g, "");
  return allowed.some(entry => {
    const saved = String(entry.value).toLowerCase().replace(/[^a-z0-9]/g, "");
    return code === saved;
  });
}"""


def excerpt(text, language="typescript"):
    return Excerpt(
        id=uuid4(),
        file_id=uuid4(),
        path="options.ts",
        language=language,
        start_line=20,
        end_line=19 + len(text.splitlines()),
        symbol="isAllowed",
        text=text,
        score=1.0,
    )


@pytest.mark.parametrize(
    ("left", "right", "verdict"),
    [("SKU-12B", "SKU-12", "No, they do not match"), ("sku 12b", "SKU-12B", "Yes, they match")],
)
def test_supported_predicate_computes_normalized_examples(left, right, verdict):
    result = predicates([{"id": "S1"}], {"S1": excerpt(NORMALIZED)})
    p = result["P1"]
    assert (p.line, p.operator, p.left, p.right) == (
        24,
        "equals",
        ("lowercase", "strip"),
        ("lowercase", "strip"),
    )
    example = ExampleComparison(candidate="P1", part=1, left=left, right=right)
    assert p.explain(example, f"Does {left} match saved {right}?").startswith(verdict)
    assert p.explain(example, "Does this other value match?") is None


@pytest.mark.parametrize(
    "code",
    [
        "// return row.code === entry.value",
        'const sample = "row.code === entry.value";',
        "return row.code == entry.value;",
        "return row.code.includes(entry.value);",  # could be an array
        "return row?.code === entry.value;",
        "return row.code.replace(/[^A-Z]/g, '') === entry.value;",
        "let normalized = row.code.toLowerCase(); normalized = other(); "
        "return normalized === entry.value;",
    ],
)
def test_unsupported_or_noncode_comparisons_are_not_offered(code):
    assert not predicates([{"id": "S1"}], {"S1": excerpt(code)})


def test_order_of_substring_operands_is_preserved():
    code = "return option.code.toLowerCase().includes(saved.code.toLowerCase());"
    p = predicates([{"id": "S1"}], {"S1": excerpt(code)})["P1"]
    direct = ExampleComparison(candidate="P1", part=1, left="AB-123", right="AB-12")
    reverse = direct.model_copy(update={"left": direct.right, "right": direct.left})
    q = "Does AB-123 contain AB-12?"
    assert p.explain(direct, q).startswith("Yes")
    assert p.explain(reverse, q).startswith("No")
    assert p.explain(direct, "Does AB-123 contain AB-124?") is None


@pytest.mark.parametrize(("key", "expected"), [("P1", "generated"), ("P8", "generated")])
def test_ask_serves_calculation_not_wrong_model_verdict(key, expected):
    source = excerpt(NORMALIZED)

    def reply(_, payload):
        assert payload["string_predicates"][0]["evidence"] == "S1"
        return {
            "insufficient_evidence": False,
            "claims": [
                {
                    "text": "Yes, these identifiers are the same.",
                    "simple": "They match.",
                    "citation_ids": ["S1"],
                    "comparison": dict(candidate=key, part=1, left="SKU-12B", right="SKU-12"),
                },
                {"text": "The function uses the selected options.", "citation_ids": ["S1"]},
            ],
        }

    answer = answer_question(
        "Does item SKU-12B match saved SKU-12? What input controls the lookup?",
        [source],
        SimpleNamespace(generate_structured=reply),
        version_id=uuid4(),
        director=True,
        diagnostics={"question_parts": 2},
    )
    assert answer.mode == expected
    assert "Yes, these identifiers" not in answer.answer
    assert all(claim.simple is None for claim in answer.claims)
    if key == "P1":
        assert "No, they do not match" in answer.answer
        assert answer.diagnostics["checked_comparisons"] == 1
        assert answer.citations == [source]
    else:
        assert answer.diagnostics["withheld_comparisons"] == 1
        assert answer.evidence_status == "partial"
        assert "No, they do not match" not in answer.answer
