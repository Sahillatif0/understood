"""An explanation of one bounded Python function, without running repository code."""

import ast
import re

MAX_SOURCE = 120_000
MAX_FUNCTION_LINES = 140
MAX_STEPS = 32


def _short(src: str, node: ast.AST, limit: int = 140) -> str:
    expression = " ".join((ast.get_source_segment(src, node) or "").split())
    return expression if len(expression) <= limit else expression[: limit - 1] + "…"


def _field(node: ast.AST) -> str | None:
    if (
        isinstance(node, ast.Subscript)
        and isinstance(node.value, ast.Attribute)
        and node.value.attr == "form"
        and isinstance(node.slice, ast.Constant)
        and isinstance(node.slice.value, str)
    ):
        return node.slice.value[:80]
    return None


def function_lesson(src: str, line: int) -> dict | None:
    if len(src) > MAX_SOURCE:
        return None
    try:
        root = ast.parse(src)
    except (SyntaxError, ValueError, RecursionError):
        return None
    lines = src.splitlines()
    matches = [
        node
        for node in ast.walk(root)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and min([node.lineno, *(d.lineno for d in node.decorator_list)])
        <= line
        <= (node.end_lineno or node.lineno)
    ]
    if not matches:
        return None
    fn = min(matches, key=lambda node: (node.end_lineno or node.lineno) - node.lineno)
    if (fn.end_lineno or fn.lineno) - fn.lineno > MAX_FUNCTION_LINES:
        return None
    args = fn.args
    parameters = [a.arg for a in [*args.posonlyargs, *args.args, *args.kwonlyargs]]
    parameters.extend(a.arg for a in (args.vararg, args.kwarg) if a is not None)
    doc = ast.get_docstring(fn) or ""
    remaining = MAX_STEPS
    partial = False
    fields: list[str] = []

    def step_list(body: list[ast.stmt], depth: int = 0) -> list[dict]:
        nonlocal remaining, partial
        result = []
        for node in body:
            if isinstance(node, (ast.Import, ast.ImportFrom)) or (
                isinstance(node, ast.Expr)
                and isinstance(node.value, ast.Constant)
                and isinstance(node.value.value, str)
            ):
                continue
            if not remaining or depth > 4:
                partial = True
                break
            remaining -= 1
            item = {"line": node.lineno, "column": node.col_offset}
            if isinstance(node, ast.If):
                test = node.test
                condition = _short(src, test)
                if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
                    if isinstance(test.operand, ast.Name):
                        condition = f"{test.operand.id} is empty or false"
                notes = []
                for prior in reversed(lines[max(0, node.lineno - 5) : node.lineno - 1]):
                    if not re.match(r"^\s+#\s+\w", prior):
                        break
                    notes.insert(0, prior.strip()[2:])
                item.update(
                    label=f"Check whether {condition}",
                    note=" ".join(notes)[:400],
                    yes=step_list(node.body, depth + 1),
                    no=step_list(node.orelse, depth + 1),
                    excerpt=_short(src, test, 320),
                )
            else:
                excerpt = _short(src, node, 320)
                label = excerpt
                if isinstance(node, ast.Return):
                    label = (
                        f"Return {_short(src, node.value)}"
                        if node.value
                        else "Return without a value"
                    )
                elif isinstance(node, ast.Raise):
                    label = (
                        f"Raise {_short(src, node.exc)}" if node.exc else "Raise the current error"
                    )
                elif isinstance(node, ast.Assign):
                    field = _field(node.value)
                    targets = ", ".join(_short(src, target) for target in node.targets)
                    if field is not None:
                        if field not in fields:
                            fields.append(field)
                        label = f"Read the {field} form field into {targets}"
                    else:
                        label = f"Set {targets} to {_short(src, node.value)}"
                elif isinstance(node, ast.AugAssign):
                    if isinstance(node.op, ast.Add):
                        label = f"Add {_short(src, node.value)} to {_short(src, node.target)}"
                elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
                    label = f"Call {_short(src, node.value)}"
                else:
                    label = "Inspect this step in the code"
                    partial = True
                item.update(label=label, excerpt=excerpt)
            result.append(item)
        return result

    steps = step_list(fn.body)
    if not steps:
        return None
    return {
        "name": fn.name,
        "line": fn.lineno,
        "purpose": " ".join(doc.split("\n\n", 1)[0].split())[:300],
        "parameters": parameters[:16],
        "form_fields": fields[:16],
        "steps": steps,
        "partial": partial,
    }
