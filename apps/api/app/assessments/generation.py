import ast
import json
import operator
import re
import symtable
import tomllib
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from itertools import islice
from pathlib import PurePosixPath
from random import Random
from typing import Literal

from tree_sitter import Node, Parser

from app.ingestion.models import Language
from app.parsing.javascript import GRAMMARS
from app.repositories.models import SourceFile

type Category = Literal["explain", "predict", "debug", "defend"]
type Difficulty = Literal["easy", "medium", "hard"]

DIFFICULTY_ORDER: dict[Difficulty, int] = {"easy": 0, "medium": 1, "hard": 2}
EXPLAIN_AND_DEFEND: frozenset[Category] = frozenset({"explain", "defend"})
ALL_CATEGORIES: frozenset[Category] = frozenset({"explain", "defend", "predict", "debug"})

CONCEPT_CATEGORIES: dict[str, frozenset[Category]] = {
    "functions": ALL_CATEGORIES,
    "modules": EXPLAIN_AND_DEFEND,
    "classes": EXPLAIN_AND_DEFEND,
    "async": EXPLAIN_AND_DEFEND,
    "closures": EXPLAIN_AND_DEFEND,
    "exceptions": EXPLAIN_AND_DEFEND,
    "type-annotations": EXPLAIN_AND_DEFEND,
    "inheritance": EXPLAIN_AND_DEFEND,
    "comprehensions": EXPLAIN_AND_DEFEND,
    "context-managers": EXPLAIN_AND_DEFEND,
    "generators": EXPLAIN_AND_DEFEND,
    "decorators": EXPLAIN_AND_DEFEND,
    "http-routing": EXPLAIN_AND_DEFEND,
    "dependency-injection": EXPLAIN_AND_DEFEND,
    "component-composition": EXPLAIN_AND_DEFEND,
    "state-management": EXPLAIN_AND_DEFEND,
    "react-effects": EXPLAIN_AND_DEFEND,
    "dependency-management": EXPLAIN_AND_DEFEND,
}

MANIFEST_FILENAMES: frozenset[str] = frozenset({"package.json", "pyproject.toml"})
SUPPORTED_SOURCE_LANGUAGES: frozenset[str] = frozenset(
    {Language.PYTHON.value, *(lang.value for lang in GRAMMARS)}
)

OPERATORS: dict[type[ast.operator], tuple[str, Callable[[int, int], int]]] = {
    ast.Add: ("+", operator.add),
    ast.Sub: ("-", operator.sub),
    ast.Mult: ("*", operator.mul),
    ast.FloorDiv: ("//", operator.floordiv),
}
JS_OPERATORS: dict[str, Callable[[int, int], int]] = {
    "+": operator.add,
    "-": operator.sub,
    "*": operator.mul,
}
INPUTS: dict[Difficulty, tuple[int, int, int]] = {
    "easy": (3, 2, 5),
    "medium": (-7, 3, 11),
    "hard": (17, -5, 23),
}
ROUTE_METHODS: frozenset[str] = frozenset(
    {"get", "post", "put", "patch", "delete", "options", "head", "route"}
)
JS_ROUTE_METHODS: frozenset[str] = frozenset(
    {"get", "post", "put", "patch", "delete", "options", "head"}
)
PYTHON_ROUTER_NAMES: frozenset[str] = frozenset(
    {"app", "router", "api", "bp", "blueprint", "routes"}
)
JS_ROUTER_NAMES: frozenset[str] = frozenset({"app", "router", "server"})
HTTP_CLIENT_NAMES: frozenset[str] = frozenset(
    {"axios", "client", "http", "https", "fetch", "request", "got", "ky", "superagent", "mock"}
)
MANIFEST_DISTRACTORS: tuple[str, ...] = (
    "pytest",
    "lodash",
    "axios",
    "celery",
    "django",
    "flask",
    "numpy",
    "requests",
    "express",
)
MAX_DRAFTS_PER_CONCEPT = 4
MAX_DRAFTS_PER_FILE = 32


@dataclass(frozen=True)
class Comparison:
    operand: str
    operator: Literal["<", ">", "<=", ">=", "==", "!=", "===", "!=="]
    target: int | str


@dataclass(frozen=True)
class Draft:
    prompt: str
    expected: str
    distractors: tuple[str, ...]
    explanation: str
    hints: tuple[str, ...]
    start_line: int
    end_line: int
    concept_id: str = "functions"
    difficulty: Difficulty = "easy"
    comparison: Comparison | None = None

    def numbered_choices(self, random: Random) -> tuple[list[dict[str, str]], str]:
        values = list(dict.fromkeys((self.expected, *self.distractors)))[:4]
        random.shuffle(values)
        choices = [{"id": str(index), "label": label} for index, label in enumerate(values, 1)]
        return choices, str(values.index(self.expected) + 1)


def supported_categories(concept_id: str | None) -> frozenset[Category]:
    if concept_id is None:
        return ALL_CATEGORIES
    return CONCEPT_CATEGORIES.get(concept_id, frozenset())


def difficulty_distance(actual: Difficulty, requested: Difficulty) -> int:
    return abs(DIFFICULTY_ORDER[actual] - DIFFICULTY_ORDER[requested])


def is_manifest_source(path: str, language: str | None) -> bool:
    name = PurePosixPath(path.replace("\\", "/")).name
    if name == "package.json":
        return language in {None, Language.JSON, Language.JSON.value}
    if name == "pyproject.toml":
        return language in {None, Language.TOML, Language.TOML.value}
    return False


def _order_by_difficulty(drafts: list[Draft], requested: Difficulty) -> list[Draft]:
    return [
        draft
        for _, draft in sorted(
            enumerate(drafts),
            key=lambda pair: (difficulty_distance(pair[1].difficulty, requested), pair[0]),
        )
    ]


def _short_snippet(text: str, max_len: int = 48) -> str | None:
    cleaned = " ".join(text.split())
    if not cleaned or "\n" in text or len(cleaned) > max_len:
        return None
    return cleaned


class _DraftCollector:
    def __init__(
        self,
        per_concept: int = MAX_DRAFTS_PER_CONCEPT,
        total: int = MAX_DRAFTS_PER_FILE,
        concept_id: str | None = None,
        span: tuple[int, int] | None = None,
    ) -> None:
        self._span = span
        self._per_concept = per_concept
        self._total = total
        self._concept_id = concept_id
        self._counts: dict[str, int] = defaultdict(int)
        self.items: list[Draft] = []

    def add(self, draft: Draft | None) -> None:
        if draft is None or len(self.items) >= self._total:
            return
        if self._span and (draft.start_line > self._span[1] or draft.end_line < self._span[0]):
            return
        if self._concept_id is not None and draft.concept_id != self._concept_id:
            return
        if self._counts[draft.concept_id] >= self._per_concept:
            return
        self._counts[draft.concept_id] += 1
        self.items.append(draft)

    @property
    def full(self) -> bool:
        return len(self.items) >= self._total


def _branch_exercise(
    path: str, expression: str, start: int, end: int, category: Category
) -> Draft | None:
    """Only ask about the expression itself. No project code runs."""
    if len(expression) > 160:
        return None
    operand = r"[A-Za-z_]\w*(?:\.\w+)?"
    transform = re.fullmatch(
        rf"({operand})\.(strip|trim|lower|toLowerCase|upper|toUpperCase)\(\)", expression
    )
    if transform:
        if category != "predict":
            return None
        name, method = transform.groups()
        outputs = {
            "strip": "Ab",
            "trim": "Ab",
            "lower": " ab ",
            "toLowerCase": " ab ",
            "upper": " AB ",
            "toUpperCase": " AB ",
        }
        expected = outputs[method]
        return Draft(
            f"In `{path}` at line {start}, what does the standard string operation "
            f"`{expression}` return when `{name}` is `' Ab '`?",
            repr(expected),
            tuple(repr(s) for s in (" Ab ", "Ab", " ab ", " AB ") if s != expected),
            f"{method} changes only " + ("outer whitespace." if expected == "Ab" else "case."),
            ("Track the spaces and letter case separately.",),
            start,
            end,
        )
    numeric = re.fullmatch(rf"({operand})\s*(<=|>=|<|>)\s*([1-9]\d{{0,8}}|0)", expression)
    role = re.fullmatch(rf"""({operand})\s*(===?|!==?)\s*(['"])([\w-]{{1,40}})\3""", expression)
    if numeric:
        name, op, value = numeric.groups()
        target: int | str = int(value)
        result = op in {"<=", ">="}
        reason = f"The operator {op} {'includes' if result else 'excludes'} equality."
    elif role:
        name, op, _, literal = role.groups()
        target = literal
        value = repr(literal)
        result = op.startswith("=")
        reason = f"The strings match. {op} tests for {'equality' if result else 'inequality'}."
    else:
        return None
    if category == "debug":
        if isinstance(target, int):
            changed = op[0] if op.endswith("=") else op + "="
            replacement = f"{name} {changed} {target}"
            alternatives = tuple(str(target + offset) for offset in (-1, 1, 2))
            hint = "Try the cutoff and the values on either side."
        else:
            replacement = f"{name} {op} {target + '_changed'!r}"
            alternatives = tuple(repr(target + suffix) for suffix in ("1", "2", "3"))
            hint = "Which string matches exactly one of the two literals?"
        return Draft(
            f"In `{path}` at line {start}, suppose `{expression}` changes to "
            f"`{replacement}`. Which listed value of `{name}` would make a test "
            "detect a different comparison result?",
            value,
            alternatives,
            f"With {name} set to {value}, the original returns {result} and the change "
            f"returns {not result}. {reason}",
            (hint,),
            start,
            end,
            difficulty="medium",
        )
    return Draft(
        f"In `{path}` at line {start}, what does `{expression}` evaluate to when "
        f"`{name}` is {value}?",
        str(result),
        (str(not result), "The value of the left operand", "The comparison throws an error"),
        reason,
        ("Substitute the supplied value on the left before comparing.",),
        start,
        end,
        difficulty="medium",
        comparison=Comparison(name, op, target),
    )


def python_drafts(
    source: SourceFile,
    category: Category,
    difficulty: Difficulty,
    concept_id: str | None = None,
    span: tuple[int, int] | None = None,
) -> list[Draft]:
    try:
        tree = ast.parse(source.text)
    except (SyntaxError, RecursionError):
        return []

    collector = _DraftCollector(concept_id=concept_id, span=span)
    if category in {"predict", "debug"}:
        if concept_id not in {None, "functions"}:
            return []
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef):
                collector.add(_arithmetic(source.path, node, category, difficulty))
            if isinstance(node, (ast.If, ast.Return)):
                expr = node.test if isinstance(node, ast.If) else node.value
                if (
                    isinstance(expr, ast.Call)
                    and isinstance(expr.func, ast.Attribute)
                    and (
                        isinstance(expr.func.value, ast.Name)
                        and expr.func.attr in {"strip", "lower", "upper"}
                        and not expr.args
                        and not expr.keywords
                    )
                ):
                    collector.add(
                        _branch_exercise(
                            source.path, ast.unparse(expr), *_line_range(expr), category
                        )
                    )
                elif (
                    isinstance(expr, ast.Compare)
                    and len(expr.ops) == 1
                    and (
                        isinstance(expr.left, ast.Name)
                        or (
                            isinstance(expr.left, ast.Attribute)
                            and isinstance(expr.left.value, ast.Name)
                        )
                    )
                    and isinstance(expr.comparators[0], ast.Constant)
                    and type(expr.comparators[0].value) in (str, int)
                    and (
                        not isinstance(expr.comparators[0].value, int)
                        or expr.comparators[0].value.bit_length() <= 30
                    )
                ):
                    collector.add(
                        _branch_exercise(
                            source.path, ast.unparse(expr), *_line_range(expr), category
                        )
                    )
            if collector.full:
                break
        return collector.items

    for node in ast.walk(tree):
        if collector.full:
            break
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            collector.add(_function_question(source.path, node, category))
            collector.add(_python_return_annotation_question(source.path, node, category))
            collector.add(_python_generator_question(source.path, node, category))
            collector.add(_python_decorator_question(source.path, node, category))
            collector.add(_python_http_route_question(source.path, node, category))
            collector.add(_python_di_question(source.path, node, category))
            collector.add(_python_param_annotation_question(source.path, node, category))
        elif isinstance(node, ast.ClassDef):
            collector.add(_python_class_question(source.path, node, category))
            collector.add(_python_inheritance_question(source.path, node, category))
            collector.add(_python_decorator_question(source.path, node, category))
        elif isinstance(node, ast.Await):
            collector.add(_python_await_question(source.path, node, category))
            if category == "explain":
                collector.add(_await_failure(source.path, *_line_range(node), python=True))
        elif isinstance(node, (ast.Try, ast.TryStar)):
            collector.add(_python_exception_question(source.path, node, category))
        elif isinstance(node, (ast.ListComp, ast.SetComp, ast.DictComp)):
            collector.add(_python_comprehension_question(source.path, node, category))
        elif isinstance(node, (ast.With, ast.AsyncWith)):
            collector.add(_python_context_manager_question(source.path, node, category))
        elif isinstance(node, ast.AnnAssign):
            collector.add(_python_ann_assign_question(source.path, node, category))
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            collector.add(_python_module_question(source.path, node, category))

    if concept_id in {None, "closures"}:
        for closure_draft in _python_closure_questions(source.path, source.text, category):
            collector.add(closure_draft)

    return _order_by_difficulty(collector.items, difficulty)


def graph_comprehension_drafts(
    edges: list[tuple[str, str, str, int]],
    all_paths: list[str],
    category: Category = "explain",
    difficulty: Difficulty = "easy",
) -> list[tuple[str, Draft]]:
    """Build architecture/dependency comprehension questions from resolved module edges."""
    if category not in EXPLAIN_AND_DEFEND or len(all_paths) < 4:
        return []
    distinct_paths = sorted(set(all_paths))
    outgoing: dict[str, set[str]] = {}
    for src, dst, _kind, _line in edges:
        if src != dst:
            outgoing.setdefault(src, set()).add(dst)

    drafts: list[tuple[str, Draft]] = []
    seen_pairs: set[tuple[str, str]] = set()
    for src, dst, kind, line in edges:
        if src == dst or (src, dst) in seen_pairs:
            continue
        seen_pairs.add((src, dst))
        linked = outgoing[src]
        distractors = []
        for path in distinct_paths:
            if path != src and path not in linked:
                distractors.append(path)
                if len(distractors) == 3:
                    break
        if len(distractors) < 3:
            continue
        verb = "imports" if kind in {"imports", "reexports"} else "calls into"
        safe_line = max(1, line)
        if category == "explain":
            drafts.append(
                (
                    src,
                    Draft(
                        f"Which module in this repository does `{src}` directly depend on "
                        f"({verb})?",
                        dst,
                        tuple(distractors),
                        (
                            f"Static dependency analysis observed `{src}` line {line} "
                            f"referencing `{dst}` via `{kind}`."
                        ),
                        (f"Inspect the imports or call sites around line {line} in `{src}`.",),
                        safe_line,
                        safe_line,
                        "modules",
                        "easy",
                    ),
                )
            )
        else:
            drafts.append(
                (
                    src,
                    Draft(
                        f"What architectural tradeoff follows from `{src}` depending on "
                        f"`{dst}` via `{kind}`?",
                        f"It reuses shared logic from `{dst}` behind a module boundary, "
                        f"while coupling `{src}` to `{dst}`'s interface.",
                        (
                            f"It prevents `{dst}` from being imported by any other module.",
                            "It eliminates all runtime dependencies between the two modules.",
                            f"It guarantees that changes in `{dst}` can never affect `{src}`.",
                        ),
                        (
                            f"The `{kind}` edge at `{src}` line {line} keeps responsibilities "
                            f"separated in `{dst}`, at the cost of a direct dependency."
                        ),
                        ("Consider both reuse and coupling across a module boundary.",),
                        safe_line,
                        safe_line,
                        "modules",
                        "hard",
                    ),
                )
            )
        if len(drafts) >= 20:
            break
    return drafts


def source_drafts(
    source: SourceFile,
    category: Category,
    difficulty: Difficulty,
    concept_id: str | None = None,
    span: tuple[int, int] | None = None,
) -> list[Draft]:
    if source.language == Language.PYTHON:
        return python_drafts(source, category, difficulty, concept_id=concept_id, span=span)
    if is_manifest_source(source.path, source.language):
        return _manifest_drafts(source, category, difficulty, concept_id=concept_id)
    if source.language not in GRAMMARS:
        return []
    return _javascript_drafts(source, category, difficulty, concept_id=concept_id, span=span)


def _javascript_drafts(
    source: SourceFile,
    category: Category,
    difficulty: Difficulty,
    concept_id: str | None = None,
    span: tuple[int, int] | None = None,
) -> list[Draft]:
    data = source.text.encode("utf-8")
    tree = Parser(GRAMMARS[Language(source.language)]).parse(data)
    if tree.root_node.has_error:
        return []

    collector = _DraftCollector(concept_id=concept_id, span=span)
    if category in {"predict", "debug"}:
        if concept_id not in {None, "functions"}:
            return []
        stack = [tree.root_node]
        while stack and not collector.full:
            node = stack.pop()
            stack.extend(reversed(node.named_children))
            if node.type in {"function_declaration", "function_expression", "arrow_function"}:
                collector.add(_js_arithmetic(source.path, node, data, category, difficulty))
            if (
                node.type in {"binary_expression", "call_expression"}
                and node.end_byte - node.start_byte <= 160
            ):
                expression = _node_text(node, data)
                if node.type == "binary_expression" or expression.endswith(
                    (".trim()", ".toLowerCase()", ".toUpperCase()")
                ):
                    collector.add(
                        _branch_exercise(source.path, expression, *_node_lines(node), category)
                    )
        return collector.items

    stack = [tree.root_node]
    while stack and not collector.full:
        node = stack.pop()
        stack.extend(reversed(node.named_children))
        node_type = node.type
        if node_type in {"function_declaration", "function_expression", "arrow_function"}:
            collector.add(_js_function_question(source.path, node, category))
            collector.add(_js_closure_question(source.path, node, data, category))
        elif node_type in {"generator_function_declaration", "generator_function"}:
            collector.add(_js_generator_question(source.path, node, category))
        elif node_type == "yield_expression":
            collector.add(_js_yield_question(source.path, node, category))
        elif node_type == "await_expression":
            collector.add(_js_await_question(source.path, node, category))
            if category == "explain":
                collector.add(_await_failure(source.path, *_node_lines(node), python=False))
        elif node_type in {"class_declaration", "class", "abstract_class_declaration"}:
            collector.add(_js_class_question(source.path, node, data, category))
        elif node_type == "extends_clause":
            collector.add(_js_inheritance_question(source.path, node, data, category))
        elif node_type == "try_statement":
            collector.add(_js_exception_question(source.path, node, category))
        elif node_type == "interface_declaration":
            collector.add(_js_interface_question(source.path, node, data, category))
        elif node_type == "type_annotation":
            collector.add(_js_type_annotation_question(source.path, node, category))
        elif node_type == "jsx_element":
            collector.add(_js_component_composition_question(source.path, node, data, category))
        elif node_type == "call_expression":
            collector.add(_js_hook_or_route_question(source.path, node, data, category))
        elif node_type in {"import_statement", "export_statement"}:
            collector.add(_js_module_question(source.path, node, data, category))

    return _order_by_difficulty(collector.items, difficulty)


def _node_text(node: Node | None, data: bytes) -> str:
    if node is None:
        return ""
    return data[node.start_byte : node.end_byte].decode("utf-8", errors="replace").strip()


def _node_lines(node: Node) -> tuple[int, int]:
    start = node.start_point.row + 1
    end = node.end_point.row + bool(node.end_point.column)
    return start, max(start, end)


def _js_function_question(path: str, node: Node, category: Category) -> Draft | None:
    start = node.start_point.row + 1
    if any(child.type == "async" for child in node.children):
        if category == "explain":
            return Draft(
                "What does calling this async function return to its caller?",
                "A Promise that settles with the function's result or error.",
                (
                    "The raw return value, only after all awaits finish.",
                    "An iterator over the awaited intermediate values.",
                    "Nothing. An async call always returns undefined.",
                ),
                "An ordinary async function returns a Promise, even if it has no awaits.",
                ("Inspect the declaration token before the function parameters.",),
                start,
                start,
                "async",
                "easy",
            )
        return Draft(
            "What calling contract follows from this async function declaration?",
            "The caller handles a Promise instead of consuming a synchronous result.",
            (
                "The caller can safely treat its result as a plain synchronous value.",
                "The caller is blocked until every pending timer has finished.",
                "The declaration guarantees that the operation cannot fail.",
            ),
            "The async declaration allows suspension at await expressions and "
            "exposes completion and rejection through a Promise.",
            ("Consider what a synchronous function would return.",),
            start,
            start,
            "async",
            "medium",
        )
    if node.type == "arrow_function":
        body = node.child_by_field_name("body")
        if body is not None and body.type != "statement_block":
            end = body.end_point.row + bool(body.end_point.column)
            if category == "defend":
                return Draft(
                    "What tradeoff follows from using an expression-bodied arrow here?",
                    "It returns one expression. Extra statements require a block.",
                    (
                        "It can contain any number of statements without changing syntax.",
                        "It changes the function into an asynchronous task.",
                        "It prevents the function from returning an object.",
                    ),
                    "An expression body only accepts an expression and returns its value. "
                    "A block permits statements and needs an explicit return.",
                    ("Consider what would change if you added a logging statement.",),
                    start,
                    max(start, end),
                    "functions",
                    "medium",
                )
            return Draft(
                "How does this arrow function return a value from its expression body?",
                "It returns the value of the expression implicitly.",
                (
                    "It discards the expression and returns undefined.",
                    "It must use an explicit return statement to return any value.",
                    "It wraps the expression in a Promise automatically.",
                ),
                "An arrow function with an expression body returns its expression value. "
                "A block body requires an explicit return for the same behavior.",
                ("Distinguish an expression from a brace-delimited block.",),
                start,
                max(start, end),
                "functions",
                "easy",
            )
    return None


def _await_failure(path: str, start: int, end: int, *, python: bool) -> Draft:
    failure = "awaitable raises an exception" if python else "promise rejects"
    effect = "raises the exception" if python else "throws the rejection reason"
    handler = "except" if python else "catch"
    return Draft(
        f"If the {failure} at `await` in `{path}` on line {start}, "
        "what happens at that expression?",
        f"It {effect} at the await site.",
        (
            "It returns the error as an ordinary successful result.",
            "It silently skips the failure and produces an empty string.",
            "It automatically retries the operation until it succeeds.",
        ),
        f"The await expression {effect}. An applicable `{handler}` can handle it. "
        "The expression alone does not establish that a handler runs.",
        ("Separate the failure at the await site from what surrounding code handles.",),
        start,
        end,
        "async",
        "medium",
    )


def _js_await_question(path: str, node: Node, category: Category) -> Draft | None:
    start, end = _node_lines(node)
    if category == "explain":
        return Draft(
            f"What does the `await` expression at line {start} in `{path}` do?",
            "It pauses the enclosing async function until the awaited Promise settles.",
            (
                "It blocks the entire JavaScript thread until the operation completes.",
                "It suppresses any rejection from the awaited Promise automatically.",
                "It spawns a separate OS thread to run the awaited expression.",
            ),
            "`await` suspends only the current async function, allowing other event-loop "
            "work to proceed until the awaited Promise resolves or rejects.",
            ("Distinguish suspending an async function from blocking the event loop.",),
            start,
            end,
            "async",
            "medium",
        )
    return Draft(
        f"What tradeoff follows from awaiting inside an async function at line {start} in "
        f"`{path}`?",
        "Asynchronous steps read sequentially, while callers still receive a Promise.",
        (
            "It turns the enclosing function into a synchronous function.",
            "It guarantees the awaited operation runs in parallel with the next line.",
            "It removes the need for error handling when the Promise rejects.",
        ),
        "`await` makes sequential async control flow clearer, while keeping the "
        "enclosing function asynchronous and propagating rejections.",
        ("Think about both readability and what the enclosing function returns.",),
        start,
        end,
        "async",
        "hard",
    )


def _js_class_question(path: str, node: Node, data: bytes, category: Category) -> Draft | None:
    is_abstract = node.type == "abstract_class_declaration"
    name_node = node.child_by_field_name("name")
    raw_name = _node_text(name_node, data)
    if not raw_name and node.parent is not None and node.parent.type == "variable_declarator":
        binding = node.parent.child_by_field_name("name")
        if binding is not None and binding.type == "identifier":
            raw_name = _node_text(binding, data)
    name = _short_snippet(raw_name, 40) if raw_name else None
    label = f"`{name}`" if name else "this class expression"
    start, end = _node_lines(node)
    body = node.child_by_field_name("body")
    has_ctor = False
    if body is not None:
        for child in body.named_children:
            if child.type == "method_definition":
                method_name = _node_text(child.child_by_field_name("name"), data)
                if method_name == "constructor":
                    has_ctor = True
                    break
    if category == "explain":
        if is_abstract:
            return Draft(
                f"What does declaring `abstract class` {label} in `{path}` enforce?",
                "It serves as a base blueprint for subclasses and cannot be instantiated "
                "directly with `new`.",
                (
                    "It instantiates a singleton object automatically when the module loads.",
                    "It prevents any subclass from extending the class.",
                    "It strips all concrete method bodies from the emitted JavaScript.",
                ),
                f"TypeScript `abstract` classes like {label} share implementation and "
                "contracts with subclasses while disallowing direct instantiation.",
                ("Inspect the `abstract` modifier before `class`.",),
                start,
                start,
                "classes",
                "medium",
            )
        if has_ctor and name is not None:
            return Draft(
                f"When `new {name}(...)` is called in `{path}`, what role does `constructor` play?",
                f"It initializes the newly created `{name}` instance's state.",
                (
                    "It runs automatically when the module is imported, before any instance "
                    "exists.",
                    "It prevents methods on the class from accessing `this`.",
                    "It converts the class into a plain immutable JSON object.",
                ),
                f"In JavaScript/TypeScript classes, `constructor` initializes a new `{name}` "
                "instance when constructed with `new`.",
                ("Trace what executes when `new` instantiates a class.",),
                start,
                min(end, start + 5),
                "classes",
                "easy",
            )
        return Draft(
            f"What does the class definition {label} in `{path}` declare?",
            "A blueprint bundling methods and instance behavior under one type.",
            (
                "A singleton value that cannot be instantiated more than once.",
                "A compile-time interface that disappears completely at runtime.",
                "An event-loop task scheduled immediately on file load.",
            ),
            f"A class definition like {label} declares constructor and prototype methods "
            "for creating instances.",
            ("Contrast a runtime class definition with a standalone function or interface.",),
            start,
            start,
            "classes",
            "easy",
        )
    return Draft(
        f"What tradeoff follows from grouping state and methods inside {label} in `{path}`?",
        "Related state and behavior stay encapsulated behind one type, at the cost of extra "
        "indirection.",
        (
            "Instance fields become globally accessible without an instance reference.",
            "Methods inside a class cannot accept parameters or return values.",
            "TypeScript automatically freezes all properties on every instance at runtime.",
        ),
        f"A class like {label} keeps state and operations cohesive, while introducing "
        "instance lifecycle and `this`-binding conventions.",
        ("Compare a class with standalone functions operating on plain objects.",),
        start,
        start,
        "classes",
        "medium",
    )


def _js_inheritance_question(
    path: str, node: Node, data: bytes, category: Category
) -> Draft | None:
    start, end = _node_lines(node)
    clause_text = _node_text(node, data)
    base = _short_snippet(clause_text.removeprefix("extends").strip())
    if base is None:
        return None
    owner = node.parent
    if owner is not None and owner.type == "class_heritage":
        owner = owner.parent
    raw_owner = _node_text(owner.child_by_field_name("name"), data) if owner else ""
    owner_name = _short_snippet(raw_owner, 40) if raw_owner else "this type"
    if owner_name is None:
        return None
    if category == "explain":
        return Draft(
            f"In `{path}`, what relationship does `extends {base}` declare for `{owner_name}`?",
            f"`{owner_name}` inherits members or contract structure from `{base}`.",
            (
                f"`{owner_name}` replaces `{base}` globally across the repository.",
                f"`{owner_name}` copies `{base}`'s source file into a new module.",
                f"`{base}` becomes a private helper inside `{owner_name}`.",
            ),
            f"The `extends {base}` clause establishes an inheritance relationship from `{base}` "
            f"to `{owner_name}`.",
            ("Read the `extends` clause on the declaration header.",),
            start,
            end,
            "inheritance",
            "easy",
        )
    return Draft(
        f"What tradeoff comes with `{owner_name}` extending `{base}` in `{path}`?",
        f"It reuses `{base}`'s structure or behavior, while coupling `{owner_name}` to "
        f"`{base}`'s changes.",
        (
            f"It guarantees `{owner_name}` cannot override any member from `{base}`.",
            "It removes the need to construct or initialize base state.",
            f"It prevents `{base}` from being used anywhere else in the codebase.",
        ),
        f"Extending `{base}` shares structure and polymorphism, at the cost of tighter "
        f"coupling between `{owner_name}` and `{base}`.",
        ("Compare inheritance via `extends` with composition.",),
        start,
        end,
        "inheritance",
        "hard",
    )


def _js_exception_question(path: str, node: Node, category: Category) -> Draft | None:
    start, end = _node_lines(node)
    has_catch = any(child.type == "catch_clause" for child in node.named_children)
    has_finally = any(child.type == "finally_clause" for child in node.named_children)
    if category == "explain":
        if has_finally:
            return Draft(
                f"In the `try` statement at line {start} in `{path}`, when does the `finally` "
                "block run?",
                "It runs after the `try` (and any matching `catch`) finishes, whether or not an "
                "error was thrown.",
                (
                    "It runs only when an exception is thrown and caught.",
                    "It runs only when the `try` block succeeds without throwing.",
                    "It runs before the `try` block begins executing.",
                ),
                "A `finally` block always executes on exit from the `try`/`catch` construct, "
                "making it suitable for guaranteed cleanup.",
                ("Trace both the normal path and the thrown-error path.",),
                start,
                end,
                "exceptions",
                "medium",
            )
        if has_catch:
            return Draft(
                f"What happens if code inside the `try` block at line {start} in `{path}` throws "
                "an error?",
                "Control transfers to the `catch` block instead of immediately unwinding the "
                "caller.",
                (
                    "The remaining statements in the `try` block still execute before `catch`.",
                    "The error is silently discarded and the `catch` block is skipped.",
                    "JavaScript automatically retries the `try` block once.",
                ),
                "Throwing inside `try` aborts the rest of the `try` block and passes the "
                "thrown value to the `catch` clause.",
                ("Check how control flows from a throw inside `try`.",),
                start,
                end,
                "exceptions",
                "easy",
            )
        return None
    if not has_catch:
        if not has_finally:
            return None
        return Draft(
            f"Why place cleanup in the `finally` block at line {start} in `{path}` instead of "
            "after the `try` statement?",
            "Code in `finally` still runs when the `try` block throws or returns early.",
            (
                "A `finally` block catches and suppresses any thrown error automatically.",
                "Code after a `try` statement runs even when an uncaught error unwinds the "
                "function.",
                "A `finally` block executes before the `try` body begins.",
            ),
            "Putting cleanup in `finally` guarantees it runs on both normal and abrupt exits "
            "without swallowing exceptions.",
            ("Consider what happens on an early return or thrown error inside `try`.",),
            start,
            end,
            "exceptions",
            "medium",
        )
    return Draft(
        "What tradeoff must be considered when catching errors in the `try` block at line "
        f"{start} in `{path}`?",
        "It localizes recovery, but catching broadly without rethrowing or reporting can hide "
        "unexpected bugs.",
        (
            "A `try` block prevents synchronous exceptions from ever being thrown.",
            "Using `try`/`catch` automatically catches rejected Promises that are never awaited.",
            "Errors caught in `catch` cannot be rethrown to callers.",
        ),
        "Handling errors locally keeps failure recovery near the source, provided "
        "unexpected errors are not swallowed silently.",
        ("Consider what happens to unexpected errors inside a `catch` handler.",),
        start,
        end,
        "exceptions",
        "hard",
    )


def _js_interface_question(path: str, node: Node, data: bytes, category: Category) -> Draft | None:
    name = _node_text(node.child_by_field_name("name"), data) or "this interface"
    start, end = _node_lines(node)
    if category == "explain":
        return Draft(
            f"What does `interface {name}` in `{path}` define?",
            "A compile-time structural contract describing the expected shape of matching values.",
            (
                "A runtime class that can be instantiated with `new`.",
                "A runtime validator that rejects malformed JSON automatically.",
                "A module import that loads external code at startup.",
            ),
            f"TypeScript interfaces like `{name}` check structural compatibility at compile time.",
            ("Distinguish TypeScript type declarations from runtime JavaScript values.",),
            start,
            min(end, start + 6),
            "type-annotations",
            "easy",
        )
    return Draft(
        f"What happens to `interface {name}` in `{path}` when TypeScript compiles to JavaScript?",
        "It is erased at compile time, giving static checks without runtime overhead or runtime "
        "validation.",
        (
            "It emits a runtime schema check on every property read.",
            "It generates an ES6 class with getters for every field.",
            "It throws a TypeError automatically whenever an API response omits a field.",
        ),
        "TypeScript erases interfaces during emit; external data still needs explicit "
        "runtime validation if untrusted.",
        ("Consider what exists in the emitted JavaScript after compilation.",),
        start,
        min(end, start + 6),
        "type-annotations",
        "hard",
    )


def _js_type_annotation_question(path: str, node: Node, category: Category) -> Draft | None:
    start, end = _node_lines(node)
    if category == "explain":
        return Draft(
            f"What does the TypeScript type annotation at line {start} in `{path}` specify?",
            "The expected static type checked by the TypeScript compiler.",
            (
                "A runtime cast that coerces incoming values into that type.",
                "A default runtime value used when the variable is undefined.",
                "A runtime lock preventing mutation of the value.",
            ),
            "TypeScript type annotations describe expected types for static checking and tooling.",
            ("Separate static type checking from runtime JavaScript execution.",),
            start,
            end,
            "type-annotations",
            "easy",
        )
    return Draft(
        f"What limitation applies to the TypeScript type annotation at line {start} in `{path}` "
        "at runtime?",
        "It is erased at compile time and does not validate untrusted runtime inputs on its own.",
        (
            "It slows down every function call with reflection checks.",
            "It prevents JavaScript callers from passing arguments at runtime.",
            "It automatically parses strings into numbers or objects.",
        ),
        "Type annotations are checked statically and erased from emitted JavaScript.",
        ("Think about what remains after TypeScript strips types.",),
        start,
        end,
        "type-annotations",
        "hard",
    )


def _js_generator_question(path: str, node: Node, category: Category) -> Draft | None:
    start, end = _node_lines(node)
    is_async = any(child.type == "async" for child in node.children)
    if category == "explain":
        if is_async:
            return Draft(
                f"What does calling the async generator function at line {start} in `{path}` "
                "return?",
                "An async generator whose `.next()` calls return Promises, consumable with "
                "`for await...of`.",
                (
                    "An array containing every yielded value computed synchronously upfront.",
                    "A plain synchronous iterator whose `.next()` returns values without Promises.",
                    "Only the first yielded value directly, discarding the rest.",
                ),
                "Calling an `async function*` returns an `AsyncGenerator` object that yields "
                "values asynchronously as it is iterated.",
                ("Inspect both `async` and `*` on the generator declaration.",),
                start,
                start,
                "generators",
                "medium",
            )
        return Draft(
            f"What does calling the generator function at line {start} in `{path}` return?",
            "A generator iterator object that runs lazily as `.next()` is called.",
            (
                "An array containing every yielded value computed upfront.",
                "Only the first yielded value directly, discarding the rest.",
                "A Promise that resolves when all yields finish.",
            ),
            "Calling a `function*` generator returns a suspended iterator rather than "
            "executing its body to completion immediately.",
            ("Inspect the `function*` declaration syntax.",),
            start,
            start,
            "generators",
            "medium",
        )
    return Draft(
        f"What tradeoff follows from using a generator function at line {start} in `{path}`?",
        "It produces values lazily on demand without allocating a full array, but the iterator "
        "is single-pass.",
        (
            "It can be indexed randomly like an array without iterating.",
            "It runs every iteration step in parallel across worker threads.",
            "It caches all yielded values forever so it can be re-iterated automatically.",
        ),
        "Generators save memory by producing items lazily, at the cost of sequential "
        "single-pass consumption.",
        ("Compare a generator iterator with returning an eagerly built array.",),
        start,
        min(end, start + 5),
        "generators",
        "hard",
    )


def _js_yield_question(path: str, node: Node, category: Category) -> Draft | None:
    enclosing = _enclosing_js_function(node)
    if enclosing is not None and any(child.type == "async" for child in enclosing.children):
        return None
    start, end = _node_lines(node)
    if category == "explain":
        return Draft(
            f"What happens when execution reaches the `yield` expression at line {start} in "
            f"`{path}`?",
            "The generator pauses, emits the value to the iterator caller, and resumes on the "
            "next `.next()` call.",
            (
                "The generator terminates permanently and discards its local variables.",
                "The value is pushed onto a global queue without pausing execution.",
                "The expression converts the enclosing function into an `async` Promise.",
            ),
            "`yield` suspends the generator frame and delivers `{ value, done: false }` to the "
            "caller.",
            ("Contrast `yield` with `return` inside a generator.",),
            start,
            end,
            "generators",
            "medium",
        )
    return Draft(
        f"Why use `yield` at line {start} in `{path}` instead of collecting results into an "
        "array and returning once?",
        "It lets callers consume values incrementally and stop early without computing the "
        "remaining items.",
        (
            "It guarantees all values are computed before the caller reads the first item.",
            "It allows the function to mutate caller variables directly.",
            "It eliminates the need for iteration when reading the results.",
        ),
        "Yielding incrementally supports lazy pipelines and early termination.",
        ("Consider what happens if a caller only needs the first few items.",),
        start,
        end,
        "generators",
        "hard",
    )


def _js_component_composition_question(
    path: str, node: Node, data: bytes, category: Category
) -> Draft | None:
    child_jsx = next(
        (
            child
            for child in node.named_children
            if child.type in {"jsx_element", "jsx_self_closing_element"}
        ),
        None,
    )
    if child_jsx is None:
        return None
    parent_tag = _jsx_tag_name(node, data)
    child_tag = _jsx_tag_name(child_jsx, data)
    if not parent_tag or not child_tag:
        return None
    if not (parent_tag[0].isupper() or child_tag[0].isupper()):
        return None
    start, end = _node_lines(node)
    if category == "explain":
        return Draft(
            f"In `{path}`, what does nesting `<{child_tag}>` inside `<{parent_tag}>` express?",
            f"Component composition: `<{parent_tag}>` renders `<{child_tag}>` as part of its UI "
            "subtree.",
            (
                f"`<{child_tag}>` inherits JavaScript class methods from `<{parent_tag}>`.",
                f"`<{parent_tag}>` executes `<{child_tag}>` only after the page unloads.",
                f"`<{child_tag}>` replaces `<{parent_tag}>` in the component tree.",
            ),
            f"JSX nesting composes `<{child_tag}>` inside `<{parent_tag}>`'s rendered tree.",
            ("Look at how the opening and closing JSX elements wrap the nested element.",),
            start,
            min(end, start + 6),
            "component-composition",
            "easy",
        )
    return Draft(
        f"Why compose `<{parent_tag}>` with `<{child_tag}>` in `{path}` instead of inlining all "
        "markup in one block?",
        "It keeps UI responsibilities modular and reusable, at the cost of passing props or "
        "children across boundaries.",
        (
            "It prevents React from re-rendering child elements when props change.",
            "It removes the need for any state management in the application.",
            "It compiles nested JSX into separate network requests automatically.",
        ),
        "Component composition breaks complex UI trees into focused, reusable units.",
        ("Think about modularity versus prop/children coordination.",),
        start,
        min(end, start + 6),
        "component-composition",
        "medium",
    )


def _jsx_tag_name(node: Node, data: bytes) -> str:
    if node.type == "jsx_self_closing_element":
        return _node_text(node.child_by_field_name("name"), data)
    opening = node.child_by_field_name("open_tag")
    if opening is not None:
        return _node_text(opening.child_by_field_name("name"), data)
    return ""


def _js_hook_or_route_question(
    path: str, node: Node, data: bytes, category: Category
) -> Draft | None:
    callee = node.child_by_field_name("function")
    if callee is None:
        return None
    callee_text = _node_text(callee, data)
    hook_name = callee_text.removeprefix("React.")
    start, end = _node_lines(node)

    if hook_name == "useState":
        if category == "explain":
            return Draft(
                f"What does calling `useState(...)` at line {start} in `{path}` provide to the "
                "component?",
                "A state value preserved across renders and a setter that schedules a re-render "
                "when updated.",
                (
                    "A plain local variable that resets to its initial value on every render.",
                    "A global browser cookie shared automatically across all tabs.",
                    "A synchronous DOM mutation that bypasses React rendering.",
                ),
                "`useState` stores component state across renders and triggers re-renders via "
                "its setter.",
                ("Recall the two elements returned by `useState`.",),
                start,
                end,
                "state-management",
                "easy",
            )
        return Draft(
            f"Why store this value with `useState` at line {start} in `{path}` instead of a "
            "plain `let` variable?",
            "A plain local variable resets on every render and mutating it does not notify React "
            "to re-render.",
            (
                "A `let` variable cannot hold strings or objects inside a function.",
                "`useState` persists data automatically in a backend database.",
                "`useState` prevents the component from ever re-rendering.",
            ),
            "React tracks state updates through `useState` setters so the UI stays in sync with "
            "state.",
            ("Compare what happens across renders for a local variable versus React state.",),
            start,
            end,
            "state-management",
            "medium",
        )

    if hook_name == "useReducer":
        if category == "explain":
            return Draft(
                f"What does `useReducer(...)` at line {start} in `{path}` return for managing "
                "state?",
                "The current state and a `dispatch` function that transitions state through the "
                "reducer.",
                (
                    "A direct mutable reference that updates without re-rendering.",
                    "A Promise that resolves after the next network fetch.",
                    "An array of all previous render outputs.",
                ),
                "`useReducer` pairs component state with a `dispatch` function that feeds "
                "actions to a reducer.",
                ("Look at how reducer state transitions are triggered.",),
                start,
                end,
                "state-management",
                "medium",
            )
        return Draft(
            f"When is `useReducer` at line {start} in `{path}` preferable to several independent "
            "`useState` calls?",
            "When state updates involve related fields or transitions that depend on previous "
            "state.",
            (
                "When you want to mutate state in place without triggering a render.",
                "When the component has no dynamic state at all.",
                "When you need to bypass React's render cycle completely.",
            ),
            "A reducer centralizes complex or interdependent state transitions in one "
            "predictable function.",
            ("Compare coordinated state transitions with independent setters.",),
            start,
            end,
            "state-management",
            "hard",
        )

    if hook_name == "useEffect":
        args = node.child_by_field_name("arguments")
        arg_nodes = list(args.named_children) if args is not None else []
        deps = arg_nodes[1] if len(arg_nodes) >= 2 else None
        if category == "explain":
            if deps is not None and deps.type == "array" and not deps.named_children:
                return Draft(
                    f"With an empty dependency array `[]` on `useEffect` at line {start} in "
                    f"`{path}`, "
                    "when does React run the effect?",
                    "After the component mounts (with any cleanup running on unmount), not on "
                    "every re-render.",
                    (
                        "Synchronously before the first JSX return value is computed.",
                        "On every state update regardless of dependencies.",
                        "Never, because an empty array disables the effect.",
                    ),
                    "An empty dependency array tells React the effect does not depend on reactive "
                    "values from render, so it runs on mount and cleans up on unmount.",
                    ("Inspect the second argument passed to `useEffect`.",),
                    start,
                    min(end, start + 5),
                    "react-effects",
                    "medium",
                )
            if deps is not None:
                if deps.type == "array":
                    return Draft(
                        f"What role does the dependency array on `useEffect` at line {start} in "
                        f"`{path}` serve?",
                        "It tells React to re-run the effect after renders where any listed "
                        "dependency changed.",
                        (
                            "It passes those values as arguments into the effect callback.",
                            "It prevents the listed values from ever changing.",
                            "It causes the effect to run before React commits the DOM.",
                        ),
                        "React compares each item in the dependency array between renders to "
                        "decide whether to clean up the previous effect and re-run it.",
                        ("Check how React uses the second argument to `useEffect`.",),
                        start,
                        min(end, start + 5),
                        "react-effects",
                        "medium",
                    )
                return None
            return Draft(
                f"When `useEffect` at line {start} in `{path}` has no dependency array, when "
                "does it run?",
                "After every committed render of the component.",
                (
                    "Only once when the module is first imported.",
                    "Only when the component throws an error.",
                    "Before the component function body starts executing.",
                ),
                "Without a dependency array, React runs the effect after every committed render.",
                ("Notice whether a second argument is passed to `useEffect`.",),
                start,
                min(end, start + 5),
                "react-effects",
                "medium",
            )
        return Draft(
            f"Why place external synchronization inside `useEffect` at line {start} in `{path}` "
            "instead of directly in the render body?",
            "Render should stay pure; `useEffect` runs after commit and supports cleanup.",
            (
                "JavaScript syntax forbids calling functions inside a component body.",
                "`useEffect` executes on a background server instead of the browser.",
                "`useEffect` guarantees the side effect will never need cleanup.",
            ),
            "Keeping side effects in `useEffect` prevents render-time side effects and lets "
            "React run cleanup when dependencies change or the component unmounts.",
            ("Contrast pure rendering with post-commit side effects.",),
            start,
            min(end, start + 5),
            "react-effects",
            "hard",
        )

    # Express / router HTTP route registration: app.get("/path", handler)
    if callee.type == "member_expression":
        prop = _node_text(callee.child_by_field_name("property"), data)
        obj = _node_text(callee.child_by_field_name("object"), data)
        args = node.child_by_field_name("arguments")
        arg_nodes = list(args.named_children) if args is not None else []
        receiver = obj.rsplit(".", 1)[-1]
        is_router_receiver = receiver.lower() not in HTTP_CLIENT_NAMES and (
            receiver in JS_ROUTER_NAMES or receiver.endswith(("Router", "router", "App", "app"))
        )
        has_handler = len(arg_nodes) >= 2 and (
            any(arg.type in {"arrow_function", "function_expression"} for arg in arg_nodes[1:])
            or (
                arg_nodes[-1].type in {"identifier", "member_expression"}
                and arg_nodes[1].type != "object"
            )
        )
        if (
            is_router_receiver
            and has_handler
            and prop in JS_ROUTE_METHODS
            and arg_nodes[0].type == "string"
        ):
            route_path = _short_snippet(_node_text(arg_nodes[0], data), 40)
            short_obj = _short_snippet(obj, 32)
            if route_path and short_obj and len(route_path) >= 2 and route_path[1] == "/":
                if category == "explain":
                    return Draft(
                        f"What does `{short_obj}.{prop}({route_path}, ...)` at line {start} in "
                        f"`{path}` register?",
                        f"A route handler for incoming HTTP `{prop.upper()}` requests matching "
                        f"{route_path}.",
                        (
                            f"An outbound HTTP `{prop.upper()}` request sent immediately on "
                            "startup.",
                            "A static type definition erased at compile time.",
                            "A database migration script for the matching table.",
                        ),
                        f"Calling `{short_obj}.{prop}({route_path}, ...)` binds a handler to "
                        f"HTTP `{prop.upper()}` requests for that route path.",
                        ("Look at the HTTP method name and the leading-slash path literal.",),
                        start,
                        start,
                        "http-routing",
                        "easy",
                    )
                return Draft(
                    f"What tradeoff follows from registering `{prop.upper()} {route_path}` "
                    "directly "
                    f"on `{short_obj}` in `{path}`?",
                    "The HTTP method and path are explicit in one place, while coupling this "
                    "file to the router.",
                    (
                        "It automatically validates every request body against a TypeScript "
                        "interface.",
                        "It prevents the handler from invoking helper functions in other modules.",
                        "It allows any HTTP method to match the route regardless of the method "
                        "name.",
                    ),
                    "Declarative route registration makes endpoint wiring visible while tying the "
                    "registration site to the web framework's router API.",
                    ("Consider readability of route wiring versus framework coupling.",),
                    start,
                    start,
                    "http-routing",
                    "medium",
                )
    return None


def _js_module_question(path: str, node: Node, data: bytes, category: Category) -> Draft | None:
    start, end = _node_lines(node)
    if node.type == "import_statement":
        source_node = node.child_by_field_name("source")
        specifier = _node_text(source_node, data)
        if not specifier:
            return None
        if category == "explain":
            return Draft(
                f"What does the `import` statement referencing {specifier} at line {start} in "
                f"`{path}` do?",
                f"It declares a static module dependency on {specifier} and binds its imported "
                "exports locally.",
                (
                    f"It copies and rewrites {specifier} into `{path}` on disk.",
                    f"It exposes all local variables of `{path}` to {specifier}.",
                    "It only acts as a comment and has no effect on module resolution.",
                ),
                f"ES module `import` statements declare explicit dependencies on {specifier}.",
                ("Inspect the module specifier string after `from`.",),
                start,
                end,
                "modules",
                "easy",
            )
        return Draft(
            f"What benefit follows from using an explicit ES `import` from {specifier} in "
            f"`{path}`?",
            "Dependencies are statically analyzable and scoped to the module rather than relying "
            "on globals.",
            (
                "It guarantees the imported module has zero runtime side effects.",
                "It allows importing private non-exported local variables from the target file.",
                "It removes the need for the target module to exist at runtime.",
            ),
            "Static ES module imports make dependency edges explicit for both readers and tools.",
            ("Compare explicit module imports with implicit global variables.",),
            start,
            end,
            "modules",
            "medium",
        )
    if node.type == "export_statement":
        if category == "explain":
            return Draft(
                f"What does the `export` statement at line {start} in `{path}` establish?",
                f"It exposes the declared binding as part of `{path}`'s public module interface.",
                (
                    "It makes every variable in the file globally mutable without importing.",
                    "It marks the symbol as private to this file only.",
                    "It executes the exported function automatically when the file loads.",
                ),
                "An `export` statement explicitly defines what other modules may import from "
                "this file.",
                ("Distinguish module-private declarations from exported ones.",),
                start,
                start,
                "modules",
                "easy",
            )
        return Draft(
            f"Why explicitly `export` selected symbols in `{path}` instead of sharing state via "
            "globals?",
            "It defines a clear module boundary so callers only depend on the intended public "
            "surface.",
            (
                "Exported symbols are automatically immutable in JavaScript.",
                "Exporting a symbol prevents it from being used inside the same file.",
                "Exports are only available inside TypeScript and fail in JavaScript.",
            ),
            "Explicit exports keep internal helpers private while documenting the module's API.",
            ("Think about encapsulation across module boundaries.",),
            start,
            start,
            "modules",
            "medium",
        )
    return None


def _js_closure_question(path: str, node: Node, data: bytes, category: Category) -> Draft | None:
    enclosing = _enclosing_js_function(node)
    if enclosing is None:
        return None
    outer_bindings = _js_bound_identifiers(enclosing, data, include_nested=False)
    if not outer_bindings:
        return None
    inner_bindings = _js_bound_identifiers(node, data, include_nested=True)
    body = node.child_by_field_name("body")
    if body is None:
        return None
    reserved = {"this", "arguments", "undefined", "super"}
    free_vars = sorted(
        (_js_referenced_identifiers(body, data) & (outer_bindings - inner_bindings)) - reserved
    )
    if not free_vars:
        return None
    captured = free_vars[0]
    start, end = _node_lines(node)
    if category == "explain":
        return Draft(
            f"The nested function at line {start} in `{path}` references `{captured}` from its "
            "enclosing function. How does JavaScript resolve it?",
            f"Through a closure: it retains lexical access to `{captured}` from the enclosing "
            "scope.",
            (
                f"It always reads a global `window.{captured}` property instead of the outer "
                "scope.",
                f"It copies `{captured}` only if it is passed again as an explicit parameter.",
                "It throws a ReferenceError as soon as the outer function returns.",
            ),
            f"Because `{captured}` is bound in the enclosing function and referenced inside the "
            "nested function, JavaScript forms a closure over that lexical binding.",
            ("Check where the referenced identifier is declared relative to this function.",),
            start,
            min(end, start + 5),
            "closures",
            "medium",
        )
    return Draft(
        f"What tradeoff comes with the nested function at line {start} in `{path}` capturing "
        f"`{captured}` via a closure?",
        f"It preserves access to `{captured}` without extra parameters, while coupling the "
        "function to that outer binding.",
        (
            f"It freezes `{captured}` so the outer function can never reassign it.",
            "It prevents the nested function from being returned or passed as a callback.",
            "It forces the outer function to become asynchronous.",
        ),
        f"Closures keep helper callbacks concise by capturing `{captured}`, at the cost of "
        "retaining the enclosing scope's binding.",
        ("Compare capturing an outer variable with passing it explicitly.",),
        start,
        min(end, start + 5),
        "closures",
        "hard",
    )


def _enclosing_js_function(node: Node) -> Node | None:
    current = node.parent
    while current is not None:
        if current.type in {
            "function_declaration",
            "function_expression",
            "arrow_function",
            "method_definition",
        }:
            return current
        current = current.parent
    return None


def _js_bound_identifiers(fn_node: Node, data: bytes, *, include_nested: bool = False) -> set[str]:
    names: set[str] = set()
    params = fn_node.child_by_field_name("parameters")
    if params is not None:
        _collect_pattern_identifiers(params, data, names)
    param = fn_node.child_by_field_name("parameter")
    if param is not None and param.type == "identifier":
        names.add(_node_text(param, data))
    body = fn_node.child_by_field_name("body")
    if body is not None and body.type == "statement_block":
        if not include_nested:
            for child in body.named_children:
                if child.type in {"lexical_declaration", "variable_declaration"}:
                    for decl in child.named_children:
                        if decl.type == "variable_declarator":
                            lhs = decl.child_by_field_name("name")
                            if lhs is not None:
                                _collect_pattern_identifiers(lhs, data, names)
        else:
            stack = list(body.named_children)
            while stack:
                current = stack.pop()
                if current.type in {"lexical_declaration", "variable_declaration"}:
                    for decl in current.named_children:
                        if decl.type == "variable_declarator":
                            lhs = decl.child_by_field_name("name")
                            if lhs is not None:
                                _collect_pattern_identifiers(lhs, data, names)
                    continue
                if current.type == "catch_clause":
                    catch_param = current.child_by_field_name("parameter")
                    if catch_param is not None:
                        _collect_pattern_identifiers(catch_param, data, names)
                elif current.type in {"function_declaration", "class_declaration"}:
                    decl_name = current.child_by_field_name("name")
                    if decl_name is not None:
                        names.add(_node_text(decl_name, data))
                    continue
                elif current.type in {"function_expression", "arrow_function", "class"}:
                    continue
                stack.extend(current.named_children)
    return {name for name in names if name}


def _collect_pattern_identifiers(node: Node, data: bytes, out: set[str]) -> None:
    stack = [node]
    while stack:
        current = stack.pop()
        if current.type in {"identifier", "shorthand_property_identifier_pattern"}:
            out.add(_node_text(current, data))
            continue
        if current.type == "pair_pattern":
            value = current.child_by_field_name("value")
            if value is not None:
                stack.append(value)
            continue
        if current.type == "required_parameter" or current.type == "optional_parameter":
            pattern = current.child_by_field_name("pattern")
            if pattern is not None:
                stack.append(pattern)
            continue
        if current.type in {"assignment_pattern", "object_assignment_pattern", "rest_pattern"}:
            left = current.child_by_field_name("left")
            if left is not None:
                stack.append(left)
            elif current.named_children:
                stack.append(current.named_children[0])
            continue
        if current.type in {"formal_parameters", "object_pattern", "array_pattern"}:
            stack.extend(current.named_children)


def _js_referenced_identifiers(root: Node, data: bytes) -> set[str]:
    names: set[str] = set()
    stack = [root]
    while stack:
        current = stack.pop()
        if current.type == "identifier":
            parent = current.parent
            if parent is not None and parent.type == "member_expression":
                if parent.child_by_field_name("property") == current:
                    continue
            if parent is not None and parent.type == "pair":
                if parent.child_by_field_name("key") == current:
                    continue
            names.add(_node_text(current, data))
            continue
        if current.type in {
            "function_declaration",
            "function_expression",
            "arrow_function",
            "class_declaration",
            "class",
        }:
            continue
        stack.extend(current.named_children)
    return names


def _js_arithmetic(
    path: str, node: Node, data: bytes, category: Category, difficulty: Difficulty
) -> Draft | None:
    if any(child.type == "async" for child in node.children):
        return None
    return_type = node.child_by_field_name("return_type")
    if return_type is not None and not _is_ts_number_annotation(return_type, data):
        return None
    params = _js_simple_params(node, data)
    if params is None or not 1 <= len(params) <= 3:
        return None
    body = node.child_by_field_name("body")
    if body is None:
        return None
    if body.type == "statement_block":
        statements = [c for c in body.named_children if c.type != "comment"]
        if len(statements) != 1 or statements[0].type != "return_statement":
            return None
        ret_stmt = statements[0]
        expr = ret_stmt.named_children[0] if ret_stmt.named_children else None
        ref_node = ret_stmt
    else:
        expr = body
        ref_node = body
    if expr is None:
        return None
    while expr.type == "parenthesized_expression" and expr.named_children:
        expr = expr.named_children[0]
    if expr.type != "binary_expression":
        return None
    op_node = expr.child_by_field_name("operator")
    op_label = _node_text(op_node, data)
    if op_node is None or op_label not in JS_OPERATORS:
        return None
    if _js_node_count(expr, 23) >= 23:
        return None

    values = dict(zip(params, INPUTS[difficulty], strict=False))
    try:
        left = _js_integer(expr.child_by_field_name("left"), data, values)
        right = _js_integer(expr.child_by_field_name("right"), data, values)
        predicted = JS_OPERATORS[op_label](left, right)
    except ValueError:
        return None
    if abs(predicted) > 10**12:
        return None

    name = _js_function_name(node, data)
    subject = f"`{name}` in `{path}`" if name else f"the function in `{path}`"
    args_text = ", ".join(f"{key} = {value}" for key, value in values.items())
    start, end = _node_lines(ref_node)

    if category == "predict":
        return Draft(
            f"For {subject}, what integer does the referenced return expression produce "
            f"with {args_text}?",
            str(predicted),
            tuple(str(value) for value in (predicted - 1, predicted + 1, predicted + 2)),
            f"Substitute the input into each operand. The operands evaluate to {left} and "
            f"{right}, and {left} {op_label} {right} produces {predicted}.",
            ("Apply standard operator precedence to the expression.",),
            start,
            end,
            "functions",
            difficulty,
        )

    # Re-evaluate actual rewritten expression for every candidate operator to avoid
    # precedence lies and ambiguous distractors.
    rewritten_results: dict[str, int | float | None] = {}
    for candidate in ("+", "-", "*", "/"):
        if candidate == op_label:
            continue
        rewritten_results[candidate] = _js_eval_rewritten(expr, op_node, data, candidate, values)
        if rewritten_results[candidate] == predicted:
            return None

    for alternate in ("+", "-", "*"):
        if alternate == op_label:
            continue
        faulty = rewritten_results.get(alternate)
        if isinstance(faulty, int) and faulty != predicted:
            return Draft(
                f"A hypothetical edit to {subject} replaced the outermost return operator "
                f"with `{alternate}`. For {args_text}, it returns {faulty} instead of "
                f"{predicted}. Which operator restores the pinned implementation?",
                op_label,
                tuple(label for label in ("+", "-", "*", "/") if label != op_label),
                f"The pinned line applies `{op_label}` to the two operands. Restoring "
                f"that operator makes this input return {predicted}.",
                ("Compare the outermost operator with the original referenced line.",),
                start,
                end,
                "functions",
                difficulty,
            )
    return None


def _is_ts_number_annotation(type_ann: Node, data: bytes) -> bool:
    text = _node_text(type_ann, data).lstrip(":").strip()
    return text == "number"


def _js_eval_rewritten(
    expr: Node, op_node: Node, data: bytes, alternate: str, values: dict[str, int]
) -> int | float | None:
    rel_start = op_node.start_byte - expr.start_byte
    rel_end = op_node.end_byte - expr.start_byte
    raw_expr = data[expr.start_byte : expr.end_byte]
    rewritten = raw_expr[:rel_start] + alternate.encode("utf-8") + raw_expr[rel_end:]
    parsed = Parser(GRAMMARS[Language.JAVASCRIPT]).parse(rewritten)
    if parsed.root_node.has_error or not parsed.root_node.named_children:
        return None
    stmt = parsed.root_node.named_children[0]
    target = stmt.named_children[0] if stmt.type == "expression_statement" else stmt
    try:
        return _js_number_eval(target, rewritten, values)
    except (ValueError, ZeroDivisionError):
        return None


def _js_number_eval(node: Node | None, data: bytes, values: dict[str, int]) -> int | float:
    if node is None:
        raise ValueError("Missing operand.")
    while node.type == "parenthesized_expression" and node.named_children:
        node = node.named_children[0]
    if node.type == "identifier":
        name = _node_text(node, data)
        if name in values:
            return values[name]
    if node.type == "number":
        raw = _node_text(node, data)
        if raw.isdigit():
            val = int(raw)
            if abs(val) <= 10**6:
                return val
    if node.type == "unary_expression":
        op = _node_text(node.child_by_field_name("operator"), data)
        if op == "-":
            return -_js_number_eval(node.child_by_field_name("argument"), data, values)
    if node.type == "binary_expression":
        op = _node_text(node.child_by_field_name("operator"), data)
        lhs = _js_number_eval(node.child_by_field_name("left"), data, values)
        rhs = _js_number_eval(node.child_by_field_name("right"), data, values)
        if op == "/":
            if rhs == 0:
                raise ZeroDivisionError("Division by zero.")
            return lhs / rhs
        if op in JS_OPERATORS:
            result = JS_OPERATORS[op](lhs, rhs)
            if abs(result) <= 10**12:
                return result
    raise ValueError("Expression outside numeric subset.")


def _js_simple_params(node: Node, data: bytes) -> list[str] | None:
    single = node.child_by_field_name("parameter")
    if single is not None:
        return [_node_text(single, data)] if single.type == "identifier" else None
    params = node.child_by_field_name("parameters")
    if params is None:
        return None
    names: list[str] = []
    for child in params.named_children:
        if child.type == "identifier":
            names.append(_node_text(child, data))
        elif child.type == "required_parameter":
            if child.child_by_field_name("value") is not None:
                return None
            type_ann = next((c for c in child.named_children if c.type == "type_annotation"), None)
            if type_ann is not None and not _is_ts_number_annotation(type_ann, data):
                return None
            pattern = child.child_by_field_name("pattern")
            if pattern is None or pattern.type != "identifier":
                return None
            names.append(_node_text(pattern, data))
        else:
            return None
    return names


def _js_function_name(node: Node, data: bytes) -> str | None:
    name_node = node.child_by_field_name("name")
    if name_node is not None:
        return _node_text(name_node, data) or None
    parent = node.parent
    if parent is not None and parent.type == "variable_declarator":
        binding = parent.child_by_field_name("name")
        if binding is not None and binding.type == "identifier":
            return _node_text(binding, data) or None
    return None


def _js_node_count(node: Node, limit: int) -> int:
    count = 0
    stack = [node]
    while stack and count < limit:
        current = stack.pop()
        count += 1
        stack.extend(current.named_children)
    return count


def _js_integer(node: Node | None, data: bytes, values: dict[str, int]) -> int:
    if node is None:
        raise ValueError("Missing operand.")
    while node.type == "parenthesized_expression" and node.named_children:
        node = node.named_children[0]
    if node.type == "identifier":
        name = _node_text(node, data)
        if name in values:
            return values[name]
    if node.type == "number":
        raw = _node_text(node, data)
        if raw.isdigit():
            val = int(raw)
            if abs(val) <= 10**6:
                return val
    if node.type == "unary_expression":
        op = _node_text(node.child_by_field_name("operator"), data)
        if op == "-":
            return -_js_integer(node.child_by_field_name("argument"), data, values)
    if node.type == "binary_expression":
        op = _node_text(node.child_by_field_name("operator"), data)
        if op in JS_OPERATORS:
            result = JS_OPERATORS[op](
                _js_integer(node.child_by_field_name("left"), data, values),
                _js_integer(node.child_by_field_name("right"), data, values),
            )
            if abs(result) <= 10**12:
                return result
    raise ValueError("The source expression is outside the safe integer subset.")


def _manifest_drafts(
    source: SourceFile,
    category: Category,
    difficulty: Difficulty,
    concept_id: str | None = None,
) -> list[Draft]:
    if category not in EXPLAIN_AND_DEFEND or concept_id not in {None, "dependency-management"}:
        return []
    name = PurePosixPath(source.path.replace("\\", "/")).name
    packages: list[str] = []
    if name == "package.json":
        try:
            payload = json.loads(source.text)
        except (json.JSONDecodeError, RecursionError, ValueError):
            return []
        if isinstance(payload, dict):
            for section in ("dependencies", "devDependencies", "peerDependencies"):
                block = payload.get(section)
                if isinstance(block, dict):
                    packages.extend(str(pkg) for pkg in block.keys())
    elif name == "pyproject.toml":
        try:
            payload = tomllib.loads(source.text)
        except (tomllib.TOMLDecodeError, RecursionError, ValueError):
            return []
        project = payload.get("project")
        if isinstance(project, dict) and isinstance(project.get("dependencies"), list):
            for spec in project["dependencies"]:
                if isinstance(spec, str):
                    pkg = re.split(r"[\s\[<>=!~;,]", spec.strip(), maxsplit=1)[0]
                    if pkg:
                        packages.append(pkg)
        tool = payload.get("tool")
        if isinstance(tool, dict) and isinstance(tool.get("poetry"), dict):
            deps = tool["poetry"].get("dependencies")
            if isinstance(deps, dict):
                packages.extend(str(pkg) for pkg in deps.keys() if pkg != "python")

    unique_packages = [pkg for pkg in dict.fromkeys(packages) if _short_snippet(pkg, 48)]
    if not unique_packages:
        return []

    pkg = unique_packages[0]
    line = _find_manifest_package_line(source.text, name, pkg)
    present_lower = {item.lower() for item in unique_packages}
    distractors = tuple(item for item in MANIFEST_DISTRACTORS if item.lower() not in present_lower)[
        :3
    ]
    if len(distractors) < 3:
        return []

    if category == "explain":
        draft = Draft(
            f"Which external package is explicitly declared in `{source.path}`?",
            pkg,
            distractors,
            f"`{source.path}` line {line} explicitly declares `{pkg}` as a project dependency.",
            (f"Inspect the dependency list around line {line} in `{source.path}`.",),
            line,
            line,
            "dependency-management",
            "easy",
        )
    else:
        draft = Draft(
            f"Why declare `{pkg}` explicitly in `{source.path}` instead of assuming it is "
            "pre-installed?",
            "Explicit manifest declarations make installs reproducible across machines and CI.",
            (
                "Manifest files automatically rewrite source imports at runtime.",
                "Declaring a package prevents it from having transitive dependencies.",
                "Package manifests are only used for documentation and ignored by installers.",
            ),
            f"Declaring `{pkg}` in `{source.path}` pins the project's dependency boundary so "
            "tooling can resolve and install it consistently.",
            ("Think about how a fresh environment installs project dependencies.",),
            line,
            line,
            "dependency-management",
            "medium",
        )
    return _order_by_difficulty([draft], difficulty)


def _find_manifest_package_line(text: str, manifest_name: str, pkg: str) -> int:
    lines = text.splitlines()
    if manifest_name == "package.json":
        section_pattern = re.compile(r'"(?:dev|peer)?[Dd]ependencies"\s*:')
        key_pattern = re.compile(rf'"{re.escape(pkg)}"\s*:')
        in_deps = False
        for index, line in enumerate(lines, 1):
            section_match = section_pattern.search(line)
            if section_match:
                in_deps = True
                tail = line[section_match.end() :]
                if key_pattern.search(tail):
                    return index
                if "}" in tail:
                    in_deps = False
                continue
            if in_deps:
                if key_pattern.search(line):
                    return index
                if "}" in line:
                    in_deps = False
    elif manifest_name == "pyproject.toml":
        dep_header = re.compile(r"^\s*(?:dependencies\s*=|\[tool\.poetry\.dependencies\])")
        quoted_pkg = re.compile(rf'["\']{re.escape(pkg)}(?:[\s\[<>=!~;,"\'\]])')
        poetry_pkg = re.compile(rf"^\s*{re.escape(pkg)}\s*=")
        in_deps = False
        for index, line in enumerate(lines, 1):
            if dep_header.search(line):
                in_deps = True
            if in_deps and (quoted_pkg.search(line) or poetry_pkg.search(line)):
                return index
    return 1


def _line_range(node: ast.AST) -> tuple[int, int]:
    start = getattr(node, "lineno", 1)
    return start, getattr(node, "end_lineno", None) or start


def _function_question(
    path: str, node: ast.FunctionDef | ast.AsyncFunctionDef, category: Category
) -> Draft | None:
    subject = f"`{node.name}` in `{path}`"
    if (
        isinstance(node, ast.AsyncFunctionDef)
        and not node.decorator_list
        and not _contains_yield(node)
    ):
        if category == "explain":
            return Draft(
                f"What happens when you call {subject} without awaiting or scheduling it?",
                "The call creates a coroutine object. The coroutine body has not run yet.",
                (
                    "The body runs to completion and the call returns its result.",
                    "The event loop automatically schedules the coroutine as a task.",
                    "The call runs up to the first await and returns its value.",
                ),
                "The definition uses async def without yield, so calling it creates a coroutine. "
                "Execution requires awaiting it or scheduling it in a task.",
                ("Inspect the keyword in front of def.", "Distinguish a coroutine from a task."),
                node.lineno,
                node.lineno,
                "async",
                "easy",
            )
        if category == "defend":
            return Draft(
                f"What tradeoff follows from defining {subject} with `async def`?",
                "It can suspend at `await` points without blocking the event loop, while callers "
                "must await or schedule it.",
                (
                    "It runs automatically on a separate CPU core in parallel.",
                    "Callers can consume its return value synchronously without awaiting.",
                    "It prevents exceptions inside the body from reaching callers.",
                ),
                "Using `async def` enables cooperative concurrency at `await` points, "
                "at the cost of an asynchronous calling contract.",
                ("Consider what callers must do differently for an `async def` function.",),
                node.lineno,
                node.lineno,
                "async",
                "hard",
            )

    if category in {"explain", "defend"} and node.args.kwonlyargs:
        parameter = node.args.kwonlyargs[0]
        name = parameter.arg
        if category == "explain":
            return Draft(
                f"How must callers pass an explicit value for `{name}` to {subject}?",
                f"Pass it by keyword as {name}=value.",
                (
                    "Pass it as the first positional argument.",
                    "Pass it as the last positional argument.",
                    "Pass it from a module-level variable instead of a call.",
                ),
                f"`{name}` appears in the keyword-only part of the signature.",
                ("Check the placement of the parameter relative to the asterisk.",),
                node.lineno,
                parameter.lineno,
                "functions",
                "medium",
            )

        return Draft(
            f"What tradeoff follows from making `{name}` keyword-only in {subject}?",
            "Callers name the setting explicitly, but cannot pass it positionally.",
            (
                "Callers can only set its value by passing a positional argument.",
                "Python enforces the annotated type at runtime.",
                "The function can accept unlimited positional arguments.",
            ),
            f"A keyword-only setting such as `{name}` makes configuration explicit at the "
            "call site at the cost of requiring a keyword.",
            ("Compare the two ways Python binds arguments to a signature.",),
            node.lineno,
            parameter.lineno,
            "functions",
            "medium",
        )

    if category == "explain" and isinstance(node, ast.FunctionDef):
        returns = [item for item in _local_nodes(node) if isinstance(item, ast.Return)]
        if len(returns) == 1 and isinstance(returns[0].value, ast.Name):
            name = returns[0].value.id
            return Draft(
                f"Which value does the referenced return statement in {subject} pass back?",
                f"The current value bound to {name}.",
                (
                    f"A copy of {name} produced automatically by Python.",
                    f"The source spelling of the name {name}, as a string.",
                    "An implicit None value.",
                ),
                f"The return statement loads the variable {name} and returns its value.",
                ("Read the expression after the return keyword.",),
                *_line_range(returns[0]),
                "functions",
                "easy",
            )
        if not returns and not _contains_yield(node):
            return Draft(
                f"If {subject} reaches the end without raising, what does it return?",
                "None",
                ("False", "The result of its last expression", "An empty tuple"),
                "Python returns None when control reaches the end of a function without return.",
                ("Look for a return statement in this function's own body.",),
                *_line_range(node),
                "functions",
                "easy",
            )
    if category == "defend" and isinstance(node, ast.FunctionDef) and not _contains_yield(node):
        if node.args.defaults:
            default_param = node.args.args[-len(node.args.defaults)].arg
            return Draft(
                f"What must callers and authors keep in mind about the default parameter "
                f"`{default_param}` in {subject}?",
                "Default values are evaluated once at function definition time, "
                "so defaults should stay immutable.",
                (
                    "Default values are re-evaluated fresh from scratch on every call.",
                    "Parameters with defaults can only be passed positionally.",
                    "Python freezes any mutable default object into a tuple automatically.",
                ),
                f"Python evaluates default expressions like `{default_param}`'s default when "
                "`def` runs, not on each invocation.",
                ("Recall when Python evaluates default parameter expressions.",),
                node.lineno,
                node.lineno,
                "functions",
                "hard",
            )
        return Draft(
            f"Why encapsulate this behavior in the named function {subject} instead of "
            "repeating it inline?",
            "It gives the operation a reusable name and clear parameter boundary, "
            "at the cost of an extra call indirection.",
            (
                "Named functions cannot access parameters passed by callers.",
                "Python inlines all function bodies at import time with no stack frame.",
                "Defining a function prevents its body from raising exceptions.",
            ),
            f"Extracting `{node.name}` creates a named, testable unit of behavior behind "
            "an explicit signature.",
            ("Consider reuse, readability, and call-boundary clarity.",),
            node.lineno,
            node.lineno,
            "functions",
            "easy",
        )
    return None


def _python_return_annotation_question(
    path: str, node: ast.FunctionDef | ast.AsyncFunctionDef, category: Category
) -> Draft | None:
    if node.returns is None:
        return None
    subject = f"`{node.name}` in `{path}`"
    if category == "explain":
        annotation = _short_snippet(ast.unparse(node.returns))
        if annotation is None:
            return None
        return Draft(
            f"What does the return annotation `-> {annotation}` on {subject} communicate?",
            f"The expected return type (`{annotation}`) for readers and static type checkers.",
            (
                f"Automatic runtime conversion of every return value to `{annotation}`.",
                "A runtime exception whenever a caller ignores the return value.",
                "That the function cannot return any value at runtime.",
            ),
            f"The `-> {annotation}` annotation documents the expected return type for "
            "static analysis without changing runtime behavior by itself.",
            ("Separate type annotations from runtime enforcement in Python.",),
            node.lineno,
            _line_range(node.returns)[1],
            "type-annotations",
            "easy",
        )
    if category == "defend":
        return Draft(
            f"What purpose can the return annotation of {subject} serve?",
            "It describes the expected result to readers and static tools.",
            (
                "It converts every returned value automatically before it is sent to callers.",
                "It prevents callers from invoking the function at runtime.",
                "It discards returned values that don't match the annotation.",
            ),
            "The annotation communicates an expected return type. Python does not enforce that "
            "type at runtime without additional code.",
            ("Separate type checking from execution of a Python function.",),
            node.lineno,
            _line_range(node.returns)[1],
            "type-annotations",
            "hard",
        )
    return None


def _python_param_annotation_question(
    path: str, node: ast.FunctionDef | ast.AsyncFunctionDef, category: Category
) -> Draft | None:
    annotated = next(
        (
            arg
            for arg in (*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs)
            if arg.annotation is not None
        ),
        None,
    )
    if annotated is None or annotated.annotation is None:
        return None
    ann_text = _short_snippet(ast.unparse(annotated.annotation))
    if ann_text is None:
        return None
    subject = f"`{node.name}` in `{path}`"
    if category == "explain":
        return Draft(
            f"What does the annotation `{annotated.arg}: {ann_text}` on {subject} declare?",
            f"The expected static type (`{ann_text}`) of `{annotated.arg}` for readers and type "
            "checkers.",
            (
                f"A runtime cast that converts `{annotated.arg}` into `{ann_text}` automatically.",
                f"A default value of `{ann_text}` when `{annotated.arg}` is omitted.",
                "A runtime lock preventing mutation of the argument.",
            ),
            f"Parameter annotations like `{annotated.arg}: {ann_text}` inform static type "
            "checkers and readers without enforcing types at runtime by default.",
            ("Inspect the `: Type` annotation on the parameter.",),
            node.lineno,
            _line_range(annotated.annotation)[1],
            "type-annotations",
            "easy",
        )
    return Draft(
        f"What limitation should you remember about `{annotated.arg}: {ann_text}` in {subject}?",
        "Python does not enforce parameter annotations at runtime unless external validation runs.",
        (
            "Annotated parameters cannot be passed by keyword.",
            "Type annotations make the function slower by checking types on every call.",
            "Annotated parameters become immutable inside the function body.",
        ),
        "Python stores annotations as metadata; runtime validation requires explicit checks "
        "or a validation library.",
        ("Distinguish static type checking from Python's runtime behavior.",),
        node.lineno,
        _line_range(annotated.annotation)[1],
        "type-annotations",
        "hard",
    )


def _python_ann_assign_question(path: str, node: ast.AnnAssign, category: Category) -> Draft | None:
    target = _short_snippet(ast.unparse(node.target), 32)
    annotation = _short_snippet(ast.unparse(node.annotation))
    if target is None or annotation is None:
        return None
    start, end = _line_range(node)
    if category == "explain":
        return Draft(
            f"What does `{target}: {annotation}` at line {start} in `{path}` specify?",
            f"An explicit type annotation declaring `{target}` as `{annotation}` for readers and "
            "static checkers.",
            (
                f"Automatic runtime enforcement that rejects non-`{annotation}` assignments.",
                f"A constant declaration preventing `{target}` from ever being reassigned.",
                "A runtime import of the annotated symbol.",
            ),
            f"Annotated assignments record `{annotation}` as the expected type of `{target}` "
            "without adding runtime type checks by themselves.",
            ("Check what Python does with variable type annotations at runtime.",),
            start,
            end,
            "type-annotations",
            "easy",
        )
    return Draft(
        f"Why annotate `{target}: {annotation}` explicitly at line {start} in `{path}`?",
        "It documents the intended type and lets static checkers catch mismatched assignments "
        "early.",
        (
            "It forces Python to allocate a fixed-size C struct in memory.",
            "It automatically validates values loaded from external files or JSON.",
            "It prevents subclasses or callers from reading the variable.",
        ),
        "Explicit variable annotations clarify intent and improve static type checking.",
        ("Think about static analysis benefits versus runtime guarantees.",),
        start,
        end,
        "type-annotations",
        "hard",
    )


def _python_await_question(path: str, node: ast.Await, category: Category) -> Draft | None:
    start, end = _line_range(node)
    if category == "explain":
        return Draft(
            f"What happens when execution reaches `await` at line {start} in `{path}`?",
            "The coroutine waits for the result, and can suspend if the awaitable is pending.",
            (
                "The entire Python process blocks until all background tasks exit.",
                "The awaited coroutine is discarded without running.",
                "Python spawns a new OS process to evaluate the expression.",
            ),
            "A pending awaitable can yield control. A finished one can return immediately.",
            ("Distinguish cooperative suspension from blocking the event loop.",),
            start,
            end,
            "async",
            "medium",
        )
    return Draft(
        f"What tradeoff follows from using `await` at line {start} in `{path}`?",
        "It keeps async control flow sequential and readable, while introducing an explicit "
        "suspension point.",
        (
            "It guarantees no other task can run while the coroutine waits.",
            "It prevents exceptions from the awaited call from propagating here.",
            "It allows calling the enclosing function synchronously without an event loop.",
        ),
        "Every `await` is a suspension point where other tasks may interleave on the event loop.",
        ("Consider both readability and interleaving at suspension points.",),
        start,
        end,
        "async",
        "hard",
    )


def _python_class_question(path: str, node: ast.ClassDef, category: Category) -> Draft | None:
    has_init = any(
        isinstance(item, ast.FunctionDef) and item.name == "__init__" for item in node.body
    )
    if category == "explain":
        if has_init:
            return Draft(
                f"When `{node.name}(...)` is instantiated in `{path}`, what role does `__init__` "
                "play?",
                f"It initializes the newly created `{node.name}` instance's attributes.",
                (
                    "It runs only when the class is garbage-collected.",
                    "It prevents instances from storing attributes on `self`.",
                    "It converts the class into a module-level singleton automatically.",
                ),
                f"Python calls `__init__` on the new `{node.name}` instance to initialize its "
                "state.",
                ("Trace what Python executes when calling a class to create an instance.",),
                node.lineno,
                node.lineno,
                "classes",
                "easy",
            )
        return Draft(
            f"What does `class {node.name}` in `{path}` define?",
            "A user-defined type that bundles attributes and methods for its instances.",
            (
                "A function that executes once and returns None.",
                "A compile-time-only type alias erased before execution.",
                "A background thread started on module import.",
            ),
            f"`class {node.name}` creates a class object whose methods and attributes define "
            "behavior for its instances.",
            ("Inspect the `class` statement header and its body.",),
            node.lineno,
            node.lineno,
            "classes",
            "easy",
        )
    return Draft(
        f"What tradeoff follows from bundling state and behavior in `class {node.name}` in "
        f"`{path}`?",
        "It keeps related state and methods cohesive behind one type, at the cost of extra "
        "indirection.",
        (
            "It makes all instance attributes read-only automatically.",
            "It prevents methods from calling module-level helper functions.",
            "It removes the need for `self` when accessing instance state.",
        ),
        f"Defining `{node.name}` groups state and behavior together, while introducing instance "
        "lifecycle and method-binding structure.",
        ("Compare a class with standalone functions and plain dictionaries.",),
        node.lineno,
        node.lineno,
        "classes",
        "medium",
    )


def _python_inheritance_question(path: str, node: ast.ClassDef, category: Category) -> Draft | None:
    if not node.bases:
        return None
    bases = _short_snippet(", ".join(ast.unparse(base) for base in node.bases))
    if bases is None:
        return None
    if category == "explain":
        return Draft(
            f"In `{path}`, what relationship does `class {node.name}({bases})` declare?",
            f"`{node.name}` subclasses `{bases}`, inheriting its attributes and methods unless "
            "overridden.",
            (
                f"`{node.name}` passes `{bases}` as a runtime argument to `__init__`.",
                f"`{node.name}` prevents `{bases}` from being instantiated directly.",
                f"`{bases}` inherits methods defined on `{node.name}`.",
            ),
            f"Listing `{bases}` in the class header makes `{node.name}` a subclass that inherits "
            "from those base class(es).",
            ("Look at the base class list inside parentheses after the class name.",),
            node.lineno,
            node.lineno,
            "inheritance",
            "easy",
        )
    return Draft(
        f"What tradeoff comes with `{node.name}` inheriting from `{bases}` in `{path}`?",
        f"It reuses behavior and polymorphism from `{bases}`, while coupling `{node.name}` to "
        "its base interface.",
        (
            f"It guarantees `{node.name}` cannot override any method from `{bases}`.",
            f"It isolates `{node.name}` completely from changes made in `{bases}`.",
            "It eliminates the need to initialize base state when overriding `__init__`.",
        ),
        f"Subclassing `{bases}` enables shared behavior and substitutability, at the cost of "
        f"tighter coupling to `{bases}`.",
        ("Compare inheritance with composition.",),
        node.lineno,
        node.lineno,
        "inheritance",
        "hard",
    )


def _python_exception_question(
    path: str, node: ast.Try | ast.TryStar, category: Category
) -> Draft | None:
    if isinstance(node, ast.TryStar):
        return None
    start, end = _line_range(node)
    handler_types: list[tuple[ast.expr, str]] = []
    for handler in node.handlers:
        if handler.type is not None:
            snippet = _short_snippet(ast.unparse(handler.type))
            if snippet is not None:
                handler_types.append((handler.type, snippet))
    if category == "explain":
        if node.finalbody:
            return Draft(
                f"In the `try` statement at line {start} in `{path}`, when does the `finally` "
                "block run?",
                "It runs whether the `try` block finishes normally or raises an exception.",
                (
                    "It runs only when an exception is raised and caught.",
                    "It runs only when no exception occurs.",
                    "It runs before the `try` block starts.",
                ),
                "Python executes `finally` on exit from the `try` statement along both normal "
                "and exceptional paths.",
                ("Trace what happens on both success and failure.",),
                start,
                min(end, start + 6),
                "exceptions",
                "medium",
            )
        if handler_types:
            exc_expr, exc_name = handler_types[0]
            if isinstance(exc_expr, ast.Tuple):
                return Draft(
                    f"In `{path}`, what happens if the `try` block at line {start} raises one of "
                    f"`{exc_name}`?",
                    f"Execution jumps to the matching `except {exc_name}` handler instead of "
                    "immediately propagating.",
                    (
                        "The remaining statements in the `try` block still execute first.",
                        "Python requires every exception in the tuple to be raised together.",
                        "The `try` block is automatically retried from the top.",
                    ),
                    f"An `except {exc_name}` tuple clause matches any exception whose type is "
                    "listed in the tuple.",
                    ("Check the tuple of exception types in the `except` clause.",),
                    start,
                    min(end, start + 6),
                    "exceptions",
                    "medium",
                )
            return Draft(
                f"In `{path}`, what happens if the `try` block at line {start} raises "
                f"`{exc_name}`?",
                f"Execution jumps to the matching `except {exc_name}` handler instead of "
                "immediately propagating.",
                (
                    "The remaining statements in the `try` block still execute first.",
                    "Python ignores the exception and skips the `except` block.",
                    "The `try` block is automatically retried from the top.",
                ),
                f"A matching `except {exc_name}` clause intercepts the exception and runs its "
                "handler.",
                ("Check which exception type the `except` clause matches.",),
                start,
                min(end, start + 6),
                "exceptions",
                "easy",
            )
        if not node.handlers:
            return None
        return Draft(
            f"What is the role of the `try`/`except` block at line {start} in `{path}`?",
            "It intercepts exceptions raised in the `try` suite so the handler can recover or "
            "translate them.",
            (
                "It prevents the enclosed code from ever raising exceptions.",
                "It runs the `except` suite before the `try` suite.",
                "It converts every raised exception into `None` without running the handler.",
            ),
            "`try`/`except` defines explicit exception handling for failures raised in the `try` "
            "block.",
            ("Inspect the `try` and `except` clauses.",),
            start,
            min(end, start + 6),
            "exceptions",
            "easy",
        )
    if not node.handlers:
        if not node.finalbody:
            return None
        return Draft(
            f"Why place cleanup in the `finally` block at line {start} in `{path}` instead of "
            "after the `try` statement?",
            "Code in `finally` still runs when the `try` block raises or returns early.",
            (
                "A `finally` block catches and suppresses any raised exception automatically.",
                "Statements after a `try` block run even when an uncaught exception propagates.",
                "A `finally` block executes before the `try` suite begins.",
            ),
            "Using `try`/`finally` guarantees cleanup runs on normal and exceptional exits "
            "without swallowing exceptions.",
            ("Trace what happens if an exception or early `return` occurs inside `try`.",),
            start,
            min(end, start + 6),
            "exceptions",
            "medium",
        )
    if handler_types:
        exc_expr, exc_name = handler_types[0]
        broad_names = {"Exception", "BaseException"}
        if isinstance(exc_expr, ast.Tuple):
            names = {ast.unparse(elt) for elt in exc_expr.elts}
            is_broad = bool(names & broad_names)
        else:
            is_broad = exc_name in broad_names
        if not is_broad:
            return Draft(
                f"Why catch `{exc_name}` specifically at line {start} in `{path}` instead of a "
                "bare `except:`?",
                "It handles the expected failure mode while letting unrelated bugs surface "
                "instead of hiding them.",
                (
                    "A bare `except:` is a syntax error in Python.",
                    f"Catching `{exc_name}` also prevents `KeyboardInterrupt` from stopping the "
                    "program.",
                    "Specific `except` clauses run faster only because they skip the `try` block.",
                ),
                f"Narrowly catching `{exc_name}` avoids accidentally swallowing unrelated errors.",
                ("Consider what happens if an unexpected error occurs inside `try`.",),
                start,
                min(end, start + 6),
                "exceptions",
                "medium",
            )
    return Draft(
        f"What risk comes with a broad exception handler at line {start} in `{path}`?",
        "It can swallow unexpected errors unless they are logged, re-raised, or handled "
        "deliberately.",
        (
            "It only catches syntax errors and ignores runtime exceptions.",
            "It prevents `finally` blocks from running.",
            "It automatically fixes the root cause of the raised exception.",
        ),
        "Broad handlers must be careful not to mask unrelated failures.",
        ("Think about how unexpected exceptions behave in a broad `except` block.",),
        start,
        min(end, start + 6),
        "exceptions",
        "hard",
    )


def _python_comprehension_question(
    path: str,
    node: ast.ListComp | ast.SetComp | ast.DictComp,
    category: Category,
) -> Draft | None:
    kind = {ast.ListComp: "list", ast.SetComp: "set", ast.DictComp: "dict"}[type(node)]
    has_filter = any(gen.ifs for gen in node.generators)
    start, end = _line_range(node)
    if category == "explain":
        if has_filter:
            return Draft(
                f"In the {kind} comprehension at line {start} in `{path}`, what role does the "
                "`if` clause play?",
                "It includes only items for which the condition is truthy in the resulting "
                f"{kind}.",
                (
                    "It stops iteration completely on the first falsy item.",
                    "It raises a ValueError whenever an item does not match.",
                    "It mutates the source iterable in place.",
                ),
                f"An `if` filter inside a {kind} comprehension skips non-matching items without "
                "halting the iteration.",
                ("Distinguish filtering items from breaking out of a loop.",),
                start,
                end,
                "comprehensions",
                "medium",
            )
        return Draft(
            f"What kind of collection does the comprehension at line {start} in `{path}` "
            "construct?",
            f"A new `{kind}` built by iterating over its comprehension clause(s).",
            tuple(
                f"A new `{other}` built lazily as a generator."
                if other == "generator"
                else f"A new `{other}` built by iterating over its comprehension clause(s)."
                for other in ("list", "set", "dict", "generator")
                if other != kind
            )[:3],
            f"The comprehension syntax at line {start} eagerly constructs a `{kind}`.",
            ("Check the delimiters (`[]`, `{}`, `key: val`) around the comprehension.",),
            start,
            end,
            "comprehensions",
            "easy",
        )
    return Draft(
        f"What tradeoff comes with using a {kind} comprehension at line {start} in `{path}` "
        "instead of a multi-line `for` loop?",
        "It expresses collection construction concisely, but hurts readability if complex logic "
        "or side effects are added.",
        (
            "A comprehension cannot filter items or iterate over more than one source.",
            "A comprehension runs lazily like a generator without allocating the collection.",
            "A comprehension prevents exceptions from being raised during iteration.",
        ),
        "Comprehensions are concise for pure collection transformations, whereas complex "
        "control flow or side effects are clearer in an explicit loop.",
        ("Consider readability and eagerness versus a standard `for` loop.",),
        start,
        end,
        "comprehensions",
        "medium",
    )


def _python_context_manager_question(
    path: str, node: ast.With | ast.AsyncWith, category: Category
) -> Draft | None:
    keyword = "async with" if isinstance(node, ast.AsyncWith) else "with"
    start, end = _line_range(node)
    if category == "explain":
        return Draft(
            f"What guarantee does the `{keyword}` statement at line {start} in `{path}` provide?",
            "Its context manager exit hook runs when leaving the block, even if an exception "
            "occurs.",
            (
                "It suppresses every exception raised inside the block automatically.",
                "It keeps the resource open until the entire Python process exits.",
                "It runs the block only if no exception occurred earlier in the function.",
            ),
            f"A `{keyword}` block pairs entry and exit hooks so cleanup executes reliably on exit.",
            ("Recall the enter/exit protocol behind Python context managers.",),
            start,
            min(end, start + 5),
            "context-managers",
            "medium",
        )
    return Draft(
        f"Why scope a resource with `{keyword}` at line {start} in `{path}` instead of calling "
        "open and close manually?",
        "Automatic exit handling prevents resource leaks on early returns or raised exceptions.",
        (
            "Manual close calls are forbidden by Python's syntax.",
            "A context manager makes the enclosed resource thread-safe automatically.",
            "It avoids ever needing to acquire the resource at runtime.",
        ),
        f"Using `{keyword}` ties resource cleanup to lexical block exit, preventing leaks on "
        "exceptional or early-return paths.",
        ("Think about what happens if an exception is raised before a manual close call.",),
        start,
        min(end, start + 5),
        "context-managers",
        "hard",
    )


def _python_generator_question(
    path: str, node: ast.FunctionDef | ast.AsyncFunctionDef, category: Category
) -> Draft | None:
    if not _contains_yield(node):
        return None
    is_async = isinstance(node, ast.AsyncFunctionDef)
    kind = "an async generator" if is_async else "a generator"
    subject = f"`{node.name}` in `{path}`"
    if category == "explain":
        return Draft(
            f"Because {subject} uses `yield`, what does calling it return?",
            f"It returns {kind} object that produces values lazily as it is iterated.",
            (
                "It executes the entire body immediately and returns a list of all yielded values.",
                "It returns only the first yielded value and stops.",
                "It always returns None because there is no return statement.",
            ),
            f"Presence of `yield` turns {subject} into {kind} function that suspends at each "
            "yield.",
            ("Look for `yield` or `yield from` inside the function body.",),
            node.lineno,
            node.lineno,
            "generators",
            "medium",
        )
    return Draft(
        f"What tradeoff follows from yielding values lazily in {subject} instead of returning a "
        "full list?",
        "It avoids materializing all items in memory at once, but the generator is single-pass.",
        (
            "Callers can index into the result with `result[0]` directly.",
            "It computes all items before returning so callers never wait during iteration.",
            "It can be iterated repeatedly from the start without calling the function again.",
        ),
        "Generators trade random access and multi-pass iteration for lazy, low-memory streaming.",
        ("Compare a generator with a materialized list.",),
        node.lineno,
        node.lineno,
        "generators",
        "hard",
    )


def _python_decorator_question(
    path: str,
    node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef,
    category: Category,
) -> Draft | None:
    if not node.decorator_list:
        return None
    decorator = node.decorator_list[0]
    dec_text = _short_snippet(ast.unparse(decorator))
    if dec_text is None:
        return None
    target_kind = "class" if isinstance(node, ast.ClassDef) else "function"
    start, end = _line_range(decorator)
    if category == "explain":
        return Draft(
            f"When is `@{dec_text}` applied to `{node.name}` in `{path}`?",
            f"At definition time when the `{target_kind}` statement executes, wrapping or "
            f"registering `{node.name}`.",
            (
                f"Only the first time `{node.name}` is called at runtime.",
                "Only during static type checking; it has no runtime effect.",
                "After the program finishes executing.",
            ),
            f"Python evaluates `@{dec_text}` immediately when defining `{node.name}` and binds "
            f"`{node.name}` to the decorator's return value.",
            ("Trace when a Python decorator expression runs relative to calling the target.",),
            start,
            end,
            "decorators",
            "medium",
        )
    return Draft(
        f"What tradeoff comes with applying `@{dec_text}` to `{node.name}` in `{path}`?",
        "It separates cross-cutting wrapping or registration from the body, while making "
        "effective behavior less obvious from the body alone.",
        (
            "Decorators prevent the wrapped callable from accepting keyword arguments.",
            "Decorators guarantee the original function cannot be called again.",
            "Decorators are stripped out automatically in production builds.",
        ),
        "Decorators keep reusable behavior out of the body, at the cost of indirection when "
        "reading or debugging the decorated definition.",
        ("Consider both separation of concerns and call-site transparency.",),
        start,
        end,
        "decorators",
        "hard",
    )


def _python_http_route_question(
    path: str, node: ast.FunctionDef | ast.AsyncFunctionDef, category: Category
) -> Draft | None:
    for decorator in node.decorator_list:
        if not isinstance(decorator, ast.Call):
            continue
        func = decorator.func
        if not (isinstance(func, ast.Attribute) and func.attr in ROUTE_METHODS):
            continue
        receiver = ast.unparse(func.value).rsplit(".", 1)[-1]
        if receiver.lower() in HTTP_CLIENT_NAMES or receiver.lower() in {
            "mocker",
            "monkeypatch",
            "patcher",
            "unittest",
        }:
            continue
        if not (
            receiver.lower() in PYTHON_ROUTER_NAMES
            or receiver.lower().endswith(
                ("_router", "_app", "_bp", "_blueprint", "_api", "_routes")
            )
        ):
            continue
        route_arg: ast.expr | None = decorator.args[0] if decorator.args else None
        if route_arg is None:
            for kw in decorator.keywords:
                if kw.arg in {"path", "rule"}:
                    route_arg = kw.value
                    break
        if not (
            isinstance(route_arg, ast.Constant)
            and isinstance(route_arg.value, str)
            and route_arg.value.startswith("/")
        ):
            continue
        method = func.attr
        dec_text = _short_snippet(ast.unparse(decorator)) or _short_snippet(
            f"{receiver}.{method}({route_arg.value!r})"
        )
        if dec_text is None:
            continue
        start, end = _line_range(decorator)
        method_desc = (
            f"HTTP `{method.upper()}` requests" if method != "route" else "matching HTTP requests"
        )
        if category == "explain":
            return Draft(
                f"What does the route decorator `@{dec_text}` on `{node.name}` in `{path}` "
                "declare?",
                f"It registers `{node.name}` as a handler for {method_desc}.",
                (
                    f"It sends an outbound HTTP request to `{node.name}` on module import.",
                    f"It restricts `{node.name}` to only be callable from unit tests.",
                    "It caches the function's return value in a database table.",
                ),
                f"Framework route decorators like `@{dec_text}` map incoming {method_desc} "
                f"to `{node.name}`.",
                ("Look at the router attribute name and path argument in the decorator.",),
                start,
                end,
                "http-routing",
                "easy",
            )
        return Draft(
            f"What tradeoff follows from registering `{node.name}` with `@{dec_text}` in `{path}`?",
            "The route binding stays colocated with the handler, while coupling the module "
            "to the router object.",
            (
                f"It prevents `{node.name}` from being called as a regular Python function.",
                "It automatically encrypts all responses without server configuration.",
                "It guarantees the route path cannot conflict with any other route.",
            ),
            "Decorator-based routing makes endpoint wiring readable next to the handler, "
            "at the cost of tying the handler definition to the router instance.",
            ("Consider colocation versus framework coupling.",),
            start,
            end,
            "http-routing",
            "medium",
        )
    return None


def _python_di_question(
    path: str, node: ast.FunctionDef | ast.AsyncFunctionDef, category: Category
) -> Draft | None:
    for child in ast.walk(node.args):
        if (
            isinstance(child, ast.Call)
            and isinstance(child.func, ast.Name)
            and child.func.id == "Depends"
        ):
            dep_arg = _short_snippet(ast.unparse(child.args[0]), 40) if child.args else None
            if child.args and dep_arg is None:
                continue
            call_label = f"`Depends({dep_arg})`" if dep_arg else "`Depends()`"
            provider_label = f"`{dep_arg}`" if dep_arg else "the parameter's dependency callable"
            start, end = _line_range(child)
            if category == "explain":
                return Draft(
                    f"What does {call_label} in `{node.name}`'s signature in `{path}` declare?",
                    f"It tells the framework to resolve {provider_label} and inject its value "
                    f"into `{node.name}`.",
                    (
                        f"It calls {provider_label} once at import time and freezes the result "
                        "forever.",
                        f"It prevents `{node.name}` from running unless {provider_label} raises "
                        "an error.",
                        f"It exports {provider_label} as an HTTP response header.",
                    ),
                    f"{call_label} declares a collaborator that FastAPI resolves and "
                    f"supplies to `{node.name}` rather than `{node.name}` constructing it inline.",
                    ("Read the `Depends(...)` expression in the parameter signature.",),
                    start,
                    end,
                    "dependency-injection",
                    "medium",
                )
            return Draft(
                f"What benefit follows from injecting {provider_label} via {call_label} in "
                f"`{node.name}`?",
                f"It decouples `{node.name}` from constructing {provider_label}, making "
                "collaborators easier to share or override in tests.",
                (
                    f"It eliminates the need for {provider_label} to exist at runtime.",
                    f"It forces `{node.name}` to be synchronous.",
                    f"It guarantees {provider_label} can never fail or raise exceptions.",
                ),
                "Dependency injection separates collaborator creation from endpoint logic and "
                "supports clean test overrides.",
                (f"Think about how you would swap {provider_label} in a test.",),
                start,
                end,
                "dependency-injection",
                "hard",
            )
    return None


def _python_module_question(
    path: str, node: ast.Import | ast.ImportFrom, category: Category
) -> Draft | None:
    start, end = _line_range(node)
    if isinstance(node, ast.ImportFrom):
        module_name = "." * node.level + (node.module or "")
        imported = node.names[0].asname or node.names[0].name if node.names else ""
        if not imported or imported == "*":
            return None
        if category == "explain":
            return Draft(
                f"What binding does `from {module_name} import ...` at line {start} in `{path}` "
                "introduce?",
                f"It binds `{imported}` in `{path}`'s namespace from `{module_name}`.",
                (
                    f"It executes `{imported}` automatically as a CLI script.",
                    f"It exposes `{path}`'s local variables inside `{module_name}`.",
                    "It only adds a static type hint and does not load the module at runtime.",
                ),
                f"`from {module_name} import ...` loads `{module_name}` and binds `{imported}` "
                "into the current module namespace.",
                ("Inspect the module path and imported name on this line.",),
                start,
                end,
                "modules",
                "easy",
            )
        return Draft(
            f"Why import `{imported}` explicitly from `{module_name}` in `{path}` instead of "
            f"`from {module_name} import *`?",
            "Explicit imports keep the module namespace clear and make dependencies statically "
            "traceable.",
            (
                "Wildcard imports are faster because they skip loading the target module.",
                "Explicit imports prevent the imported object from being mutated.",
                "Python forbids importing more than one name without a wildcard.",
            ),
            "Explicit imports avoid namespace collisions and make dependency edges obvious.",
            ("Compare explicit named imports with wildcard imports.",),
            start,
            end,
            "modules",
            "medium",
        )
    if not node.names:
        return None
    mod = node.names[0].name
    alias = node.names[0].asname or mod.split(".")[0]
    if category == "explain":
        return Draft(
            f"What does `import {mod}` at line {start} in `{path}` bind in this module?",
            f"It binds the module reference `{alias}` so attributes are accessed through that "
            "module boundary.",
            (
                f"It copies every symbol from `{mod}` directly into `{path}`'s global namespace.",
                "It installs the package from PyPI at runtime.",
                "It runs only when type checking and is ignored at runtime.",
            ),
            f"`import {mod}` loads the module and binds `{alias}` in the current namespace.",
            ("Contrast `import mod` with `from mod import name`.",),
            start,
            end,
            "modules",
            "easy",
        )
    return Draft(
        f"What benefit comes from accessing `{mod}` through its module namespace in `{path}`?",
        "Call sites clearly show which module owns each symbol and avoid local name collisions.",
        (
            f"It prevents `{mod}` from being imported anywhere else in the process.",
            f"It automatically isolates `{mod}` in a separate subprocess.",
            f"It guarantees `{mod}` has no transitive imports.",
        ),
        "Qualified module access keeps ownership clear at call sites and avoids name clashes.",
        ("Think about readability and namespace collisions.",),
        start,
        end,
        "modules",
        "medium",
    )


def _python_closure_questions(path: str, source_text: str, category: Category) -> list[Draft]:
    try:
        table = symtable.symtable(source_text, path, "exec")
    except (SyntaxError, RecursionError):
        return []
    drafts: list[Draft] = []
    scopes = list(table.get_children())
    while scopes and len(drafts) < MAX_DRAFTS_PER_CONCEPT:
        scope = scopes.pop()
        scopes.extend(scope.get_children())
        if isinstance(scope, symtable.Function):
            fn_name = scope.get_name()
            if fn_name in {"lambda", "genexpr", "listcomp", "dictcomp", "setcomp"} or (
                fn_name.startswith("<")
            ):
                continue
            frees = sorted(
                name
                for name in scope.get_frees()
                if not (name.startswith("__") and name.endswith("__"))
            )
            if not frees:
                continue
            free_var = frees[0]
            line = max(1, scope.get_lineno())
            if category == "explain":
                drafts.append(
                    Draft(
                        f"In `{path}`, `{fn_name}` references `{free_var}` from an enclosing "
                        "scope. "
                        "What makes this a closure?",
                        f"`{fn_name}` retains access to `{free_var}` from its enclosing function "
                        "scope even after the outer call finishes.",
                        (
                            f"`{free_var}` is automatically promoted to a module-level global "
                            "variable.",
                            f"`{fn_name}` can only read `{free_var}` while the outer function is "
                            "still on the call stack.",
                            f"Python copies `{free_var}` into a new class attribute automatically.",
                        ),
                        f"Python's symbol table reports `{free_var}` as a free variable in "
                        f"`{fn_name}`, "
                        "forming a closure over the enclosing scope's cell.",
                        (
                            "Look for where the free variable is defined outside the inner "
                            "function.",
                        ),
                        line,
                        line,
                        "closures",
                        "medium",
                    )
                )
            elif category == "defend":
                drafts.append(
                    Draft(
                        f"What tradeoff comes with `{fn_name}` capturing `{free_var}` via a "
                        f"closure in `{path}`?",
                        "It preserves enclosing state without extra parameters or a class, "
                        f"while coupling `{fn_name}` to that outer binding.",
                        (
                            f"It makes `{free_var}` immutable so the enclosing scope can never "
                            "rebind it.",
                            f"It prevents `{fn_name}` from being returned or passed as a callback.",
                            f"It guarantees thread-safe concurrent mutation of `{free_var}`.",
                        ),
                        f"Closures keep helper functions concise by capturing `{free_var}`, at "
                        "the cost "
                        "of hidden state coupling and late-binding subtleties if rebound.",
                        ("Compare capturing enclosing state with passing explicit parameters.",),
                        line,
                        line,
                        "closures",
                        "hard",
                    )
                )
    return drafts


def _local_nodes(node: ast.FunctionDef | ast.AsyncFunctionDef):
    stack: list[ast.AST] = list(reversed(node.body))
    while stack:
        child = stack.pop()
        yield child
        if not isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            stack.extend(reversed(list(ast.iter_child_nodes(child))))


def _contains_yield(node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    return any(isinstance(child, (ast.Yield, ast.YieldFrom)) for child in _local_nodes(node))


def _arithmetic(
    path: str, node: ast.FunctionDef, category: Category, difficulty: Difficulty
) -> Draft | None:
    body = node.body
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
        if isinstance(body[0].value.value, str):
            body = body[1:]
    if node.decorator_list or len(body) != 1 or not isinstance(body[0], ast.Return):
        return None
    expression = body[0].value
    if not isinstance(expression, ast.BinOp) or type(expression.op) not in OPERATORS:
        return None
    args = node.args
    parameters = (*args.posonlyargs, *args.args, *args.kwonlyargs)
    if not 1 <= len(parameters) <= 3 or args.vararg or args.kwarg:
        return None
    if node.returns is not None and not _is_py_int_annotation(node.returns):
        return None
    if any(
        param.annotation is not None and not _is_py_int_annotation(param.annotation)
        for param in parameters
    ):
        return None
    if len(list(islice(ast.walk(expression), 23))) >= 23:
        return None
    values = dict(zip((param.arg for param in parameters), INPUTS[difficulty], strict=False))
    operator_label, operation = OPERATORS[type(expression.op)]
    args_text = ", ".join(f"{key} = {value}" for key, value in values.items())
    references = _line_range(body[0])
    try:
        left, right = _integer(expression.left, values), _integer(expression.right, values)
        predicted = operation(left, right)
    except (ValueError, ZeroDivisionError):
        return None

    subject = f"`{node.name}` in `{path}`"
    if category == "predict":
        return Draft(
            f"For {subject}, what integer does the referenced return expression produce "
            f"with {args_text}?",
            str(predicted),
            tuple(str(value) for value in (predicted - 1, predicted + 1, predicted + 2)),
            f"Substitute the input into each operand. The operands evaluate to {left} and "
            f"{right}, and {left} {operator_label} {right} produces {predicted}.",
            ("Use the normal precedence rules for nested expressions.",),
            *references,
            "functions",
            difficulty,
        )

    # Ensure outer operator replacement preserves grouping under Python precedence
    # and produces unambiguous distractors across all 4 operators.
    prec = {ast.Add: 1, ast.Sub: 1, ast.Mult: 2, ast.FloorDiv: 2}
    if isinstance(expression.left, ast.BinOp) and prec.get(type(expression.left.op), 0) < 2:
        return None
    if isinstance(expression.right, ast.BinOp):
        return None

    for alternate, calculate in OPERATORS.values():
        if alternate == operator_label:
            continue
        if alternate == "//" and right == 0:
            continue
        if calculate(left, right) == predicted:
            return None

    for alternate, calculate in OPERATORS.values():
        if alternate == operator_label:
            continue
        if alternate == "//" and right == 0:
            continue
        faulty = calculate(left, right)
        if faulty != predicted:
            return Draft(
                f"A hypothetical edit to {subject} replaced the outermost return operator "
                f"with `{alternate}`. For {args_text}, it returns {faulty} instead of "
                f"{predicted}. Which operator restores the pinned implementation?",
                operator_label,
                tuple(label for label, _ in OPERATORS.values() if label != operator_label),
                f"The pinned line applies `{operator_label}` to the two operands. Restoring "
                f"that operator makes this input return {predicted}.",
                ("Compare the outermost operator with the original referenced line.",),
                *references,
                "functions",
                difficulty,
            )
    return None


def _is_py_int_annotation(annotation: ast.expr) -> bool:
    if isinstance(annotation, ast.Name):
        return annotation.id == "int"
    if isinstance(annotation, ast.Constant) and isinstance(annotation.value, str):
        return annotation.value.strip() == "int"
    return False


def _integer(node: ast.expr, values: dict[str, int]) -> int:
    if isinstance(node, ast.Name) and node.id in values:
        return values[node.id]
    if isinstance(node, ast.Constant) and type(node.value) is int and abs(node.value) <= 10**6:
        return node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return -_integer(node.operand, values)
    if isinstance(node, ast.BinOp) and type(node.op) in OPERATORS:
        _, operation = OPERATORS[type(node.op)]
        result = operation(_integer(node.left, values), _integer(node.right, values))
        if abs(result) <= 10**12:
            return result
    raise ValueError("The source expression is outside the safe integer subset.")
