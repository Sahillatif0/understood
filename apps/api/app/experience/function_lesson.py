"""An explanation of one bounded Python or JS/TS function, without running repository code."""

import ast
import re

from tree_sitter import Node, Parser

from app.ingestion.models import Language
from app.parsing.javascript import GRAMMARS

MAX_SOURCE = 120_000
MAX_FUNCTION_LINES = 260
MAX_STEPS = 32
_JS_FUNCTION_NODES = {
    "function_declaration",
    "function_expression",
    "arrow_function",
    "method_definition",
    "generator_function_declaration",
}


def _short(src: str, node: ast.AST, limit: int = 140) -> str:
    expression = " ".join((ast.get_source_segment(src, node) or "").split())
    return expression if len(expression) <= limit else expression[: limit - 1] + "…"


def _short_text(text: str, limit: int = 140) -> str:
    cleaned = " ".join(text.split())
    return cleaned if len(cleaned) <= limit else cleaned[: limit - 1] + "…"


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
            elif isinstance(node, (ast.For, ast.AsyncFor)):
                target = _short(src, node.target, 80)
                iter_expr = _short(src, node.iter, 100)
                item.update(
                    label=f"Repeat for each {target} in {iter_expr}",
                    yes=step_list(node.body, depth + 1),
                    no=step_list(node.orelse, depth + 1),
                    excerpt=_short(src, node, 240),
                )
            elif isinstance(node, ast.While):
                item.update(
                    label=f"Repeat while {_short(src, node.test, 100)}",
                    yes=step_list(node.body, depth + 1),
                    no=step_list(node.orelse, depth + 1),
                    excerpt=_short(src, node.test, 240),
                )
            elif isinstance(node, ast.Try):
                fallback_steps: list[dict] = []
                for handler in node.handlers:
                    fallback_steps.extend(step_list(handler.body, depth + 1))
                item.update(
                    label="Run with error handling",
                    yes=step_list(node.body, depth + 1),
                    no=fallback_steps,
                    excerpt=_short(src, node, 240),
                )
            elif isinstance(node, (ast.With, ast.AsyncWith)):
                ctx = ", ".join(_short(src, i.context_expr, 90) for i in node.items)
                item.update(
                    label=f"Open context {ctx}",
                    yes=step_list(node.body, depth + 1),
                    no=[],
                    excerpt=_short(src, node, 240),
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
                elif isinstance(node, ast.AnnAssign):
                    target = _short(src, node.target)
                    label = (
                        f"Set {target} to {_short(src, node.value)}"
                        if node.value is not None
                        else f"Declare {target}: {_short(src, node.annotation)}"
                    )
                elif isinstance(node, ast.AugAssign):
                    if isinstance(node.op, ast.Add):
                        label = f"Add {_short(src, node.value)} to {_short(src, node.target)}"
                    else:
                        label = f"Update {_short(src, node.target)} with {_short(src, node.value)}"
                elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
                    label = f"Call {_short(src, node.value)}"
                elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Await):
                    label = f"Await {_short(src, node.value.value)}"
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


def _node_text(raw: bytes, node: Node) -> str:
    return raw[node.start_byte : node.end_byte].decode("utf-8", errors="replace")


def _js_fn_name(raw: bytes, fn_node: Node) -> str:
    name_node = fn_node.child_by_field_name("name")
    if name_node is not None:
        return _node_text(raw, name_node)
    parent = fn_node.parent
    if parent is not None and parent.type in {
        "variable_declarator",
        "pair",
        "public_field_definition",
    }:
        key = parent.child_by_field_name("name") or parent.child_by_field_name("key")
        if key is not None:
            return _node_text(raw, key)
    return "anonymous"


def _js_params(raw: bytes, fn_node: Node) -> list[str]:
    params_node = fn_node.child_by_field_name("parameters") or fn_node.child_by_field_name(
        "parameter"
    )
    if params_node is None:
        return []
    if params_node.type == "identifier":
        return [_node_text(raw, params_node)]
    names: list[str] = []
    for child in params_node.named_children:
        text = _short_text(_node_text(raw, child), 60)
        if text:
            names.append(text.split(":", 1)[0].split("=", 1)[0].strip())
    return names[:16]


def js_function_lesson(src: str, line: int, language: Language) -> dict | None:
    """Build a bounded step-by-step lesson for a JS/TS/JSX/TSX function."""
    grammar = GRAMMARS.get(language)
    if grammar is None or len(src) > MAX_SOURCE:
        return None
    raw = src.encode("utf-8")
    tree = Parser(grammar).parse(raw)
    matches: list[Node] = []

    def walk(node: Node) -> None:
        start_line = node.start_point[0] + 1
        end_line = node.end_point[0] + 1
        if node.type in _JS_FUNCTION_NODES and start_line <= line <= end_line:
            matches.append(node)
        for child in node.named_children:
            walk(child)

    walk(tree.root_node)
    if not matches:
        return None
    fn_node = min(matches, key=lambda n: n.end_point[0] - n.start_point[0])
    if fn_node.end_point[0] - fn_node.start_point[0] > MAX_FUNCTION_LINES:
        return None
    body = fn_node.child_by_field_name("body")
    if body is None:
        return None

    remaining = MAX_STEPS
    partial = False

    def stmt_nodes(container: Node) -> list[Node]:
        if container.type == "statement_block":
            return [c for c in container.named_children if c.type != "comment"]
        return [container]

    def step_list(nodes: list[Node], depth: int = 0) -> list[dict]:
        nonlocal remaining, partial
        result: list[dict] = []
        for node in nodes:
            if not remaining or depth > 4:
                partial = True
                break
            remaining -= 1
            item: dict = {"line": node.start_point[0] + 1, "column": node.start_point[1]}
            excerpt = _short_text(_node_text(raw, node), 320)
            if node.type == "if_statement":
                cond = node.child_by_field_name("condition")
                cons = node.child_by_field_name("consequence")
                alt = node.child_by_field_name("alternative")
                cond_text = _short_text(_node_text(raw, cond).strip("()")) if cond else "condition"
                yes = step_list(stmt_nodes(cons), depth + 1) if cons else []
                no = (
                    step_list(
                        stmt_nodes(
                            alt.named_children[0]
                            if alt.type == "else_clause" and alt.named_children
                            else alt
                        ),
                        depth + 1,
                    )
                    if alt
                    else []
                )
                item.update(label=f"Check whether {cond_text}", yes=yes, no=no, excerpt=cond_text)
            elif node.type in {"for_statement", "for_in_statement", "while_statement"}:
                loop_body = node.child_by_field_name("body")
                item.update(
                    label=f"Loop: {_short_text(excerpt.split('{', 1)[0], 110)}",
                    yes=step_list(stmt_nodes(loop_body), depth + 1) if loop_body else [],
                    no=[],
                    excerpt=excerpt,
                )
            elif node.type == "try_statement":
                tb = node.child_by_field_name("body")
                hb = node.child_by_field_name("handler")
                catch_body = hb.child_by_field_name("body") if hb else None
                item.update(
                    label="Run with error handling",
                    yes=step_list(stmt_nodes(tb), depth + 1) if tb else [],
                    no=step_list(stmt_nodes(catch_body), depth + 1) if catch_body else [],
                    excerpt=excerpt,
                )
            elif node.type == "return_statement":
                val = node.named_children[0] if node.named_children else None
                item.update(
                    label=f"Return {_short_text(_node_text(raw, val))}" if val else "Return",
                    excerpt=excerpt,
                )
            elif node.type == "throw_statement":
                val = node.named_children[0] if node.named_children else None
                item.update(
                    label=f"Throw {_short_text(_node_text(raw, val))}" if val else "Throw error",
                    excerpt=excerpt,
                )
            elif node.type in {"lexical_declaration", "variable_declaration"}:
                item.update(label=f"Define {_short_text(excerpt, 120)}", excerpt=excerpt)
            elif node.type == "expression_statement":
                item.update(label=f"Run {_short_text(excerpt, 120)}", excerpt=excerpt)
            else:
                item.update(label=_short_text(excerpt, 120), excerpt=excerpt)
            result.append(item)
        return result

    steps = step_list(stmt_nodes(body))
    if not steps:
        return None
    return {
        "name": _js_fn_name(raw, fn_node),
        "line": fn_node.start_point[0] + 1,
        "purpose": "",
        "parameters": _js_params(raw, fn_node),
        "form_fields": [],
        "steps": steps,
        "partial": partial,
    }
