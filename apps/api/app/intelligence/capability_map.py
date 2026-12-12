"""Normalize supported source entry points without inferring runtime behavior."""

import ast
import re
from hashlib import sha256
from uuid import UUID

from app.experience.visual_entrypoints import terminal_preview

SURFACES = ("screen", "api", "worker", "command", "function")
ENTRY_LIMIT = 40
_SOURCE_ONLY = re.compile(r"(^|/)(tests?|fixtures|examples)(/|$)|(?:^|/)test_[^/]+\.py$")
_ROUTE = re.compile(r"/[\w./~{}:<>-]{0,180}")
_CONSTRUCTORS = {
    ("fastapi", "FastAPI"): "api",
    ("fastapi", "APIRouter"): "api",
    ("flask", "Flask"): "flask",
    ("flask", "Blueprint"): "flask",
    ("celery", "Celery"): "worker",
}
_HTTP = {"GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"}


def is_product_source(path: str) -> bool:
    return not _SOURCE_ONLY.search(path)


def source_entry(version: UUID, kind: str, path: str, anchor: str, line: int, **fields) -> dict:
    key = f"{version}:{kind}:{path}:{line}:{fields['label']}"
    return {
        "id": sha256(key.encode()).hexdigest()[:24],
        "surface": kind,
        "path": path,
        "line": line,
        "anchor_sha256": sha256(anchor.encode()).hexdigest(),
        "status": "entry_observed",
        **fields,
    }


def _string(value: ast.AST | None) -> str | None:
    return value.value if isinstance(value, ast.Constant) and isinstance(value.value, str) else None


def _strings(node: ast.AST | None) -> list[str]:
    if not isinstance(node, (ast.Tuple, ast.List)):
        return []
    parsed = [_string(value) for value in node.elts]
    return [item for item in parsed if item is not None] if None not in parsed else []


def _keyword(call: ast.Call, name: str) -> ast.AST | None:
    return next((kw.value for kw in call.keywords if kw.arg == name), None)


def _name(node: ast.AST) -> str:
    return node.id if isinstance(node, ast.Name) else ""


def python_entries(version: UUID, path: str, source: str) -> list[dict]:
    """Local syntactic evidence only; do not follow unknown mounts, imports or dispatch."""
    try:
        body = ast.parse(source).body
    except (ValueError, SyntaxError, RecursionError):
        return []
    lines = source.splitlines()
    imports: dict[str, tuple[str, str]] = {}
    receivers: dict[str, tuple[str, str]] = {}
    functions: dict[str, ast.FunctionDef | ast.AsyncFunctionDef] = {}
    exported: list[str] = []
    result: list[dict] = []

    def add(kind: str, line: int, label: str, **fields) -> None:
        if sum(item["surface"] == kind for item in result) <= ENTRY_LIMIT:
            result.append(
                source_entry(version, kind, path, lines[line - 1], line, label=label, **fields)
            )

    for node in body:
        if isinstance(node, ast.ImportFrom) and not node.level and node.module:
            for alias in node.names:
                name = alias.asname or alias.name
                receivers.pop(name, None)
                functions.pop(name, None)
                imports[name] = (node.module, alias.name)
        elif (
            isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and (target := _name(node.targets[0]))
        ):
            receivers.pop(target, None)
            functions.pop(target, None)
            imports.pop(target, None)
            if target == "__all__":
                exported = _strings(node.value)
            if isinstance(node.value, ast.Call) and (
                kind := _CONSTRUCTORS.get(imports.get(_name(node.value.func), ("", "")))
            ):
                kw = _keyword(node.value, "url_prefix" if kind == "flask" else "prefix")
                prefix = _string(kw)
                if kw is None or (prefix is not None and _ROUTE.fullmatch(prefix)):
                    receivers[target] = (kind, (prefix or "").rstrip("/"))
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            receivers.pop(node.name, None)
            imports.pop(node.name, None)
            functions[node.name] = node
            for decorator in node.decorator_list:
                func = decorator.func if isinstance(decorator, ast.Call) else decorator
                if not isinstance(func, ast.Attribute) or not (
                    receiver := receivers.get(_name(func.value))
                ):
                    continue
                kind, prefix = receiver
                if kind == "worker" and func.attr == "task":
                    task_name = (
                        _string(_keyword(decorator, "name"))
                        if isinstance(decorator, ast.Call)
                        else None
                    )
                    add(
                        "worker",
                        decorator.lineno,
                        (task_name or node.name)[:100],
                        handler_line=node.lineno,
                    )
                    continue
                if kind not in {"api", "flask"} or not isinstance(decorator, ast.Call):
                    continue
                local_path = _string(decorator.args[0]) if decorator.args else None
                if local_path is None or (local_path != "" and not _ROUTE.fullmatch(local_path)):
                    continue
                methods = [func.attr.upper()]
                if kind == "flask" and func.attr == "route":
                    declared = _keyword(decorator, "methods")
                    methods = ["GET"] if declared is None else _strings(declared)
                methods = list(dict.fromkeys(m.upper() for m in methods if m.upper() in _HTTP))
                if methods:
                    add(
                        "api",
                        decorator.lineno,
                        f"{' / '.join(methods)} {prefix + local_path or '/'}",
                        handler_line=node.lineno,
                        description=(ast.get_docstring(node) or "").split("\n\n")[0][:240],
                    )
    # A docstring may describe a callable, but does not make it a verified public API.
    for name, node in functions.items():
        docs = ast.get_docstring(node)
        if (
            not name.startswith("_")
            and (bool(docs) or name in exported)
            and not any(item.get("handler_line") == node.lineno for item in result)
        ):
            add(
                "function",
                node.lineno,
                name,
                handler_line=node.lineno,
                description=(docs or "").split("\n\n")[0][:240],
                exported=name in exported,
            )
    # Avoid a second parse unless argparse syntax can be present.
    if "argparse" in source and (terminal := terminal_preview(source)):
        file_stem = path.rsplit("/", 1)[-1].removesuffix(".py")
        fallback_name = (
            terminal.get("prog")
            or (
                f"{file_stem} ({', '.join(terminal['commands'][0]['args'][:2])})"
                if terminal["commands"] and terminal["commands"][0].get("args")
                else f"{file_stem} CLI"
            )
        )
        for command in terminal["commands"]:
            add(
                "command",
                command["line"],
                command["name"] or fallback_name,
                description=terminal["description"],
                inputs=command["args"][:16],
            )
    return result


def bounded_entries(items: list[dict], *, coverage_partial: bool = False) -> dict:
    groups = {}
    for surface in SURFACES:
        found = [item for item in items if item["surface"] == surface]
        if surface == "function":
            found.sort(key=lambda item: not item["exported"])
        groups[surface] = found[:ENTRY_LIMIT]
        coverage_partial |= len(found) > ENTRY_LIMIT
    return {"entries": groups, "coverage_partial": coverage_partial}
