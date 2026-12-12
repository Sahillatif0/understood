import ast
import operator
from collections.abc import Callable
from dataclasses import dataclass
from itertools import islice
from random import Random
from typing import Literal

from tree_sitter import Parser

from app.ingestion.models import Language
from app.parsing.javascript import GRAMMARS
from app.repositories.models import SourceFile

type Category = Literal["explain", "predict", "debug", "defend"]
type Difficulty = Literal["easy", "medium", "hard"]

OPERATORS: dict[type[ast.operator], tuple[str, Callable[[int, int], int]]] = {
    ast.Add: ("+", operator.add),
    ast.Sub: ("-", operator.sub),
    ast.Mult: ("*", operator.mul),
    ast.FloorDiv: ("//", operator.floordiv),
}
INPUTS = {"easy": (3, 2, 5), "medium": (-7, 3, 11), "hard": (17, -5, 23)}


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

    def numbered_choices(self, random: Random) -> tuple[list[dict[str, str]], str]:
        values = list(dict.fromkeys((self.expected, *self.distractors)))[:4]
        random.shuffle(values)
        choices = [{"id": str(index), "label": label} for index, label in enumerate(values, 1)]
        return choices, str(values.index(self.expected) + 1)


def python_drafts(source: SourceFile, category: Category, difficulty: Difficulty) -> list[Draft]:
    try:
        tree = ast.parse(source.text)
    except (SyntaxError, RecursionError):
        return []

    possibilities = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if category in {"predict", "debug"} and isinstance(node, ast.FunctionDef):
                draft = _arithmetic(source.path, node, category, difficulty)
            else:
                draft = _function_question(source.path, node, category)
            if draft is not None:
                possibilities.append(draft)
        if len(possibilities) == 20:
            break
    return possibilities


def graph_comprehension_drafts(
    edges: list[tuple[str, str, str, int]],
    all_paths: list[str],
) -> list[tuple[str, Draft]]:
    """Build architecture/dependency comprehension questions from resolved module edges."""
    if len(all_paths) < 4:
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
        linked = outgoing.get(src, set()) | {src}
        distractors = [p for p in distinct_paths if p not in linked][:3]
        if len(distractors) < 3:
            continue
        verb = "imports" if kind in {"imports", "reexports"} else "calls into"
        drafts.append(
            (
                src,
                Draft(
                    prompt=f"Which module in this repository does `{src}` directly depend on ({verb})?",
                    correct=dst,
                    distractors=tuple(distractors),
                    explanation=(
                        f"Static dependency analysis observed `{src}` line {line} "
                        f"referencing `{dst}` via `{kind}`."
                    ),
                    hints=(
                        f"Inspect the imports or call sites around line {line} in `{src}`.",
                    ),
                    start_line=max(1, line),
                    end_line=max(1, line),
                    concept_id="modules",
                ),
            )
        )
        if len(drafts) >= 20:
            break
    return drafts


def source_drafts(source: SourceFile, category: Category, difficulty: Difficulty) -> list[Draft]:
    if source.language == Language.PYTHON:
        return python_drafts(source, category, difficulty)
    if source.language not in GRAMMARS or category not in {"explain", "defend"}:
        return []

    tree = Parser(GRAMMARS[Language(source.language)]).parse(source.text.encode("utf-8"))
    if tree.root_node.has_error:
        return []
    candidates: list[Draft] = []
    stack = [tree.root_node]
    while stack and len(candidates) < 20:
        node = stack.pop()
        stack.extend(reversed(node.named_children))
        if node.type not in {"function_declaration", "function_expression", "arrow_function"}:
            continue
        start = node.start_point.row + 1
        if any(child.type == "async" for child in node.children):
            if category == "explain":
                candidates.append(
                    Draft(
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
                    )
                )
            else:
                candidates.append(
                    Draft(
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
                    )
                )
        elif node.type == "arrow_function":
            body = node.child_by_field_name("body")
            if body is not None and body.type != "statement_block":
                end = body.end_point.row + bool(body.end_point.column)
                if category == "defend":
                    candidates.append(
                        Draft(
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
                        )
                    )
                    continue
                candidates.append(
                    Draft(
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
                    )
                )
    return candidates


def _line_range(node: ast.AST) -> tuple[int, int]:
    start = getattr(node, "lineno", 1)
    return start, getattr(node, "end_lineno", None) or start


def _function_question(
    path: str, node: ast.FunctionDef | ast.AsyncFunctionDef, category: Category
) -> Draft | None:
    subject = f"`{node.name}` in `{path}`"
    if category == "explain" and isinstance(node, ast.AsyncFunctionDef) and not node.decorator_list:
        return (
            Draft(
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
            )
            if not _contains_yield(node)
            else None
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
            )
        if not returns and not _contains_yield(node):
            return Draft(
                f"If {subject} reaches the end without raising, what does it return?",
                "None",
                ("False", "The result of its last expression", "An empty tuple"),
                "Python returns None when control reaches the end of a function without return.",
                ("Look for a return statement in this function's own body.",),
                *_line_range(node),
            )
    if category == "defend" and node.returns is not None:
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
        )
    return None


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
        )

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
            )
    return None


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
