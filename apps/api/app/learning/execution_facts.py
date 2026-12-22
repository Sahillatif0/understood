"""Source-grounded Python execution facts derived solely from Python's AST.

This module parses full indexed Python source files with ``ast.parse`` and never
executes, imports, or evaluates repository code. It fails closed whenever source
is partial, malformed, ambiguous, shadowed, or outside the supported concept and
scope rules.
"""

from __future__ import annotations

import ast
from typing import Any, Literal

ExecutionFactKind = Literal["comprehension_filter", "sum_return"]

CONCEPT_PATTERNS: dict[str, tuple[ExecutionFactKind, ...]] = {
    "comprehensions": ("comprehension_filter",),
    "functions": ("sum_return",),
}

SUPPORTED_PATTERNS: tuple[ExecutionFactKind, ...] = (
    "comprehension_filter",
    "sum_return",
)

_COMPARISON_OPS: dict[type[ast.cmpop], str] = {
    ast.Eq: "==",
    ast.NotEq: "!=",
    ast.Lt: "<",
    ast.LtE: "<=",
    ast.Gt: ">",
    ast.GtE: ">=",
}

_CONTROL_NODES = (
    ast.If,
    ast.For,
    ast.AsyncFor,
    ast.While,
    ast.Try,
    ast.TryStar,
    ast.With,
    ast.AsyncWith,
    ast.Match,
)

_COMPREHENSION_NODES = (
    ast.ListComp,
    ast.SetComp,
    ast.DictComp,
    ast.GeneratorExp,
)

_DISALLOWED_EXPR_NODES = (
    ast.Call,
    ast.NamedExpr,
    ast.Await,
    ast.Yield,
    ast.YieldFrom,
    ast.Lambda,
    ast.ListComp,
    ast.SetComp,
    ast.DictComp,
    ast.GeneratorExp,
)


def _is_valid_line_number(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 1


def _is_python_path(path: object) -> bool:
    return isinstance(path, str) and bool(path.strip()) and path.lower().endswith(".py")


def _ranges_overlap(start_a: int, end_a: int, start_b: int, end_b: int) -> bool:
    return start_a <= end_b and start_b <= end_a


def _node_span(node: ast.AST) -> tuple[int, int] | None:
    lineno = getattr(node, "lineno", None)
    end_lineno = getattr(node, "end_lineno", None)
    if not _is_valid_line_number(lineno):
        return None
    if end_lineno is None:
        return (lineno, lineno)
    if not _is_valid_line_number(end_lineno) or end_lineno < lineno:
        return None
    return (lineno, end_lineno)


def _source_segment(source_text: str, node: ast.AST) -> str | None:
    segment = ast.get_source_segment(source_text, node)
    if not segment or not segment.strip():
        return None
    return segment.strip()


def _is_docstring_stmt(stmt: ast.stmt) -> bool:
    return (
        isinstance(stmt, ast.Expr)
        and isinstance(stmt.value, ast.Constant)
        and isinstance(stmt.value.value, str)
    )


def _has_star_import(module: ast.Module) -> bool:
    for node in ast.walk(module):
        if isinstance(node, ast.ImportFrom):
            if any(alias.name == "*" for alias in node.names):
                return True
    return False


def _target_names(target: ast.AST) -> set[str]:
    names: set[str] = set()
    if isinstance(target, ast.Name):
        names.add(target.id)
    elif isinstance(target, (ast.Tuple, ast.List)):
        for elt in target.elts:
            names.update(_target_names(elt))
    elif isinstance(target, ast.Starred):
        names.update(_target_names(target.value))
    return names


def _param_names(args: ast.arguments) -> set[str]:
    names: set[str] = set()
    for arg in (*args.posonlyargs, *args.args, *args.kwonlyargs):
        names.add(arg.arg)
    if args.vararg is not None:
        names.add(args.vararg.arg)
    if args.kwarg is not None:
        names.add(args.kwarg.arg)
    return names


def _all_param_names_ordered(args: ast.arguments) -> list[str]:
    names = [arg.arg for arg in (*args.posonlyargs, *args.args, *args.kwonlyargs)]
    if args.vararg is not None:
        names.append(f"*{args.vararg.arg}")
    if args.kwarg is not None:
        names.append(f"**{args.kwarg.arg}")
    return names


def _collect_bound_names_in_statements(statements: list[ast.stmt]) -> set[str]:
    """Collect names bound directly within a scope's statements (without descending into defs)."""
    names: set[str] = set()
    stack: list[ast.AST] = list(statements)
    while stack:
        node = stack.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
            # Do not descend into child function/class bodies when checking this scope's bindings.
            continue
        if isinstance(node, ast.Lambda):
            continue
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                if alias.name == "*":
                    continue
                bound = alias.asname or alias.name.split(".", 1)[0]
                names.add(bound)
            continue
        if isinstance(node, ast.Assign):
            for target in node.targets:
                names.update(_target_names(target))
        elif isinstance(node, (ast.AnnAssign, ast.AugAssign)):
            names.update(_target_names(node.target))
        elif isinstance(node, (ast.For, ast.AsyncFor)):
            names.update(_target_names(node.target))
        elif isinstance(node, (ast.With, ast.AsyncWith)):
            for item in node.items:
                if item.optional_vars is not None:
                    names.update(_target_names(item.optional_vars))
        elif isinstance(node, ast.ExceptHandler):
            if node.name is not None:
                names.add(node.name)
        elif isinstance(node, ast.NamedExpr):
            names.update(_target_names(node.target))
        elif isinstance(node, ast.comprehension):
            names.update(_target_names(node.target))
        elif isinstance(node, (ast.MatchAs, ast.MatchStar)):
            if node.name is not None:
                names.add(node.name)
        elif isinstance(node, ast.MatchMapping):
            if node.rest is not None:
                names.add(node.rest)
        stack.extend(ast.iter_child_nodes(node))
    return names


def _contains_disallowed_expr(node: ast.AST) -> bool:
    for child in ast.walk(node):
        if isinstance(child, _DISALLOWED_EXPR_NODES):
            return True
    return False


def _is_numeric_literal(node: ast.AST) -> bool:
    if isinstance(node, ast.Constant):
        return isinstance(node.value, (int, float)) and not isinstance(node.value, bool)
    if (
        isinstance(node, ast.UnaryOp)
        and isinstance(node.op, (ast.UAdd, ast.USub))
        and isinstance(node.operand, ast.Constant)
    ):
        return isinstance(node.operand.value, (int, float)) and not isinstance(
            node.operand.value, bool
        )
    return False


def _numeric_literal_value(node: ast.AST) -> int | float:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if (
        isinstance(node, ast.UnaryOp)
        and isinstance(node.operand, ast.Constant)
        and isinstance(node.operand.value, (int, float))
    ):
        return -node.operand.value if isinstance(node.op, ast.USub) else node.operand.value
    raise ValueError("Not a numeric literal")


def _parse_safe_literal(node: ast.AST) -> tuple[bool, bool | int | float | str | None]:
    if isinstance(node, ast.Constant) and (
        node.value is None or isinstance(node.value, (bool, int, float, str))
    ):
        return True, node.value
    if _is_numeric_literal(node):
        return True, _numeric_literal_value(node)
    return False, None


def _parse_target_access(node: ast.AST, target_name: str) -> dict[str, str] | None:
    if isinstance(node, ast.Name) and node.id == target_name:
        return {"kind": "name"}
    if (
        isinstance(node, ast.Attribute)
        and isinstance(node.value, ast.Name)
        and node.value.id == target_name
    ):
        return {"kind": "attribute", "field": node.attr}
    if (
        isinstance(node, ast.Subscript)
        and isinstance(node.value, ast.Name)
        and node.value.id == target_name
        and isinstance(node.slice, ast.Constant)
        and isinstance(node.slice.value, str)
    ):
        return {"kind": "subscript", "key": node.slice.value}
    return None


def _parse_simple_predicate(node: ast.AST, target_name: str) -> dict[str, Any] | None:
    if _contains_disallowed_expr(node):
        return None
    negated = False
    inner = node
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        negated = True
        inner = node.operand

    access = _parse_target_access(inner, target_name)
    if access is not None and access["kind"] in {"attribute", "subscript"}:
        return {
            "predicate_kind": access["kind"],
            "access": access,
            "negated": negated,
            "operator": None,
            "literal_value": None,
        }

    if (
        not negated
        and isinstance(node, ast.Compare)
        and len(node.ops) == 1
        and len(node.comparators) == 1
    ):
        op_symbol = _COMPARISON_OPS.get(type(node.ops[0]))
        if op_symbol is None:
            return None
        left_access = _parse_target_access(node.left, target_name)
        ok, literal_value = _parse_safe_literal(node.comparators[0])
        if left_access is not None and ok:
            return {
                "predicate_kind": "comparison",
                "access": left_access,
                "negated": False,
                "operator": op_symbol,
                "literal_value": literal_value,
            }
    return None


def _walk_scopes(
    module: ast.Module,
):
    """Yield AST nodes with enclosing scope and control-flow depth metadata."""

    def _visit(
        node: ast.AST,
        functions: tuple[ast.FunctionDef | ast.AsyncFunctionDef, ...],
        classes: tuple[ast.ClassDef, ...],
        control_depth: int,
        comp_depth: int,
        lambda_depth: int,
    ):
        yield node, functions, classes, control_depth, comp_depth, lambda_depth

        next_functions = functions
        next_classes = classes
        next_control = control_depth
        next_comp = comp_depth
        next_lambda = lambda_depth

        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            next_functions = (*functions, node)
            # Function body resets control/comp/lambda depth relative to outer scope.
            next_control = 0
            next_comp = 0
            next_lambda = 0
        elif isinstance(node, ast.ClassDef):
            next_classes = (*classes, node)
            next_control = 0
            next_comp = 0
            next_lambda = 0
        elif isinstance(node, _CONTROL_NODES):
            next_control += 1
        elif isinstance(node, _COMPREHENSION_NODES):
            next_comp += 1
        elif isinstance(node, ast.Lambda):
            next_lambda += 1

        for child in ast.iter_child_nodes(node):
            yield from _visit(
                child,
                next_functions,
                next_classes,
                next_control,
                next_comp,
                next_lambda,
            )

    yield from _visit(module, (), (), 0, 0, 0)


def _function_has_scope_escape(func: ast.FunctionDef) -> bool:
    for node in ast.walk(func):
        if isinstance(node, (ast.Global, ast.Nonlocal, ast.Yield, ast.YieldFrom)):
            return True
    return False


def _match_comprehension_filter(
    module: ast.Module,
    source_text: str,
    *,
    path: str,
    evidence_id: str | None,
    start_line: int,
    end_line: int,
    focus_line: int | None,
) -> dict[str, Any] | None:
    matches: list[tuple[ast.ListComp, ast.FunctionDef | None]] = []

    for node, functions, classes, control_depth, comp_depth, lambda_depth in _walk_scopes(module):
        if not isinstance(node, ast.ListComp):
            continue
        span = _node_span(node)
        if span is None:
            continue
        if not _ranges_overlap(span[0], span[1], start_line, end_line):
            continue
        if focus_line is not None and not (span[0] <= focus_line <= span[1]):
            continue

        # Reject ambiguous, nested, conditional, async, class, decorated, or lambda scopes.
        if classes or control_depth > 0 or comp_depth > 0 or lambda_depth > 0:
            return None
        if len(functions) > 1:
            return None
        enclosing_fn: ast.FunctionDef | None = None
        if len(functions) == 1:
            fn = functions[0]
            if not isinstance(fn, ast.FunctionDef) or fn.decorator_list:
                return None
            if _function_has_scope_escape(fn):
                return None
            enclosing_fn = fn

        matches.append((node, enclosing_fn))

    if len(matches) != 1:
        return None

    node, enclosing_fn = matches[0]
    if len(node.generators) != 1:
        return None
    gen = node.generators[0]
    if gen.is_async or len(gen.ifs) != 1:
        return None
    if not isinstance(gen.target, ast.Name):
        return None
    if not isinstance(gen.iter, ast.Name) or gen.iter.id == gen.target.id:
        return None

    target_name = gen.target.id
    if _contains_disallowed_expr(node.elt):
        return None
    output_access = _parse_target_access(node.elt, target_name)
    if output_access is None:
        return None

    predicate_info = _parse_simple_predicate(gen.ifs[0], target_name)
    if predicate_info is None:
        return None

    expression = _source_segment(source_text, node)
    output_expr = _source_segment(source_text, node.elt)
    predicate_expr = _source_segment(source_text, gen.ifs[0])
    span = _node_span(node)
    if expression is None or output_expr is None or predicate_expr is None or span is None:
        return None

    assumptions = [
        {
            "id": "pure_iterable",
            "description": (
                f"Assumes '{gen.iter.id}' is an iterable producing values without side effects."
            ),
        },
        {
            "id": "standard_predicate",
            "description": (
                "Assumes the filter condition evaluates standard Python truthiness or comparison "
                "without custom overrides or missing-attribute/key errors."
            ),
        },
        {
            "id": "no_side_effects",
            "description": (
                "Static AST fact only; does not execute repository code or verify runtime types "
                "or exceptions."
            ),
        },
    ]

    result: dict[str, Any] = {
        "kind": "comprehension_filter",
        "language": "python",
        "concept_id": "comprehensions",
        "path": path,
        "start_line": span[0],
        "end_line": span[1],
        "expression": expression,
        "enclosing_scope": enclosing_fn.name if enclosing_fn is not None else None,
        "assumptions": assumptions,
        "data": {
            "collection": gen.iter.id,
            "target": target_name,
            "output_expression": output_expr,
            "output_access": output_access,
            "predicate_expression": predicate_expr,
            **predicate_info,
        },
    }
    if evidence_id is not None:
        result["evidence_id"] = evidence_id
    return result


def _parse_sum_argument(arg: ast.AST) -> dict[str, Any] | None:
    if isinstance(arg, ast.Name):
        return {
            "iterable": arg.id,
            "target": None,
            "value_expression": arg.id,
            "predicate_expression": None,
            "access": {"kind": "name"},
        }
    if isinstance(arg, (ast.GeneratorExp, ast.ListComp)):
        if len(arg.generators) != 1:
            return None
        gen = arg.generators[0]
        if gen.is_async or len(gen.ifs) > 1:
            return None
        if not isinstance(gen.target, ast.Name):
            return None
        if not isinstance(gen.iter, ast.Name) or gen.iter.id == gen.target.id:
            return None
        if _contains_disallowed_expr(arg.elt):
            return None
        access = _parse_target_access(arg.elt, gen.target.id)
        if access is None:
            return None
        predicate_node = gen.ifs[0] if len(gen.ifs) == 1 else None
        if (
            predicate_node is not None
            and _parse_simple_predicate(predicate_node, gen.target.id) is None
        ):
            return None
        return {
            "iterable": gen.iter.id,
            "target": gen.target.id,
            "value_node": arg.elt,
            "predicate_node": predicate_node,
            "access": access,
        }
    return None


def _match_sum_return(
    module: ast.Module,
    source_text: str,
    *,
    path: str,
    evidence_id: str | None,
    start_line: int,
    end_line: int,
    focus_line: int | None,
) -> dict[str, Any] | None:
    if _has_star_import(module):
        return None
    if "sum" in _collect_bound_names_in_statements(module.body):
        return None

    matches: list[tuple[ast.Return, ast.FunctionDef]] = []

    for node, functions, classes, control_depth, comp_depth, lambda_depth in _walk_scopes(module):
        if not isinstance(node, ast.Return):
            continue
        span = _node_span(node)
        if span is None:
            continue
        if not _ranges_overlap(span[0], span[1], start_line, end_line):
            continue
        if focus_line is not None and not (span[0] <= focus_line <= span[1]):
            continue

        # Must be a direct return inside one top-level, undecorated, synchronous function.
        if classes or control_depth > 0 or comp_depth > 0 or lambda_depth > 0:
            return None
        if len(functions) != 1:
            return None
        fn = functions[0]
        if not isinstance(fn, ast.FunctionDef) or fn.decorator_list:
            return None
        if _function_has_scope_escape(fn):
            return None

        matches.append((node, fn))

    if len(matches) != 1:
        return None

    ret_node, fn = matches[0]
    if "sum" in _param_names(fn.args):
        return None
    if "sum" in _collect_bound_names_in_statements(fn.body):
        return None

    # Reject conditional paths or side-effecting statements before/alongside the return.
    non_doc_stmts = [stmt for stmt in fn.body if not _is_docstring_stmt(stmt)]
    if non_doc_stmts != [ret_node]:
        return None

    if not isinstance(ret_node.value, ast.Call):
        return None
    call = ret_node.value
    if not isinstance(call.func, ast.Name) or call.func.id != "sum":
        return None
    if len(call.args) not in (1, 2):
        return None
    if any(isinstance(arg, ast.Starred) for arg in call.args):
        return None

    start_value: int | float = 0
    if len(call.args) == 2:
        if call.keywords:
            return None
        if not _is_numeric_literal(call.args[1]):
            return None
        start_value = _numeric_literal_value(call.args[1])
    elif call.keywords:
        if len(call.keywords) != 1 or call.keywords[0].arg != "start":
            return None
        if not _is_numeric_literal(call.keywords[0].value):
            return None
        start_value = _numeric_literal_value(call.keywords[0].value)

    arg_info = _parse_sum_argument(call.args[0])
    if arg_info is None:
        return None

    expression = _source_segment(source_text, ret_node)
    arg_expr = _source_segment(source_text, call.args[0])
    span = _node_span(ret_node)
    if expression is None or arg_expr is None or span is None:
        return None

    if "value_node" in arg_info:
        value_expr = _source_segment(source_text, arg_info.pop("value_node"))
        if value_expr is None:
            return None
        arg_info["value_expression"] = value_expr
        pred_node = arg_info.pop("predicate_node")
        if pred_node is not None:
            pred_expr = _source_segment(source_text, pred_node)
            if pred_expr is None:
                return None
            arg_info["predicate_expression"] = pred_expr
        else:
            arg_info["predicate_expression"] = None

    assumptions = [
        {
            "id": "builtin_sum",
            "description": (
                "Assumes 'sum' refers to Python's built-in sum() function and is not "
                "shadowed at runtime."
            ),
        },
        {
            "id": "numeric_elements",
            "description": (
                "Assumes summed values are numeric and compatible with the start value "
                "without custom __add__ overrides."
            ),
        },
        {
            "id": "no_side_effects",
            "description": (
                "Static AST fact only; does not execute repository code or verify runtime types "
                "or exceptions."
            ),
        },
    ]

    result: dict[str, Any] = {
        "kind": "sum_return",
        "language": "python",
        "concept_id": "functions",
        "path": path,
        "start_line": span[0],
        "end_line": span[1],
        "expression": expression,
        "enclosing_scope": fn.name,
        "assumptions": assumptions,
        "data": {
            "function_name": fn.name,
            "parameters": _all_param_names_ordered(fn.args),
            "argument_expression": arg_expr,
            "start_value": start_value,
            **arg_info,
        },
    }
    if evidence_id is not None:
        result["evidence_id"] = evidence_id
    return result


def extract_execution_fact(
    source_text: str | None,
    *,
    path: str,
    concept_id: str,
    start_line: int,
    end_line: int,
    evidence_id: str | None = None,
    focus_line: int | None = None,
    partial: bool = False,
) -> dict[str, Any] | None:
    """Derive one conservative, AST-grounded Python execution fact or return ``None``.

    Parameters
    ----------
    source_text:
        Full indexed source text for ``path`` (never a truncated excerpt).
    path:
        Repository-relative file path. Only ``.py`` files are supported.
    concept_id:
        Canonical Learn concept identifier (strictly aligned to pattern kinds).
    start_line, end_line:
        1-indexed inclusive line range of the selected indexed occurrence.
    evidence_id:
        Optional Learn evidence ID attached to the emitted fact.
    focus_line:
        Optional explicit line focus requested by the caller; when provided, it
        must lie inside both the occurrence range and the matched AST node span.
    partial:
        When ``True``, signals a truncated or untrusted context and always fails closed.
    """
    if partial or not isinstance(source_text, str) or not source_text or "\x00" in source_text:
        return None
    if not _is_python_path(path):
        return None
    allowed_patterns = CONCEPT_PATTERNS.get(concept_id)
    if not allowed_patterns:
        return None
    if not _is_valid_line_number(start_line) or not _is_valid_line_number(end_line):
        return None
    if start_line > end_line:
        return None
    total_lines = len(source_text.splitlines())
    if end_line > total_lines:
        return None
    if focus_line is not None:
        if not _is_valid_line_number(focus_line):
            return None
        if not (start_line <= focus_line <= end_line):
            return None

    try:
        module = ast.parse(source_text, filename=path)
    except (SyntaxError, ValueError, RecursionError):
        return None

    for pattern in allowed_patterns:
        if pattern == "comprehension_filter":
            fact = _match_comprehension_filter(
                module,
                source_text,
                path=path,
                evidence_id=evidence_id,
                start_line=start_line,
                end_line=end_line,
                focus_line=focus_line,
            )
        elif pattern == "sum_return":
            fact = _match_sum_return(
                module,
                source_text,
                path=path,
                evidence_id=evidence_id,
                start_line=start_line,
                end_line=end_line,
                focus_line=focus_line,
            )
        else:
            fact = None
        if fact is not None:
            return fact
    return None
