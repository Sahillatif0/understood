"""Join a directly imported Celery task to a declared API caller without running it."""

import ast
import re
from collections.abc import Iterator
from pathlib import PurePosixPath


def _name(node: ast.AST | None) -> str:
    return node.id if isinstance(node, ast.Name) else ""


def _top_level_functions(
    source: str,
) -> tuple[list[ast.stmt], dict[int, ast.FunctionDef | ast.AsyncFunctionDef]]:
    try:
        body = ast.parse(source).body
    except (SyntaxError, ValueError, RecursionError):
        return [], {}
    return body, {
        item.lineno: item
        for item in body
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
    }


def _imports(body: list[ast.stmt], path: str) -> dict[str, tuple[tuple[str, str], str]]:
    bindings = {}
    package = PurePosixPath(path).parts[:-1]
    for statement in body:
        if not isinstance(statement, ast.ImportFrom) or not statement.module:
            continue
        if statement.level and statement.level > len(package):
            continue
        base = package[: len(package) - statement.level + 1] if statement.level else ()
        module = "/".join((*base, *statement.module.split(".")))
        for item in statement.names:
            alias = item.asname or item.name
            if alias not in bindings:
                bindings[alias] = ((module + ".py", module + "/__init__.py"), item.name)
            else:
                bindings[alias] = None  # Duplicate names are ambiguous at this static boundary.
    # Reject rebindings at module scope, including those inside compound statements.
    for statement in body:
        if isinstance(
            statement, (ast.ImportFrom, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        ):
            if hasattr(statement, "name"):
                bindings.pop(statement.name, None)
            continue
        for node in ast.walk(statement):
            if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
                bindings.pop(node.id, None)
            if isinstance(node, ast.Import):
                for item in node.names:
                    bindings.pop(item.asname or item.name.split(".")[0], None)
    return {k: v for k, v in bindings.items() if v is not None}


def _shadowed(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> set[str]:
    names = {item.arg for item in ast.walk(fn.args) if isinstance(item, ast.arg)}
    for node in ast.walk(fn):
        if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
            names.add(node.id)
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names.update(item.asname or item.name.split(".")[0] for item in node.names)
        if (
            isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            and node is not fn
        ):
            names.add(node.name)
        if isinstance(node, ast.ExceptHandler) and node.name:
            names.add(node.name)
        if isinstance(node, (ast.MatchAs, ast.MatchStar)) and node.name:
            names.add(node.name)
    return names


def _direct_actions(body: list[ast.stmt]) -> Iterator[tuple[str, str, int, str, ast.Call]]:
    for statement in body:
        target = None
        if isinstance(statement, ast.Assign) and len(statement.targets) == 1:
            target = _name(statement.targets[0])
            expr = statement.value
        elif isinstance(statement, ast.Expr):
            expr = statement.value
        else:
            continue
        if (
            isinstance(expr, ast.Call)
            and isinstance(expr.func, ast.Attribute)
            and (name := _name(expr.func.value))
            and expr.func.attr in {"delay", "apply_async"}
        ):
            yield name, expr.func.attr, expr.lineno, target or "", expr


def _return_dict(
    node: ast.Return,
    bindings: dict[str, tuple[tuple[str, str], str]],
    shadowed: set[str],
    dictionaries: dict[str, ast.Dict] | None = None,
) -> ast.Dict | None:
    value = node.value
    if isinstance(value, ast.Tuple) and value.elts:
        value = value.elts[0]
    if isinstance(value, ast.Call) and len(value.args) == 1 and not value.keywords:
        alias = _name(value.func)
        binding = bindings.get(alias)
        known_responses = {
            (("flask.py", "flask/__init__.py"), "jsonify"),
            (("fastapi/responses.py", "fastapi/responses/__init__.py"), "JSONResponse"),
        }
        if binding in known_responses and alias not in shadowed:
            value = value.args[0]
    if isinstance(value, ast.Dict):
        return value
    return (dictionaries or {}).get(_name(value))


def _result_read(api: dict, others: list[dict], functions, bindings) -> dict | None:
    # Static API shape: a sibling GET endpoint accepts the ID and directly reads
    # Celery's result handle. The configured backend and delivery are not inferred.
    method, sep, collection = api["label"].partition(" ")
    if not sep or method != "POST":
        return None
    paths = []
    for other in others:
        method, _, path = other["label"].partition(" ")
        if method != "GET":
            continue
        match = re.fullmatch(
            re.escape(collection.rstrip("/")) + r"/(?:\{([A-Za-z_]\w*)\}|<([A-Za-z_]\w*)>)",
            path,
        )
        if match:
            paths.append((other, match[1] or match[2]))
    if len(paths) != 1:
        return None
    other, parameter = paths[0]
    fn = functions.get(other["handler_line"])
    if not fn or not any(a.arg == parameter for a in ast.walk(fn.args) if isinstance(a, ast.arg)):
        return None
    shadowed = _shadowed(fn)
    async_result = (("celery/result.py", "celery/result/__init__.py"), "AsyncResult")
    references = {}
    outputs = {}
    for statement in fn.body:
        if isinstance(statement, ast.Assign) and len(statement.targets) == 1:
            target = _name(statement.targets[0])
            if not target:
                continue
            references.pop(target, None)
            outputs.pop(target, None)
            value = statement.value
            if (
                isinstance(value, ast.Call)
                and len(value.args) == 1
                and not value.keywords
                and _name(value.args[0]) == parameter
                and _name(value.func) not in shadowed
                and bindings.get(_name(value.func)) == async_result
            ):
                references[target] = statement.lineno
            if isinstance(value, ast.Dict):
                outputs[target] = value
        elif isinstance(statement, ast.Return):
            document = _return_dict(statement, bindings, shadowed, outputs)
            if document is None:
                continue
            for handle, line in references.items():
                properties = {
                    node.attr
                    for node in document.values
                    if isinstance(node, ast.Attribute) and _name(node.value) == handle
                }
                if {"status", "result"} <= properties:
                    return {
                        "label": "Look up the result",
                        "detail": (
                            f"{other['label']} reads Celery status and result for the supplied ID."
                        ),
                        "path": other["path"],
                        "line": line,
                    }
    return None


def _task_id_response(
    body: list[ast.stmt], dispatch_line: int, target: str, bindings, shadowed
) -> tuple[str, int] | None:
    if not target:
        return None
    rest = [statement for statement in body if statement.lineno > dispatch_line]
    if sum(
        isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)) and n.id == target
        for statement in rest
        for n in ast.walk(statement)
    ):
        return None
    for stmt in rest:
        if not isinstance(stmt, ast.Return):
            continue
        value = _return_dict(stmt, bindings, shadowed)
        if value is None:
            continue
        for key, item in zip(value.keys, value.values, strict=True):
            if (
                isinstance(key, ast.Constant)
                and isinstance(key.value, str)
                and re.fullmatch(r"[A-Za-z_]\w{0,63}", key.value)
                and isinstance(item, ast.Attribute)
                and _name(item.value) == target
                and item.attr == "id"
            ):
                return key.value, stmt.lineno
    return None


def attach_worker_traces(entries: list[dict], source: dict[str, str]) -> None:
    """Attach only same-snapshot source evidence; no claims about actual queue delivery."""
    tasks = {}
    apis = {}
    for entry in entries:
        if entry["surface"] == "worker":
            tasks.setdefault(entry["path"], []).append(entry)
        if entry["surface"] == "api":
            apis.setdefault(entry["path"], []).append(entry)
    if not tasks:
        return
    workers = {}
    for path, items in tasks.items():
        _, functions = _top_level_functions(source[path])
        for entry in items:
            fn = functions.get(entry["handler_line"])
            if fn:
                workers.setdefault((path, fn.name), []).append((entry, fn))

    for path, items in apis.items():
        if not re.search(r"\.\s*(?:delay|apply_async)\s*\(", source[path]):
            continue
        body, functions = _top_level_functions(source[path])
        bindings = _imports(body, path)
        local_int = any(
            (isinstance(n, ast.Name) and n.id == "int" and isinstance(n.ctx, (ast.Store, ast.Del)))
            or (
                isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                and n.name == "int"
            )
            or (
                isinstance(n, (ast.Import, ast.ImportFrom))
                and any((a.asname or a.name.split(".")[0]) in {"int", "*"} for a in n.names)
            )
            for stmt in body
            for n in ast.walk(stmt)
        )
        for api in items:
            fn = functions.get(api["handler_line"])
            if not fn:
                continue
            shadowed = _shadowed(fn)
            for alias, method, lineno, assigned, call in _direct_actions(fn.body):
                if alias in shadowed or alias not in bindings:
                    continue
                candidates, export = bindings[alias]
                loaded = [p for p in candidates if p in source]
                if len(loaded) != 1:
                    continue
                matches = workers.get((loaded[0], export), [])
                if len(matches) != 1:
                    continue
                task, worker = matches[0]
                steps = [
                    {
                        "label": "API entry",
                        "detail": api["label"],
                        "path": path,
                        "line": api["line"],
                    },
                    {
                        "label": "Queue handoff",
                        "detail": f"The handler calls {alias}.{method} to schedule this task.",
                        "path": path,
                        "line": lineno,
                    },
                ]
                if response := _task_id_response(fn.body, lineno, assigned, bindings, shadowed):
                    key, line = response
                    steps.append(
                        {
                            "label": "Immediate API response",
                            "detail": f"The handler reads the task ID into {key}.",
                            "path": path,
                            "line": line,
                        }
                    )
                steps.append(
                    {
                        "label": "Worker handler",
                        "detail": f"Celery declares {worker.name} as {task['label']}.",
                        "path": task["path"],
                        "line": worker.lineno,
                    }
                )
                if (
                    worker.body
                    and isinstance(final := worker.body[-1], ast.Return)
                    and isinstance(final.value, ast.Constant)
                    and type(final.value.value) in {type(None), bool, int, float}
                ):
                    steps.append(
                        {
                            "label": "Worker return",
                            "detail": f"The final return gives {final.value.value!r}.",
                            "path": task["path"],
                            "line": final.lineno,
                        }
                    )
                if response and (result := _result_read(api, items, functions, bindings)):
                    steps.append(result)
                flow = {"entry": api["label"], "task": task["label"], "steps": steps}
                first = call.args[0] if call.args else None
                if (
                    not local_int
                    and "int" not in shadowed
                    and method == "delay"
                    and isinstance(first, ast.Call)
                    and _name(first.func) == "int"
                    and len(first.args) == 1
                    and not first.keywords
                    and isinstance(first.args[0], ast.Name)
                ):
                    flow["predict_conversion"] = True
                for item in (api, task):
                    found = item.setdefault("traces", [])
                    if len(found) < 4 and flow not in found:
                        found.append(flow)
