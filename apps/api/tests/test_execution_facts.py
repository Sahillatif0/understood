"""Adversarial unit and integration tests for AST-grounded Python execution facts."""

from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, insert
from sqlalchemy.orm import Session

from app.learning import contextual
from app.learning.execution_facts import (
    CONCEPT_PATTERNS,
    SUPPORTED_PATTERNS,
    extract_execution_fact,
)
from app.learning.models import Concept, ConceptEvidence
from app.repositories.models import SourceFile


def test_supported_patterns_and_concept_alignment():
    assert set(SUPPORTED_PATTERNS) == {"comprehension_filter", "sum_return"}
    assert CONCEPT_PATTERNS["comprehensions"] == ("comprehension_filter",)
    assert CONCEPT_PATTERNS["functions"] == ("sum_return",)


def test_comprehension_filter_attribute_subscript_and_comparison():
    source = (
        "def active_users(users):\n"
        "    return [user for user in users if user.active]  # trailing comment\n"
    )
    fact = extract_execution_fact(
        source,
        path="src/users.py",
        concept_id="comprehensions",
        start_line=2,
        end_line=2,
        evidence_id="E123",
        focus_line=2,
    )
    assert fact is not None
    assert fact["kind"] == "comprehension_filter"
    assert fact["language"] == "python"
    assert fact["concept_id"] == "comprehensions"
    assert fact["evidence_id"] == "E123"
    assert fact["path"] == "src/users.py"
    assert fact["start_line"] == 2
    assert fact["end_line"] == 2
    assert fact["expression"] == "[user for user in users if user.active]"
    assert fact["enclosing_scope"] == "active_users"
    assert fact["data"] == {
        "collection": "users",
        "target": "user",
        "output_expression": "user",
        "output_access": {"kind": "name"},
        "predicate_expression": "user.active",
        "predicate_kind": "attribute",
        "access": {"kind": "attribute", "field": "active"},
        "negated": False,
        "operator": None,
        "literal_value": None,
    }
    assumption_ids = {item["id"] for item in fact["assumptions"]}
    assert {"pure_iterable", "standard_predicate", "no_side_effects"} <= assumption_ids

    # Negated subscript at module scope.
    sub_source = 'inactive = [row["id"] for row in rows if not row["enabled"]]\n'
    sub_fact = extract_execution_fact(
        sub_source,
        path="src/rows.py",
        concept_id="comprehensions",
        start_line=1,
        end_line=1,
    )
    assert sub_fact is not None
    assert sub_fact["enclosing_scope"] is None
    assert sub_fact["data"]["output_expression"] == 'row["id"]'
    assert sub_fact["data"]["output_access"] == {"kind": "subscript", "key": "id"}
    assert sub_fact["data"]["predicate_kind"] == "subscript"
    assert sub_fact["data"]["access"] == {"kind": "subscript", "key": "enabled"}
    assert sub_fact["data"]["negated"] is True

    # Comparison predicate.
    cmp_source = 'def paid(orders):\n    return [o for o in orders if o.status == "paid"]\n'
    cmp_fact = extract_execution_fact(
        cmp_source,
        path="src/orders.py",
        concept_id="comprehensions",
        start_line=2,
        end_line=2,
    )
    assert cmp_fact is not None
    assert cmp_fact["data"]["predicate_kind"] == "comparison"
    assert cmp_fact["data"]["operator"] == "=="
    assert cmp_fact["data"]["literal_value"] == "paid"


def test_sum_return_variants_and_docstring():
    source = (
        "def total_price(items):\n"
        '    """Return the total price of active items."""\n'
        '    return sum(item["price"] for item in items if item["active"])\n'
    )
    fact = extract_execution_fact(
        source,
        path="src/billing.py",
        concept_id="functions",
        start_line=3,
        end_line=3,
        evidence_id="E999",
    )
    assert fact is not None
    assert fact["kind"] == "sum_return"
    assert fact["concept_id"] == "functions"
    assert fact["evidence_id"] == "E999"
    assert fact["start_line"] == 3
    assert fact["end_line"] == 3
    assert fact["enclosing_scope"] == "total_price"
    assert fact["expression"] == 'return sum(item["price"] for item in items if item["active"])'
    assert fact["data"] == {
        "function_name": "total_price",
        "parameters": ["items"],
        "argument_expression": '(item["price"] for item in items if item["active"])',
        "start_value": 0,
        "iterable": "items",
        "target": "item",
        "value_expression": 'item["price"]',
        "predicate_expression": 'item["active"]',
        "access": {"kind": "subscript", "key": "price"},
    }
    assert any(item["id"] == "builtin_sum" for item in fact["assumptions"])
    assert any(item["id"] == "no_side_effects" for item in fact["assumptions"])

    # Direct iterable with explicit start keyword.
    direct = "def add_all(nums):\n    return sum(nums, start=-5.5)\n"
    direct_fact = extract_execution_fact(
        direct,
        path="src/math_utils.py",
        concept_id="functions",
        start_line=2,
        end_line=2,
    )
    assert direct_fact is not None
    assert direct_fact["data"]["start_value"] == -5.5
    assert direct_fact["data"]["iterable"] == "nums"
    assert direct_fact["data"]["target"] is None

    # Positional numeric start literal.
    pos = "def add_ten(nums):\n    return sum(nums, 10)\n"
    pos_fact = extract_execution_fact(
        pos,
        path="src/math_utils.py",
        concept_id="functions",
        start_line=2,
        end_line=2,
    )
    assert pos_fact is not None
    assert pos_fact["data"]["start_value"] == 10


def test_strict_concept_alignment_rejects_mismatched_patterns():
    comp_source = "def active(items):\n    return [item for item in items if item.active]\n"
    sum_source = "def total(items):\n    return sum(items)\n"

    assert (
        extract_execution_fact(
            comp_source, path="a.py", concept_id="functions", start_line=2, end_line=2
        )
        is None
    )
    assert (
        extract_execution_fact(
            sum_source, path="a.py", concept_id="comprehensions", start_line=2, end_line=2
        )
        is None
    )
    assert (
        extract_execution_fact(
            comp_source, path="a.py", concept_id="exceptions", start_line=2, end_line=2
        )
        is None
    )


def test_ignores_comments_docstrings_and_string_literals():
    source = (
        "# [item for item in items if item.active]\n"
        '"""\n'
        "def fake(items):\n"
        "    return sum(items)\n"
        '"""\n'
        'example = "[item for item in items if item.active]"\n'
        'example2 = "return sum(items)"\n'
    )
    for line in range(1, len(source.splitlines()) + 1):
        assert (
            extract_execution_fact(
                source,
                path="src/docs.py",
                concept_id="comprehensions",
                start_line=line,
                end_line=line,
            )
            is None
        )
        assert (
            extract_execution_fact(
                source, path="src/docs.py", concept_id="functions", start_line=line, end_line=line
            )
            is None
        )


@pytest.mark.parametrize(
    "source,concept_id,start_line,end_line",
    [
        # Nested function (comprehension).
        (
            "def outer(items):\n"
            "    def inner(rows):\n"
            "        return [r for r in rows if r.active]\n"
            "    return inner\n",
            "comprehensions",
            3,
            3,
        ),
        # Nested function (sum_return).
        (
            "def outer():\n"
            "    def inner(items):\n"
            "        return sum(items)\n"
            "    return inner\n",
            "functions",
            3,
            3,
        ),
        # Class method.
        (
            "class Cart:\n"
            "    def total(self, items):\n"
            "        return sum(items)\n",
            "functions",
            3,
            3,
        ),
        # Decorated function.
        (
            "@cache\n"
            "def total(items):\n"
            "    return sum(items)\n",
            "functions",
            3,
            3,
        ),
        # Async function.
        (
            "async def total(items):\n"
            "    return sum(items)\n",
            "functions",
            2,
            2,
        ),
        # Global / nonlocal / yield escape.
        (
            "def active(items):\n"
            "    global flag\n"
            "    return [i for i in items if i.active]\n",
            "comprehensions",
            3,
            3,
        ),
        # Nested comprehension.
        (
            "out = [[x for x in row if x.ok] for row in rows]\n",
            "comprehensions",
            1,
            1,
        ),
        # Multiple candidates in same occurrence range (ambiguous).
        (
            "a = [x for x in xs if x.ok]\nb = [y for y in ys if y.ok]\n",
            "comprehensions",
            1,
            2,
        ),
        # Lambda wrapping comprehension.
        (
            "fn = lambda xs: [x for x in xs if x.ok]\n",
            "comprehensions",
            1,
            1,
        ),
    ],
)
def test_rejects_nested_decorated_async_and_ambiguous_scopes(
    source, concept_id, start_line, end_line
):
    assert (
        extract_execution_fact(
            source,
            path="src/scoped.py",
            concept_id=concept_id,
            start_line=start_line,
            end_line=end_line,
        )
        is None
    )


@pytest.mark.parametrize(
    "source,concept_id,start_line,end_line",
    [
        # Comprehension inside conditional branch.
        (
            "def active(items, enabled):\n"
            "    if enabled:\n"
            "        return [i for i in items if i.active]\n"
            "    return []\n",
            "comprehensions",
            3,
            3,
        ),
        # Comprehension inside lock context manager.
        (
            "def active(items, lock):\n"
            "    with lock:\n"
            "        return [i for i in items if i.active]\n",
            "comprehensions",
            3,
            3,
        ),
        # Sum return with early conditional return.
        (
            "def total(items):\n"
            "    if not items:\n"
            "        return 0\n"
            "    return sum(items)\n",
            "functions",
            4,
            4,
        ),
        # Sum return with unrelated status mutation before return.
        (
            "def total(items):\n"
            '    status = "ready"\n'
            "    return sum(items)\n",
            "functions",
            3,
            3,
        ),
        # Sum return inside try/except.
        (
            "def total(items):\n"
            "    try:\n"
            "        return sum(items)\n"
            "    except TypeError:\n"
            "        return 0\n",
            "functions",
            3,
            3,
        ),
        # Sum return inside with lock.
        (
            "def total(items, lock):\n"
            "    with lock:\n"
            "        return sum(items)\n",
            "functions",
            3,
            3,
        ),
    ],
)
def test_rejects_conditional_paths_locks_and_status_checks(
    source, concept_id, start_line, end_line
):
    assert (
        extract_execution_fact(
            source,
            path="src/control.py",
            concept_id=concept_id,
            start_line=start_line,
            end_line=end_line,
        )
        is None
    )


@pytest.mark.parametrize(
    "source,concept_id,start_line,end_line",
    [
        # Module-level variable shadows sum.
        ("sum = lambda x: 0\ndef total(items):\n    return sum(items)\n", "functions", 3, 3),
        # Function shadows sum.
        ("def sum(items):\n    return sum(items)\n", "functions", 2, 2),
        # Import alias shadows sum.
        (
            "from math import fsum as sum\ndef total(items):\n    return sum(items)\n",
            "functions",
            3,
            3,
        ),
        # Star import could shadow sum dynamically.
        ("from helpers import *\ndef total(items):\n    return sum(items)\n", "functions", 3, 3),
        # Parameter shadows sum.
        ("def total(sum):\n    return sum(sum)\n", "functions", 2, 2),
        # Local assignment shadows sum.
        ("def total(items):\n    sum = 0\n    return sum(items)\n", "functions", 3, 3),
        # Comprehension target shadows iterable.
        (
            "def active(items):\n    return [items for items in items if items.ok]\n",
            "comprehensions",
            2,
            2,
        ),
    ],
)
def test_rejects_shadowed_builtins_and_star_imports(source, concept_id, start_line, end_line):
    assert (
        extract_execution_fact(
            source,
            path="src/shadow.py",
            concept_id=concept_id,
            start_line=start_line,
            end_line=end_line,
        )
        is None
    )


def test_rejects_unsafe_sum_calls_and_side_effecting_expressions():
    unsafe_cases = [
        ("def f(items, offset):\n    return sum(items, start=offset)\n", "functions", 2),
        ("def f(items):\n    return sum(items, True)\n", "functions", 2),
        ("def f(items):\n    return sum(compute(x) for x in items)\n", "functions", 2),
        ("def f(*items):\n    return sum(*items)\n", "functions", 2),
        (
            "def f(items):\n    return [x for x in items if check(x)]\n",
            "comprehensions",
            2,
        ),
        (
            "def f(items):\n    return [y := x for x in items if x.ok]\n",
            "comprehensions",
            2,
        ),
    ]
    for source, concept_id, line in unsafe_cases:
        assert (
            extract_execution_fact(
                source,
                path="src/unsafe.py",
                concept_id=concept_id,
                start_line=line,
                end_line=line,
            )
            is None
        )


def test_rejects_syntax_errors_non_python_partial_and_wrong_focus():
    valid = "def total(items):\n    return sum(items)\n"

    # Syntax error.
    assert (
        extract_execution_fact(
            "def broken(:\n    return sum(items)\n",
            path="src/broken.py",
            concept_id="functions",
            start_line=2,
            end_line=2,
        )
        is None
    )
    # Null byte.
    assert (
        extract_execution_fact(
            valid + "\x00",
            path="src/null.py",
            concept_id="functions",
            start_line=2,
            end_line=2,
        )
        is None
    )
    # Non-Python file.
    assert (
        extract_execution_fact(
            valid,
            path="src/app.ts",
            concept_id="functions",
            start_line=2,
            end_line=2,
        )
        is None
    )
    # Partial excerpt flag.
    assert (
        extract_execution_fact(
            valid,
            path="src/app.py",
            concept_id="functions",
            start_line=2,
            end_line=2,
            partial=True,
        )
        is None
    )
    # Focus line outside occurrence range.
    assert (
        extract_execution_fact(
            valid,
            path="src/app.py",
            concept_id="functions",
            start_line=2,
            end_line=2,
            focus_line=1,
        )
        is None
    )
    # Line out of bounds / bool line number.
    assert (
        extract_execution_fact(
            valid,
            path="src/app.py",
            concept_id="functions",
            start_line=2,
            end_line=99,
        )
        is None
    )
    assert (
        extract_execution_fact(
            valid,
            path="src/app.py",
            concept_id="functions",
            start_line=True,  # type: ignore[arg-type]
            end_line=2,
        )
        is None
    )


def test_multiple_functions_selects_only_focused_occurrence():
    source = (
        "def first(items):\n"
        "    if not items:\n"
        "        return 0\n"
        "    return sum(items)\n"
        "\n"
        "def second(values):\n"
        "    return sum(values)\n"
    )
    assert (
        extract_execution_fact(
            source, path="src/multi.py", concept_id="functions", start_line=4, end_line=4
        )
        is None
    )
    fact = extract_execution_fact(
        source, path="src/multi.py", concept_id="functions", start_line=7, end_line=7
    )
    assert fact is not None
    assert fact["enclosing_scope"] == "second"
    assert fact["start_line"] == 7
    assert fact["data"]["parameters"] == ["values"]


def test_never_executes_repository_code(tmp_path):
    sentinel = tmp_path / "should_not_exist.txt"
    source = (
        f"open({str(sentinel)!r}, 'w').write('executed')\n"
        "def total(items):\n"
        "    return sum(items)\n"
    )
    fact = extract_execution_fact(
        source, path="src/evil.py", concept_id="functions", start_line=3, end_line=3
    )
    assert fact is not None
    assert not sentinel.exists()


def _make_lesson_db():
    engine = create_engine("sqlite:///:memory:")
    Concept.__table__.create(engine)
    ConceptEvidence.__table__.create(engine)
    SourceFile.__table__.create(engine)
    return engine


def test_lesson_context_uses_full_source_and_rejects_wrong_focus_or_shadow(monkeypatch):
    engine = _make_lesson_db()
    version_id = uuid4()
    version = SimpleNamespace(id=version_id, repository_id=uuid4(), published_at=datetime.now(UTC))

    # Avoid requiring briefing/generation DB tables for this focused unit test.
    monkeypatch.setattr(
        contextual,
        "structured_learning",
        lambda *_args, **_kwargs: {
            "status": "disabled",
            "data": None,
            "cached": False,
            "usage": {"requests": 0},
        },
    )

    padding = "\n".join(f"# filler {i}" for i in range(40))
    shadowed_source = f"sum = custom_sum\n{padding}\ndef total(items):\n    return sum(items)\n"
    clean_source = (
        "def active(items):\n"
        "    return [item for item in items if item.active]\n"
    )

    with Session(engine) as db:
        db.execute(
            insert(Concept).values(
                [
                    {
                        "id": "functions",
                        "name": "Functions",
                        "description": "Group a callable unit of behavior.",
                        "category": "Programming",
                        "aliases": [],
                    },
                    {
                        "id": "comprehensions",
                        "name": "Comprehensions",
                        "description": (
                            "Construct a collection from iteration and optional filtering."
                        ),
                        "category": "Programming",
                        "aliases": [],
                    },
                ]
            )
        )
        db.execute(
            insert(SourceFile).values(
                [
                    {
                        "version_id": version_id,
                        "path": "src/shadowed.py",
                        "language": "python",
                        "content_hash": "a" * 64,
                        "text": shadowed_source,
                    },
                    {
                        "version_id": version_id,
                        "path": "src/clean.py",
                        "language": "python",
                        "content_hash": "b" * 64,
                        "text": clean_source,
                    },
                ]
            )
        )
        db.execute(
            insert(ConceptEvidence).values(
                [
                    {
                        "id": uuid4(),
                        "version_id": version_id,
                        "concept_id": "functions",
                        "path": "src/shadowed.py",
                        "start_line": 43,
                        "end_line": 43,
                        "explanation": "Returns sum.",
                        "symbol_id": None,
                        "detection_method": "syntax",
                        "confidence": "direct",
                    },
                    {
                        "id": uuid4(),
                        "version_id": version_id,
                        "concept_id": "comprehensions",
                        "path": "src/clean.py",
                        "start_line": 2,
                        "end_line": 2,
                        "explanation": "Filters items.",
                        "symbol_id": None,
                        "detection_method": "syntax",
                        "confidence": "direct",
                    },
                ]
            )
        )
        db.commit()

        # Shadowed `sum = custom_sum` is far outside the 23-line excerpt,
        # yet lesson_context parses full source and rejects it!
        _, _, _, _, shadowed_exercise, _, _ = contextual.lesson_context(
            db, version, "functions", "src/shadowed.py", 43
        )
        assert "execution_fact" not in shadowed_exercise

        # Valid focus yields execution_fact attached to reflection.
        _, evidence, _, _, clean_exercise, _, _ = contextual.lesson_context(
            db, version, "comprehensions", "src/clean.py", 2
        )
        fact = clean_exercise.get("execution_fact")
        assert fact is not None
        assert fact["kind"] == "comprehension_filter"
        assert fact["path"] == "src/clean.py"
        assert fact["start_line"] == 2
        assert fact["evidence_id"] == evidence[0]["id"]

        # Wrong line focus (falls back to nearest evidence row in _evidence)
        # must NOT emit an execution_fact for the wrong line.
        _, _, _, _, wrong_line_exercise, _, _ = contextual.lesson_context(
            db, version, "comprehensions", "src/clean.py", 1
        )
        assert "execution_fact" not in wrong_line_exercise

        # Wrong path focus must NOT emit an execution_fact for another file.
        _, _, _, _, wrong_path_exercise, _, _ = contextual.lesson_context(
            db, version, "comprehensions", "src/other.py", 2
        )
        assert "execution_fact" not in wrong_path_exercise
